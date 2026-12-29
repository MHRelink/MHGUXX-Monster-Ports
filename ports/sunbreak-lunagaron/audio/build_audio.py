"""Turn the local Em133_00 MOT catalog and Switch Wwise banks into Relink PCM."""
import os
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import struct
import subprocess
import sys
import uuid
import wave
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / path) for path in (
    "01_plugins/sharpness_hud", "01_plugins/rathian_ride/tools", "06_tools",
    "01_plugins/sunbreak_lunagaron")]
from rise_hud_inputs import hash_path, read_dump
from stage_rise_audio import bank_media
from source import check

DUMP = Path(os.environ["MHGU_NSW"])
TOOLS = Path(os.environ["MHGU_TOOLS"]) / "mhw_audio_tools"
WWISER = TOOLS / "wwiser-master/wwiser.py"
VGM = TOOLS / "vgmstream-r2168/vgmstream-cli.exe"
KINDS = ("se", "vo", "vo_link", "fx")
STEM = "em133_00_"
PAGE = 8 << 20
# 0..15 select V2 watch_joints. 16..63 select controller observations.
AWAKE_GROUP = 3309159967  # em133_kakusei_status
STANCES = (2846413990, 4084944338, 129827558)  # fourlegs / twolegs / kakusei
PROVIDERS = ("epvs-mot_0004_em133_00_0000.pfb.17", "epvs_0004_em133_00_0000.pfb.17")
# Request set in shell_collider.rcol -> shell bank and USER file. Two banks
# contain "upper_crackunit", but only bank 008 plays the spreading crack.
SHELLS = {
    0: (8, "upper_crackunit"), 1: (301, "blessmoonsault_bless"),
    4: (8, "blessmoonsault_ground"), 7: (8, "spreadingfrostbless_unita"),
    8: (8, "armhammer_grounduplift"), 10: (2, "spreadingfrostbless_front"),
    11: (301, "omnidirectionalfrostbless"), 1011: (8, "upper_crackunit_ex"),
}


def fields(obj, name):
    return [int(v.get("value")) for v in obj.iter("field") if v.get("name") == name]


def one(obj, name, default=None):
    values = [v.get("value") for v in obj.iter("field") if v.get("name") == name]
    if not values and default is not None:
        return default
    value, = values
    return float(value)


def properties(obj):
    fixed, variation = {}, {}
    for bundle in obj.iter("object"):
        if bundle.get("name") != "AkPropBundle":
            continue
        data = {v.get("name"): v.get("value") for v in bundle.findall("field")}
        if "pID" not in data:
            continue
        kind = int(data["pID"])
        if "pValue" in data:
            fixed[kind] = float(data["pValue"])
        else:
            variation[kind] = float(data["min"]), float(data["max"])
    return fixed, variation


def source(work, points):
    joint_map = {hash_path(name): slot for name, slot in points.items()} | {0: points["Cog"]}
    files = [f"sound/asset/em/em133/eventlist/{STEM}{k}.wel.11" for k in KINDS]
    files += [f"sound/wwise/{STEM}{k}_khk{s}.bnk.2.nsw"
              for k in KINDS for s in ("", "_media")]
    files += [f"vfx/provider/epv_em/epv_em133/{name}" for name in PROVIDERS]
    inputs = {name: work / Path(name).name for name in files}
    for bank, stem in SHELLS.values():
        base = f"enemy/em133/00/shell/emshell{bank:03}/user_data"
        inputs[f"{base}/effect/{stem}_effect.user.2"] = work / f"shell_{bank}_{stem}.user.2"
    missing = [x for x, path in inputs.items() if not path.is_file()]
    if missing:
        for key, raw in read_dump(DUMP, missing).items():
            inputs[key].write_bytes(raw)
    refs = defaultdict(list)
    db, media = {}, {}
    for kind in KINDS:
        stem = STEM + kind
        data = (work / (stem + ".wel.11")).read_bytes()
        if len(data) != 516 + struct.unpack_from("<I", data, 512)[0] * 62:
            raise ValueError(f"Unexpected {stem} WEL11 format")
        for index, (trigger, event, joint) in enumerate(struct.iter_unpack("<III50x", data[516:])):
            if trigger != 0xffffffff:
                refs[trigger].append((kind, index, event, joint_map[joint]))
        bank = stem + "_khk"
        xml = work / (bank + ".xml")
        if not xml.exists():
            raw = (work / (bank + ".bnk.2.nsw")).read_bytes()
            (work / (bank + ".bnk")).write_bytes(raw)
            subprocess.run([sys.executable, "-B", WWISER, bank + ".bnk", "-d", "xml", "-dn", bank],
                           cwd=work, check=True)
        tree = ET.parse(xml)
        if next(tree.iter("error"), None) is not None:
            raise ValueError(f"wwiser failed to parse {bank}")
        for obj in tree.iter("object"):
            for field in obj.findall("field"):
                if field.get("name") == "ulID":
                    db[int(field.get("value"))] = obj
        media.update(bank_media((work / (bank + "_media.bnk.2.nsw")).read_bytes()))
    return refs, db, media


