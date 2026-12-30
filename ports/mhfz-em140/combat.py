"""Read the two local em140 shell families. No client, DLL or game script is run."""

from struct import pack, pack_into, unpack_from as read
import math
import json
import fz_ai

SDT = "2f0caea10b8b980bc175ec99072576128827178a22ec3af6d82c439875a2fe91"
# Per-movement callbacks at vtable+70c. Standard lifetimes written to +6a
# count 30 Hz ticks. SDT 440 stores delay/life in motion samples instead.
# Triples are frame, shell id, live ticks. Z records use 100 + shell id.
CONTACT = {
    134: [(330, 15, 67)],
    135: [(116, 28, 9)],
    136: [(90, 6, 6), (90, 26, 6)],
    138: [(144, 19, 20), (144, 37, 20), (212, 20, 20), (212, 37, 20)],
    139: [(156, 29, 20), (258, 29, 16)],
    140: [(156, 29, 20), (258, 29, 16)],
    141: [(174, 15, 20)],
    149: [(36, 37, 20)],
    150: [(140, 15, 4)],
    151: [(162, 22, 37), (162, 37, 37)],
    153: [(110, 28, 30), (190, 15, 30)],
    155: [(2, 15, 28)],
    156: [(108, 15, 4), (252, 28, 11)],
    157: [(34, 6, 6), (34, 26, 6)],
    158: [(72, 6, 6), (72, 26, 6)],
}
ZEN = {
    134: [(330, 132, 0)],
    139: [],
    140: [],
    141: [(174, 127, 0)],
    149: [(36, 140, 0)],
    150: [(140, 141, 0)],
    151: [(162, 128, 0)],
    153: [(110, 146, 0), (190, 144, 0)],
    155: [],
    156: [(108, 141, 0), (252, 28, 11)],
    165: [(344, 106, 0)],
    168: [(168, 149, 0), (186, 119, 0)],
}
# shortcut: no per-frame shell initializer for the four shared GU locomotion
# clips. Keep those windows distinct from the two verified shell families.
COMMON = {21: [(32, 28, 42)], 55: [(30, 6, 26)], 56: [(30, 6, 26)], 103: [(100, 29, 49)]}
TURNS = {
    142: [(142, 180, -360)],
    149: [(30, 54, -360)],
    151: [(156, 206, -360)],
    153: [(106, 126, -90), (176, 196, 270)],
    155: [(8, 68, 540)],
}


def u16(d, p):
    return read("<H", d, p)[0]


def u32(d, p):
    return read("<I", d, p)[0]


def coords(d, p):
    return read("<3f", d, p)


def shapes(d, p):
    out = []
    gate = remaining = 0
    for off in range(p, p + 64 * 40, 40):
        j, kind, mask, _, flags, _, r, *points = read("<6H7f", d, off)
        if j == 65535:
            assert not remaining
            return out
        if j == 125:
            assert not remaining and kind == 1 and mask
            gate, remaining = kind, mask
            continue
        assert (
            (j < 62 or j in (121, 126, 127))
            and kind in (0, 1)
            and flags in (0, 2048, 6144)
            and 0 < r < 4000
        ), (hex(off), j, kind, flags, r)
        assert all(math.isfinite(x) for x in points)
        out.append((j, kind, gate if remaining else 0, r, *points))
        remaining = max(0, remaining - 1)
    raise ValueError("unterminated em140 volume list")


