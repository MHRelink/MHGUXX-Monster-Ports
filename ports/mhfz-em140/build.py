"""Build the two em140 independent Relink quests from the verified 0.3 exports."""

from pathlib import Path
from struct import pack, pack_into, unpack_from
from hashlib import sha256
from io import BytesIO
import argparse
import json
import os
import subprocess
import sys
from PIL import Image
import fz_ai
import combat
import effects

HERE = Path(__file__).resolve().parent


def verified(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"Changed source: {path}")
    return data


# GU item IDs are local to this mod; not MHF server inventory IDs.
MATERIALS = [
    (
        "司银龙的流壳",
        "司銀龍的流殼",
        "司銀龍の流殻",
        "Harudo Shell",
        "冷却后仍泛着水波纹的银白甲壳。",
        19,
        3200,
    ),
    (
        "司银龙的流鳞",
        "司銀龍的流鱗",
        "司銀龍の流鱗",
        "Harudo Scale",
        "层层相叠，如同凝固的水银。",
        18,
        2800,
    ),
    ("司银龙的坚角", "司銀龍的堅角", "司銀龍の堅角", "Harudo Horn", "缠绕着银色金属的坚硬龙角。", 21, 5000),
    ("司银龙的锐爪", "司銀龍的銳爪", "司銀龍の鋭爪", "Harudo Claw", "布满细小银色沟槽的利爪。", 22, 4200),
    (
        "司银龙的流玉",
        "司銀龍的流玉",
        "司銀龍の流玉",
        "Harudo Gem",
        "内部有流银缓缓旋转的罕见宝玉。",
        20,
        12000,
    ),
    (
        "司银龙的辿异角",
        "司銀龍的辿異角",
        "司銀龍の辿異角",
        "Zenith Horn",
        "辿异种头部生长出的巨大银角。",
        21,
        15800,
    ),
]
ITEMS = [
    dict(
        id=23140 + i,
        name={"chS": cn, "chT": tw, "jpn": jp, "eng": en},
        description={"chS": info, "chT": tw, "eng": en + " from a Harudomerugu."},
        rarity=8 + i // 2,
        max_carry=99,
        icon_type=icon,
        icon_color=1,
        sell_price=price,
    )
    for i, (cn, tw, jp, en, info, icon, price) in enumerate(MATERIALS)
]
IDS = {item["id"] for item in ITEMS}
SLOTS = {
    0x58A15856: 0,
    0x76820D81: 4,
    0x70BB64BA: 26,
    0x5653C1B0: 28,
    0x1AC7B52D: 30,
    0x59D9C3DA: 32,
    0x48E8AC29: 33,
    0x1BBC291E: 34,
    0x4BF84F6F: 40,
    0x56D892D0: 41,
    0x197E4D7A: 42,
    0x15E98D21: 43,
    0x947F3C8: 44,
}


def extras(tag, attacks, loot):
    hde, hts, directions = attacks
    dtp = bytearray(77)
    pack_into("<4sIHB", dtp, 0, b"DTP\0", 20160203, 1, 1)
    dtp.extend(bytes([0, 2, 2, 1]) + pack("<BB2xfBB2x", 0, 3, 365.0, 0, 37))
    psb = pack("<IBB", 0x14120103, len(loot) + 1, 0) + bytes([255]) * 20
    psb += b"".join(pack("<BBH", weight, 1, item) for item, weight in loot) + b"\xff\xff\0\0" * (
        80 - len(loot)
    )
    assert len(psb) == 346 and sum(w for _, w in loot) == 100
    return [
        (rf"enemy\hit_data\{tag}_attackdata", 0x70BB64BA, hde),
        (rf"enemy\hit_data\{tag}_hitsize", 0x5653C1B0, hts),
        (rf"enemy\dt_base\{tag}_dtbparts", 0x1BBC291E, dtp),
    ] + [(rf"enemy\hagi\hagi_s{j}_{tag}", 0x33A84E14, psb) for j in range(5)]