def effect_bindings(work, refs, db, points):
    # EPVDataElement.get_soundPlayTrigger / get_soundStopTrigger on Switch:
    # EFF_START_ or EFF_STOP_ + Guid.ToString("N").ToUpper(). Only consume
    # the resulting WEL entries. No graphics or EFX payloads are imported.
    from data import parse
    providers = []
    for name in PROVIDERS:
        entries = {}
        for klass, row in parse(work / name).values():
            if klass != "via.effect.script.EPVStandardData.Element":
                continue
            guid = uuid.UUID(str(row["GUID"])).hex.upper()
            play = hash_path("EFF_START_" + guid)
            stop = hash_path("EFF_STOP_" + guid)
            if play not in refs:
                continue
            if row["DelayFrame"] != 0 or row["ID"] in entries:
                raise ValueError(f"Review timed or conditional EPV element {row['ID']}")
            if name == PROVIDERS[0]:
                name = row["JointName"]
                joint = points["Root" if name=="root" else name]
                refs[play] = [(k, i, e, joint) for k, i, e, _ in refs[play]]
                if stop in refs:
                    raise ValueError("Looped MOT effects need explicit end frames")
            entries[row["ID"]] = play, stop
        providers.append(entries)
    shells = []
    for slot, (bank, stem) in SHELLS.items():
        doc = parse(work / f"shell_{bank}_{stem}.user.2")
        row, = [row for klass, row in doc.values() if klass == "snow.shell.EffectParam"
                and row["_enable"] and row["_containerID"] == 250]
        play, stop = providers[1][row["_elementID"]]
        fades = set()
        targets = set()
        for _, _, event, _ in refs.get(stop, ()):
            for action in fields(db[event], "ulActionID"):
                obj = db[action]
                if obj.get("name") != "CAkActionStop":
                    raise ValueError(f"Unknown effect release {event}")
                targets.update(fields(obj, "idExt"))
                fades.add(properties(obj)[0].get(16, 0) * .06)
        if len(fades) > 1:
            raise ValueError("Independent shell fade times required")
        shells.append((slot, play, next(iter(fades), 0.), targets))
    return {f"50-{key}": pair[0] for key, pair in providers[0].items()}, shells


def timeline(run, refs, effects):
    # catalog.py has already resolved shared MOT payloads and overrides by slot.
    # Only the species WEL is in scope. Shared terrain and ambient triggers never
    # acquire a guessed replacement, even when they share an attack's frame.
    for bank in (0, 2, 3, 4, 5):
        catalog = json.loads((run / f"bank{bank}.json").read_text(encoding="utf8"))
        for mid, rows in sorted(catalog.items(), key=lambda x: int(x[0])):
            keys = []
            for track in ("SoundTriggerTracks", "SoundCullingTriggerTracks"):
                for row in rows.get(track, []):
                    for frame, trigger, interp in row.get("_TriggerId", []):
                        if trigger not in refs:
                            continue
                        if interp != 3 or not 0 <= frame < 65536:
                            raise ValueError((bank, mid, frame, trigger))
                        keys.append((frame, trigger))
            # Shared/overridden EPV rows can repeat the same GUID and time.
            starts = {(f, effects[k]) for row in rows.get("VFXRangeTrack", [])
                      for f, k, mode in row.get("EffectId", []) if mode == 1 and k in effects}
            keys.extend(starts)
            if keys:
                yield bank, int(mid), sorted(keys)