def catalog(verified, home, dat):
    a = verified(home / "mhfo.dll", fz_ai.SD)
    hd = verified(home / "mhfo-hd.dll", fz_ai.HD)
    d = verified(dat / "mhfsdt.bin", SDT)
    e = verified(dat / "mhfemd.bin", fz_ai.EMD)
    # Verify all 15 complete shape arrays, 42 rows, speeds and FX indices on both builds.
    assert a[0x16B6258:0x16B7338] == hd[0x16A20A0:0x16A3180]
    assert a[0x1A0E358:0x1A0E5F8] == hd[0x19FDE98:0x19FE138]
    assert a[0x1940DA8:0x1940E70] == hd[0x192CCD8:0x192CDA0]
    assert read("<4H", d, 0x700) == (0, 440, 50, 50) and u32(d, 0x708) == 0xACE0
    assert u32(e, 12) + 140 * 192 == 28832 and u32(e, 28832 + 176) == 1641408
    src = {}
    for k in [*range(42), *range(100, 150)]:
        isz = k >= 100
        i = k % 100
        data = d if isz else a
        at = 0xACE0 + 40 * i if isz else 0x16B6CA8 + 40 * i
        s = data[at : at + 40]
        group = u16(s, 16)
        p = u32(d, 0xB4C0 + 32 * group) if isz else u32(a, 0x1A0E1CC + 4 * group) - 0x10001A00
        if not isz:
            assert p == u32(hd, 0x19FDD0C + 4 * group) - 0x10001800 + 0x141B8
        fx = read("<HH", a, 0x1940DA8 + i * 4 if isz else 0x1A0E20C + i * 8)
        if not isz:
            assert fx == read("<HH", hd, 0x19FDD4C + i * 8)
        src[k] = dict(
            offset=at,
            bytes=s.hex(),
            power=u16(s, 4),
            reaction=u16(s, 6),
            flags=u16(s, 10),
            delay=u16(s, 0),
            life=u16(s, 2),
            shape=group,
            geometry=shapes(data, p),
            fx=None if fx[0] in (0, 65535) else fx,
            scale=1 if isz else read("<f", a, 0x1A0E358 + 4 * i)[0],
            velocity=(0, 0, 0) if isz else coords(a, 0x1A0E400 + 12 * i),
        )
    assert src[15]["power"] == 100 and len(src[15]["geometry"]) == 22 and src[19]["geometry"][0][0] == 41
    assert src[116]["delay"] == 86 and src[116]["geometry"][0][3] == 750 and src[7]["velocity"][2] == 50
    return src, e


def windows(moves, zen, src):
    byid = {m["id"]: m for m in moves}
    out = []
    for clip, rows in (CONTACT | COMMON | (ZEN if zen else {})).items():
        if clip not in byid:
            continue
        used = [0, 0]
        for frame, k, t in rows:
            s = src[k]
            start = frame + s["delay"]
            stop = min(start + (2 * t if t else s["life"]), byid[clip]["last"])
            channel = used.index(min(used))
            assert start >= used[channel] and start < stop
            used[channel] = stop
            out.append(
                dict(
                    clip=clip,
                    shell=k,
                    start=start,
                    stop=stop,
                    channel=channel,
                    source="shared approximation"
                    if clip in COMMON
                    else "SDT440"
                    if k >= 100
                    else "callback",
                )
            )
    return out


def attacks(src, active):
    # GU has two live channels. Fuse the simultaneous left/right forelimbs
    # with the same power and lifetime; the head has its own channel.
    ids = sorted(active)
    n = len(ids)
    assert 0 < n < 256
    hde = bytearray(pack("<4sIII", b"HDE\0", 0x20160121, n, 0))
    hts = bytearray(pack("<4sIII", b"HTS\0", 0x20131015, n, 0) + bytes(8 * n))
    directions = []
    for i, k in enumerate(ids):
        s = src[k]
        r = bytes.fromhex(s["bytes"])
        flags = s["flags"]
        power = s["power"]
        reaction = s["reaction"]
        assert power and r[15] == 1 and u32(r, 20) & 5 == 0
        assert reaction in (1, 2, 34, 50, 145, 209)
        row = bytearray(32)
        pack_into(
            "<HHHB", row, 0, 0, active[k], power, {1: 1, 2: 2, 34: 18, 50: 18, 145: 2, 209: 3}[reaction]
        )
        row[8] = 16 * (flags & 6 == 4) + 32 * bool(flags & 128)
        row[9] = bool(flags & 0x600)
        row[11] = r[14]
        row[25] = i
        row[29] = min(r[33], 127)
        row[31] = 0 if power < 35 else 3 if power < 55 else 4 if power < 75 else 5 if power < 95 else 6
        directions.append(
            {"hunter": -16384}
            if flags & 256
            else {"owner": int(read("<b", r, 12)[0] * 65536 / 360 + 0.5)}
            if flags & 2
            else "native"
        )
        hde.extend(row)
        geo = s["geometry"] + (src[27]["geometry"] if k == 26 else [])
        assert geo and len(geo) <= 48
        pack_into("<II", hts, 16 + 8 * i, len(geo), len(hts))
        for joint, kind, gate, radius, *xyz in geo:
            hts.extend(
                pack("<HHH2xH2xf3f4x3f4x", joint if joint < 62 else 65535, 65535, kind, gate, radius, *xyz)
            )
    return hde, hts, directions, ids