def enemy(variant, tag, loot, attacks):
    file, digest = [
        ("em074_01_audio.arc", "2aac9c44ec4f61b91c526ac95f87e543e39397113a47aa6cf18188f39044ffc3"),
        ("em074_02_audio_plus.arc", "9a5f5b88440d0c71c46b29b556d28ed83cccd31a6dd0b8159111c19ae080e570"),
    ][variant - 1]
    src = SRC / "combat-test" / file
    original = verified(src, digest)
    omit = {name for name, *_ in q.members(original) if not name.startswith("enemy\\")}

    def add(name, kind, read):
        if kind == 0x1AC7B52D:
            body = read()
            return [(name, kind, body)] + extras(tag, attacks, loot)

    arc = q.archive(src, add, omit=omit)
    resources = []
    for name, t, _, _, read in q.members(arc):
        if t == 0x76820D81:
            lmt = read()
        if t in SLOTS:
            resources.append(dict(slot=SLOTS[t], path=name))
        if t == 0x33A84E14:
            resources.append(dict(slot=46 + int(name.split("hagi_s")[1][0]), path=name))
    assert sorted(r["slot"] for r in resources) == sorted(SLOTS.values()) + list(range(46, 51))
    assert all(tag in r["path"] for r in resources)
    q.emit(NX, "arc/enemy/" + tag + ".arc", arc)
    return resources, lmt, original