def decode(work, ident, raw, loop):
    wem, wav = work / f"{ident}.wem", work / f"{ident}.wav"
    if not wav.exists():
        wem.write_bytes(raw)
        subprocess.run([VGM, "-i", "-o", wav.name, wem.name], cwd=work, check=True,
                       stdout=subprocess.DEVNULL)
    with wave.open(str(wav), "rb") as f:
        channels, rate, frames = f.getnchannels(), f.getframerate(), f.getnframes()
        buf = f.readframes(frames)
        if (rate != 48000 or channels not in (1, 2, 4) or f.getsampwidth() != 2 or
                len(buf) != frames * 2 * channels or not frames or not any(buf)):
            raise ValueError(f"Unsupported or silent WEM {ident}, {channels}ch {rate}Hz")
    if loop:
        # A shell lives at most three seconds, with a Wwise Stop_E_O release
        # of 1.8 seconds. Preserve the WEM attack, then repeat the authored
        # smpl loop across that window, including pitch variation headroom.
        start = raw.index(b"smpl") + 8
        count, _, _, _, lo, hi = struct.unpack_from("<6I", raw, start+28)
        if count != 1 or channels != 1 or not 0 <= lo < hi < frames:
            raise ValueError(f"Unexpected WEM loop {ident}")
        body = buf[2*lo:2*(hi+1)]
        buf = (buf[:2*lo] + body * (1+6*rate*2//len(body)))[:6*rate*2]
    if channels > 1:
        # The PCM API takes mono pages. Preserve stereo links as two simultaneous
        # voices instead of downmixing them or using the four-speaker package.
        import numpy as np
        pcm = np.frombuffer(buf, dtype="<i2").reshape(-1, channels)
        if channels == 4:
            # Em133 has two quad-only shell layers (FL FR SL SR).
            pcm = np.rint((pcm[:, :2] + .7071*pcm[:, 2:])/1.7071).astype("<i2")
            channels = 2
        buf = pcm.T.copy().tobytes()
    return buf, channels


def leaves(db, target, stance):
    obj = db[target]
    if obj.get("name") == "CAkSwitchCntr":
        group, = fields(obj, "ulGroupID")
        switch, = fields(obj, "ulDefaultSwitch")
        if group == AWAKE_GROUP:
            switch = STANCES[stance]
        elif group == 4240309514:
            switch = 846646258  # stereo linked howl
        elif group not in (3582323520, 4073251732):
            raise ValueError(f"Unknown Wwise switch {group}")
        package, = [q for q in obj.iter("object") if q.get("name") == "CAkSwitchPackage"
                    and fields(q, "ulSwitchID") == [switch]]
        branch, = fields(package, "NodeID")
        obj = db[branch]
    if obj.get("name") != "CAkRanSeqCntr" or any(fields(obj, k) != [v] for k, v in (
            ("eMode", 0), ("eRandomMode", 0), ("wAvoidRepeatCount", 1),
            ("_bIsUsingWeight", 0), ("bIsContinuous", 0))):
        raise ValueError(f"Unexpected random container {target}")
    rows = fields(obj, "ulChildID")
    if not rows or any(db[x].get("name") != "CAkSound" for x in rows):
        raise ValueError(f"Unresolved children {target}")
    return tuple(rows)


def mix(db, leaf, loop):
    level = [0., 0., 0., 0.]  # min/max dB, min/max cents
    attenuation = None
    chain = set()
    while leaf:
        if leaf in chain:
            raise ValueError("Loop in the Wwise parent chain")
        chain.add(leaf)
        obj = db[leaf]
        fixed, variable = properties(obj)
        if 58 in fixed and not loop:
            raise ValueError("A looping source requires an explicit release cue")
        for k in (0, 2):
            for j, delta in enumerate(variable.get(k, (0, 0))):
                level[k + j] += fixed.get(k, 0) + delta
        if attenuation is None and 70 in fixed:
            attenuation = int(fixed[70])
        leaf, = fields(obj, "DirectParentID")
    return attenuation, level


def profile(obj, points):
    tables = [v for v in obj.iter("object") if v.get("name") == "CAkConversionTable"]
    spans = []
    for axis in (0, 3, 4, 5):  # direct gain, LPF, HPF, spread
        k, = fields(obj, f"curveToUse[{axis}]")
        start = len(points)
        if k >= 0:
            for row in tables[k].iter("object"):
                if row.get("name") == "AkRTPCGraphPoint":
                    shape = int(one(row, "Interp"))
                    if shape not in (1, 4, 5, 9):
                        raise ValueError(f"Unsupported attenuation curve {shape}")
                    points.append((one(row, "From") * 100., one(row, "To"), shape))
        spans.extend((start, len(points) - start))
    return (*spans, one(obj, "fInsideDegrees", 0), one(obj, "fOutsideDegrees", 0),
            one(obj, "fOutsideVolume", 0))


def table(file, kind, name, rows):
    def literal(x):
        if isinstance(x, float):
            return f"{x:.8e}f"
        return str(x) + ("u" if x > 2147483647 else "")
    print(f"static const {kind} {name}[] = {{", file=file)
    for row in rows:
        print("    {" + ",".join(map(literal, row)) + "},", file=file)
    print("};", file=file)


def build(run: Path, mod: Path):
    run, mod = check(run), Path(mod).resolve()
    if mod != run / "candidate/runtime_mods/sunbreak-lunagaron" or not (mod / "mod.ini").is_file():
        raise ValueError("Run stage07.py first and use this run's Lunagaron output")
    work = run / "audio"
    work.mkdir(exist_ok=True)
    points = json.loads((run/"audio_joints.json").read_bytes())
    refs, db, media = source(work, points)
    effects, shells = effect_bindings(work, refs, db, points)
    schedules = list(timeline(run, refs, effects))
    used = Counter(t for _, _, keys in schedules for _, t in keys)
    shell_stops = {play: targets for _, play, _, targets in shells}
    for trigger in shell_stops:
        used.setdefault(trigger, 0)
    pages, samples, banks, curves = [], {}, [], {}
    points, variants, stops, events, cues, moves = [], [], [], [], [], []
    groups, index, evidence = {}, {}, []
    for trigger in sorted(used):
        start = len(events)
        requests = []
        for kind, row, event, joint in refs[trigger]:
            target = None
            offset = len(stops)
            starts = []
            for act in fields(db[event], "ulActionID"):
                obj = db[act]
                node, = fields(obj, "idExt")
                if obj.get("name") == "CAkActionStop":
                    stops.append((node,))
                elif obj.get("name") == "CAkActionPlay":
                    starts.append((node, properties(obj)[0].get(15, 0.) / 1000.))
                else:
                    raise ValueError(f"Unmapped Wwise action for {event}")
            if not starts:
                raise ValueError(f"Unexpected stop-only MOT event {event}")
            for target, delay in starts:
                requests.append((kind, row, event, joint, target, delay, offset, len(stops)-offset))
        for kind, row, event, joint, target, delay, offset, nstops in requests:
            loop = target in shell_stops.get(trigger, ())
            if leaves(db, target, 0) != leaves(db, target, 1):
                raise ValueError("Four- and two-leg playback now use distinct branches")
            spans, sources = [], []
            for stance in (0, 2):
                branch = leaves(db, target, stance)
                if branch not in groups:
                    groups[branch] = len(variants), len(branch)
                    for leaf in branch:
                        ident, = fields(db[leaf], "sourceID")
                        if ident not in samples:
                            buf, channels = decode(work, ident, media[ident], loop)
                            if len(buf) > PAGE:
                                raise ValueError(f"WEM {ident} exceeds Relink page limit")
                            if not pages or len(pages[-1]) + len(buf) > PAGE:
                                pages.append(bytearray())
                            samples[ident] = len(pages)-1, len(pages[-1])//2, len(buf)//(2*channels), channels
                            pages[-1].extend(buf)
                        curve, gain = mix(db, leaf, loop)
                        if curve not in curves:
                            curves[curve] = len(banks)
                            banks.append(profile(db[curve], points))
                        variants.append((*samples[ident], curves[curve], *gain))
                spans.extend(groups[branch])
                sources.append(" ".join(str(fields(db[v], "sourceID")[0]) for v in branch))
            evidence.append((kind, row, trigger, used[trigger], event, joint, *sources))
            events.append((target, *spans, offset, nstops, joint,
                           int(kind in ("vo", "vo_link")), delay, int(loop)))
        index[trigger] = start, len(events)-start
    for bank, mid, keys in schedules:
        moves.append((bank << 16 | mid, len(cues), len(keys)))
        cues.extend((float(frame), *index[trigger]) for frame, trigger in keys)
    if not moves or len(cues) > 65535 or not stops or len(pages) > 96:
        raise ValueError("Invalid Em133_00 sound schedule")
    with (work / "luna_audio_bank.inc").open("w", encoding="ascii") as f:
        print("static const unsigned luna_pcm_sizes[] = {" + ",".join(str(len(p)) for p in pages) + "};", file=f)
        table(f, "LunaPoint", "luna_points", points)
        table(f, "LunaProfile", "luna_profiles", banks)
        table(f, "LunaWave", "luna_waves", variants)
        table(f, "LunaStop", "luna_stops", stops)
        table(f, "LunaEvent", "luna_events", events)
        table(f, "LunaShellAudio", "luna_shells",
              [(i, *index[play], fade) for i, play, fade, _ in shells])
        table(f, "LunaCue", "luna_cues", cues)
        table(f, "LunaSequence", "luna_sequences", moves)
    with (work / "requests.tsv").open("w", encoding="utf8", newline="") as f:
        out = csv.writer(f, delimiter="\t")
        out.writerow("bank row trigger keys event watch normal_WEM awakened_WEM".split())
        out.writerows(evidence)
    dst = mod / "audio"
    dst.mkdir(parents=True, exist_ok=True)
    for i, page in enumerate(pages):
        (dst / f"luna{i:02d}.pcm").write_bytes(page)
    print(f"Lunagaron audio: {len(moves)} motions, {len(cues)} cues, {len(events)} requests, "
          f"{len(samples)} WEMs, {len(pages)} PCM pages ({sum(map(len, pages))} bytes)")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("mod", type=Path)
    args = parser.parse_args()
    build(args.run, args.mod)