def emissions(zen, src, e):
    out = []

    def add(
        clip,
        frame,
        k,
        life=0,
        joint=255,
        angle=0,
        pos=(0, 0, 0),
        radius=None,
        delay=None,
        velocity=None,
        note="",
    ):
        s = src[k]
        ((j, kind, gate, r, *v),) = s["geometry"]
        assert j in (121, 126, 127) and not gate
        a, b = v[:3], v[3:] if kind else v[:3]
        speed = velocity if velocity is not None else [x * 0.5 for x in s["velocity"]]
        out.append(
            dict(
                clip=clip,
                frame=frame,
                shell=k,
                joint=joint,
                angle=angle,
                offset=pos,
                start=a,
                end=b,
                radius=radius or r * s["scale"],
                life=life or s["life"],
                delay=s["delay"] if delay is None else delay,
                velocity=speed,
                adaptation=note,
            )
        )

    add(135, 200, 4, 300, 53)
    for clip, frame, bearings in [(136, 90, [30]), (157, 34, [-30]), (158, 72, [0, 30, -30])]:
        for a in bearings:
            add(clip, frame, 7, 300, 53, a)
    add(137, 172, 130 if zen else 5, 10 if zen else 8)
    for clip, j, sign in [(139, 46, 1), (140, 41, -1)]:
        if zen:
            for fr, yaw in [(146, 50), (250, 80)]:
                add(
                    clip,
                    fr,
                    134 if sign == 1 else 133,
                    joint=j,
                    angle=sign * yaw,
                    note="world heading at release",
                )
        add(clip, 158, 135 if zen else 24, 10 if zen else 8, j, radius=250 if zen else 300)
    for joint in [40, 45]:
        add(141, 174, 137 if zen else 10, 60 if zen else 40, joint, note="fixed release point")
    add(142, 150, 138 if zen else 24, 10 if zen else 20)
    for clip, lo, n in [(144, 0, 80), (145, 100, 49)]:
        # shortcut: the Zenith 144 spawner uses six paths, not the two standard spirals.
        # Retain the original ground pattern as a fallback until the 6 path transforms are mapped.
        for i in range(lo, lo + n + 1):
            fr, x, y, z = read("<4f", e, 1641408 + i * 40)
            assert y == 1 and (fr == 1) == (i >= lo + n)
            if fr == 1:
                continue
            if zen and clip == 144:
                add(clip, int(fr), 131, pos=(x, 0, z), note="standard spiral, Zenith shell")
            else:
                add(clip, int(fr), 8, 8, pos=(x, 0, z), delay=40)
    add(148, 226, 139 if zen else 12, 10 if zen else 8, 22)
    for clip, frame in [(150, 140), (156, 108)]:
        add(clip, frame, 142 if zen else 23, 10 if zen else 8)
    add(151, 30, 143 if zen else 34, 10 if zen else 300, 22, note="tail origin")
    for fr, angle in [(182, -30), (186, 30)]:
        add(
            153,
            fr,
            145 if zen else 14,
            99 if zen else 300,
            53,
            angle,
            velocity=(0, 0, 50),
            note="paired trajectory approximation",
        )
    if zen:
        add(160, 10, 116)
        for f in (92, 164):
            add(162, f, 104, velocity=(0, 0, 30), note="main path only; secondary Z5 unresolved")
        for clip, frames in [(163, [134, 180, 232]), (164, [134])]:
            for f in frames:
                add(clip, f, 102, joint=53, velocity=(0, 0, 40), note="projected path")
                add(clip, f, 103, pos=(0, 0, 1350), delay=16, note="estimated detonation point")
        add(165, 370, 108, joint=53, note="head anchor")
        add(166, 10, 109)
        for f in (148, 178, 208, 238):
            add(166, f, 124, joint=255, note="Z23 child at target position", pos=(0, 0, 0))
        add(168, 192, 117, 99, 22, velocity=(0, 0, 30), note="straight trajectory")
        add(168, 518, 118, note="actor origin")
    assert all(r["life"] and 0 < r["radius"] <= 2048 for r in out)
    return sorted(out, key=lambda r: (r["clip"], r["frame"]))