def icon(tag, variant):
    data = verified(
        FZ / "dat/micon128.bin", "ee1362fdb39a469656e0f0030cba894f2532b2844ed9a89150beb59003dde93d"
    )
    # Selected by matching the silver/red profile in the local icon sheet.
    off, n = unpack_from("<II", data, 4 + 117 * 8)
    with Image.open(BytesIO(data[off : off + n])) as im:
        assert im.size == (128, 128)
        rgba = im.convert("RGBA").tobytes()
    tex = bytearray(pack("<4s5I", b"TEX\0", 0x200080A0, 0x04002001, 0x10701, len(rgba), 0))
    tex.extend(bytes(len(rgba)))
    for i in range(0, len(rgba), 16):
        y, x = divmod(i, 512)
        addr = 24 + 512 * (x // 64 * 16 + y // 8) + (x % 64 // 32) * 256
        addr += (y % 8 // 2) * 64 + (x % 32 // 16) * 32 + y % 2 * 16
        tex[addr : addr + 16] = rgba[i : i + 16]
    key = rf"GUI\shiginryu\{tag}"
    q.emit(NX, key.replace("\\", "/") + ".tex", tex)
    return dict(code=19840 + variant, path=key)


def controller(lmt, zenith, ai, timeline, directions):
    moves = []
    ids = {1, 7, 8, 9, 11, 25, 26, 61, 68}
    for slot, clips in ai["slots"].items():
        if zenith or slot < 30:
            ids.update(clips)
    for i in sorted(ids):
        p = unpack_from("<I", lmt, 8 + i * 4)[0]
        assert p
        frames = unpack_from("<I", lmt, p + 8)[0]
        m = dict(id=i, clip=i, next=68 if i == 68 else ai["chain"].get(i, 1))
        if i == 1:
            m["interrupt"] = 2
        if i in ai["cut"]:
            m["end"] = ai["cut"][i]
            assert m["end"] < frames
        if i in (21, 24, 25, 26, 103) or i >= 131:
            m["track"] = True
        m["last"] = m.get("end", frames - 1)
        moves.append(m)
    hits = combat.windows(moves, zenith, timeline["src"])
    timeline["hits"].append(hits)
    timeline["moves"].append({m["id"]: m["last"] for m in moves})
    for m in moves:
        m.pop("last")
        windows = []
        for r in hits:
            if r["clip"] == m["id"]:
                r["row"] = timeline["ids"].index(r["shell"])
                windows.append({k: r[k] for k in ("row", "start", "stop", "channel")})
        if windows:
            m["hits"] = windows
    assert all(m["next"] in ids for m in moves)
    return dict(
        initial=1,
        reaction=61,
        slain=68,
        callback=True,
        actions=True,
        pose_joints=list(range(62)),
        preserve_area=True,
        attack_rows=len(directions),
        directions=directions,
        moves=moves,
        encounter=dict(
            attack=5.3 if zenith else 4.0,
            defense=0.82 if zenith else 0.95,
            enraged_attack=6.7 if zenith else 5.0,
        ),
        rewards=[dict(slot=1, parts=1, items=[[80, 1, 23145 if zenith else 23142], [20, 1, 23144]])],
    )


def quest(tag, species, variant, code, loot):
    hard = variant == 2
    number = 11914000 + variant
    stage = 16 if hard else 3
    titles = {
        "chS": (
            "圣域的银刃",
            "讨伐一头辿异种司银龙",
            "圣域里出现了巨角的司银龙。\r\n它腾空后，尽快离开正面！",
        )
        if hard
        else ("雪山流银", "讨伐一头司银龙", "雪山８区有银色的巨龙出没。\r\n请带好热饮，小心它的扫尾。"),
        "chT": ("聖域的銀刃", "討伐一頭辿異種司銀龍")
        if hard
        else ("雪山流銀", "討伐一頭司銀龍", "請帶好熱飲，前往雪山８區。"),
    }
    for lang in ["eng", "fre", "spa", "ger", "ita"]:
        titles[lang] = (
            ("Blades of Silver", "Slay a Zenith Harudomerugu")
            if hard
            else ("Silver on the Summit", "Slay a Harudomerugu", "Head for Area 8. Bring Hot Drinks!")
        )
    rem = q.reward_table([dict(item=i, weight=w, quantity=1) for i, w in loot], IDS)
    star = 14 if hard else 11
    template = q.ArenaQuest(
        11408,
        number,
        None,
        84 if hard else 68,
        rem,
        stat_ranks=(86, 84),
        star=star,
        payout=q.Payout(1200, 21000 if hard else 12600, 0, 860, 0),
    )
    q.build_arena_quests(
        GU,
        NX,
        [template],
        species,
        tag,
        stage,
        None if hard else (1100.0, 274.0, 1772.0),
        titles,
        fixed_size_percent=100,
    )
    file = NX / f"loc/arc/quest/q{number}.arc"
    if not hard:
        # Area, yaw and coordinates match the original snowy mountain quest 11353.
        source = GU / "loc/arc/quest/q0011353.arc"
        (spawn,) = {
            read()[12:]
            for name, t, _, _, read in q.members(source.read_bytes())
            if t == q.BOSS_SET and len(read()) == 32 and unpack_from("<I", read(), 12)[0] == 8
        }
        assert unpack_from("<I4f", spawn) == (8, -176.0, 1100.0, 274.0, 1772.0)

        def patch(name, t, read):
            if t == q.BOSS_SET and name.endswith(tag):
                return name, read()[:12] + spawn

        file.write_bytes(q.archive(file, patch))
    return dict(
        quest_id=number,
        category="hub",
        star=star,
        prowler=False,
        group=[0, 0, 1],
        unlock=dict(kind="mirror", quest_id=11408 if hard else 11106),
        required_species=species,
        player_start_area=0,
        icons=[code],
    )


def build():
    OUT.mkdir(parents=True, exist_ok=False)
    os.environ.update(TEMP=str(OUT), TMP=str(OUT), TMPDIR=str(OUT))
    ai = fz_ai.generate(OUT, verified, FZ, SRC / "dat-plain")
    timeline, attacks = combat.prepare(verified, FZ, SRC / "dat-plain")
    content = dict(items=ITEMS, monsters=[], quests=[])
    for v in (1, 2):
        tag = f"em074_0{v}"
        species = 74 + 256 * v
        hard = v == 2
        loot = [(23140, 30), (23141, 32), (23143, 20), (23142 if not hard else 23145, 14), (23144, 4)]
        resources, lmt, original = enemy(v, tag, loot, attacks)
        art = icon(tag, v)
        en = ("Zenith " if hard else "") + "Harudomerugu"
        names = [
            ("辿異種" if hard else "") + "ハルドメルグ",
            en,
            None,
            None,
            None,
            None,
            None,
            ("辿異種" if hard else "") + "司銀龍",
            ("辿异种" if hard else "") + "司银龙",
        ]
        content["monsters"].append(
            dict(
                id=species,
                name=en,
                names=names,
                actor="common",
                resources=resources,
                texture=art,
                alerts_hunters=True,
                ailments=dict(allow_capture=False, base_thresholds=True),
                controller=controller(lmt, hard, ai, timeline, attacks[2]),
            )
        )
        content["quests"].append(quest(tag, species, v, art["code"], loot))
    timeline["sounds"] = combat.emit_audio(q, original, MOD, OUT)
    effects.compile(q, original, MOD, OUT, timeline, verified, SRC / "reference")
    (OUT / "combat.json").write_text(json.dumps(timeline, separators=(",", ":")) + "\n", encoding="ascii")
    text = json.dumps(content, ensure_ascii=False, separators=(",", ":"))
    (MOD / "content.json").write_bytes(text.encode())
    (OUT / "hunt.h").write_text(
        "static const char content[]=" + json.dumps(text, ensure_ascii=False) + ";\n", encoding="utf8"
    )
    (MOD / "mod.ini").write_text(
        """[mod]
id = mhfz-em140
name = 司银龙 · 雪山流银
version = 0.6.1
kind = wasm
api = 1
game = 1.4.0
wasm = shiginryu.wasm
""",
        encoding="utf8",
        newline="\r\n",
    )
    subprocess.run(
        [
            CLANG,
            "--target=wasm32",
            "-std=c17",
            "-Oz",
            "-ffreestanding",
            "-nostdlib",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-Wl,--no-entry,--export-memory,--strip-all",
            "-I",
            SDK / "sdk/runtime-mod/wasm",
            "-I",
            SDK / "runtime",
            "-I",
            OUT,
            HERE / "main.c",
            "-o",
            MOD / "shiginryu.wasm",
        ],
        check=True,
    )
    assert text.encode() in (MOD / "shiginryu.wasm").read_bytes()
    print("Built", MOD)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, required=True, help="Parent of 04_assets (see README)")
    cli.add_argument(
        "--tools", type=Path, required=True, help="Trusted directory containing frontier_quest.py"
    )
    cli.add_argument(
        "--sdk", type=Path, required=True, help="Relink checkout with runtime and sdk/runtime-mod/wasm"
    )
    cli.add_argument("--cc", type=Path, required=True, help="Clang executable with wasm32 and wasm-ld")
    cli.add_argument("--out", type=Path, required=True, help="New output directory outside the game")
    args = cli.parse_args()
    if not __debug__ or sys.byteorder != "little":
        cli.error("Use little-endian Python without -O or PYTHONOPTIMIZE")
    if os.path.lexists(args.out):
        cli.error(f"Refusing to replace {args.out}")
    assets = args.root.resolve() / "04_assets"
    GU = assets / "MHGU_romfs/romfs/nativeNX"
    FZ = assets / "MHF-Z"
    SRC = assets / "em140"
    SDK = args.sdk.resolve()
    CLANG = args.cc.resolve(strict=True)
    TOOLS = args.tools.resolve()
    OUT = args.out.resolve()
    MOD = OUT / "runtime_mods/mhfz-em140"
    NX = MOD / "romfs/nativeNX"
    if (
        not (SDK / "sdk/runtime-mod/wasm/rmod_wasm.h").is_file()
        or not (SDK / "runtime/mod_native_monster.h").is_file()
    ):
        cli.error("Expected the Relink WASM headers and monster v2 API under --sdk")
    verified(
        TOOLS / "frontier_quest.py", "1b81412985f3f6a37749d8eafc293f9f56f2310b323efa0adf9662bb3c31a88d"
    )
    sys.path.insert(0, str(TOOLS))
    import frontier_quest as q

    build()