# Cues on PC not routed by a proven code event are synchronized to the
# motion, not to an arbitrary GU open_channels edge.
CUES = {
    7: [(26, 0)],
    8: [(26, 0)],
    9: [(26, 1)],
    21: [(32, 2), (84, 3)],
    24: [(20, 2)],
    25: [(20, 2)],
    26: [(46, 0)],
    55: [(30, 5)],
    56: [(30, 5)],
    103: [(100, 6)],
    131: [(20, 20)],
    132: [(90, 21)],
    133: [(2, 50), (342, 34)],
    134: [(140, 27), (330, 28)],
    135: [(30, 10), (116, 5), (200, 24)],
    136: [(90, 25)],
    137: [(158, 29), (172, 26)],
    138: [(144, 30), (212, 31)],
    139: [(146, 32), (158, 23), (250, 32)],
    140: [(146, 32), (158, 23), (250, 32)],
    141: [(150, 10), (174, 26)],
    142: [(142, 28)],
    144: [(60, 10), (280, 33), (340, 33)],
    145: [(270, 33), (345, 33)],
    148: [(160, 32), (226, 27)],
    149: [(30, 28)],
    150: [(140, 23)],
    151: [(30, 25), (162, 28)],
    153: [(110, 5), (182, 24)],
    155: [(8, 28)],
    156: [(108, 23), (252, 5)],
    157: [(34, 25)],
    158: [(72, 25)],
    160: [(10, 104), (96, 66), (96, 67)],
    161: [(50, 100)],
    162: [(92, 65), (164, 65), (350, 101)],
    163: [(134, 65), (180, 65), (232, 65)],
    164: [(134, 65)],
    165: [(88, 102), (344, 107), (370, 108)],
    166: [(10, 103), (148, 65), (208, 65)],
    167: [(100, 105), (580, 106)],
    168: [(168, 109), (192, 104), (518, 108)],
}


def array_c(rows):
    return json.dumps(rows, allow_nan=False, separators=(",", ":")).replace("[", "{").replace("]", "}")


def emit_audio(q, arc, mod, out):
    from array import array

    data = {
        name.split("\\")[-1] + str(t): fn()
        for name, t, _, _, fn in q.members(arc)
        if t in (0x1BCC4966, 0x15D782FB)
    }
    waves = {
        (name.split("\\")[-2], int(name[-2:])): fn()
        for name, t, _, _, fn in q.members(arc)
        if t == 0x79C47B59
    }
    pcm = array("h")
    sounds = [[0] * 4 for _ in range(110)]
    used = {}
    audit = {}
    for cue in sorted({5, 10, 21, 22} | {v for seq in CUES.values() for _, v in seq}):
        bank = "plus" if cue >= 100 else "base"
        seq = data[bank + str(0x1BCC4966)]
        sets = data[bank + str(0x15D782FB)]
        assert seq[:4] == b"SRQR" and sets[:4] == b"SBKR" and u32(seq, 8) == 100 and len(sets) == 11032
        (ix,) = [seq[i + 2] - 1 for i in range(52, 52 + 13200, 132) if u16(seq, i) == 4096 + cue % 100]
        assert 0 <= ix < 100
        base = 32 + 110 * ix
        key = bank, int(sets[base + 27 : base + 29])
        wave = waves[key]
        assert sets[base + 25 : base + 27] == b"\\w" and sets[base + 29] == 0
        count, rate = read("<II", wave, 96)
        assert rate == 48000 and count < 550000
        cents = read("<h", sets, base + 46)[0]
        gain = sets[base + 39]
        assert 0 < gain <= 127
        if key not in used:
            used[key] = len(pcm)
            s1 = s2 = 0
            for j in range(count):
                a = 120 + 8 * (j // 14)
                predict = wave[a]
                x, y = read("<hh", wave, 24 + 4 * (predict >> 4))
                n = (wave[a + 1 + (j % 14) // 2] >> (0 if j % 2 else 4)) & 15
                val = ((x * s1 + y * s2 + 1024) >> 11) + (((n ^ 8) - 8) << (predict & 15))
                s2, s1 = s1, max(-32768, min(32767, val))
                pcm.append(s1)
        sounds[cue] = [used[key], count, round(rate * 2 ** (cents / 1200)), gain]
        audit[cue] = dict(bank=bank, wave=key[1], gain=gain, cents=cents, samples=count)
    assert pcm.itemsize == 2 and len(pcm) < 4194304
    q.emit(mod, "em140.pcm", pcm.tobytes())
    (out / "voice.h").write_text(
        f"#define SAMPLE_COUNT {len(pcm)}\nstatic const unsigned sounds[][4]=" + array_c(sounds) + ";\n"
    )
    return audit


def prepare(verified, home, dat):
    src, e = catalog(verified, home, dat)
    active = {}
    combined = []
    for zen in [False, True]:
        for clip, seq in (CONTACT | COMMON | (ZEN if zen else {})).items():
            for f, k, t in seq:
                active[k] = max(active.get(k, 0), 2 * t or src[k]["life"])
        combined.append(emissions(zen, src, e))
        for r in combined[-1]:
            k = r["shell"]
            active[k] = max(active.get(k, 0), r["life"])
    hde, hts, directions, ids = attacks(src, active)
    for seq in combined:
        for r in seq:
            r["row"] = ids.index(r["shell"])
    return dict(src=src, shots=combined, ids=ids, turns=TURNS, audio=CUES, hits=[], moves=[]), (
        hde,
        hts,
        directions,
    )
