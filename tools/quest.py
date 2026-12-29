"""Create an offline single-monster hunt using the builder's local GU 1.4.0 files."""

import struct
from pathlib import Path
import zlib
import os

if not os.getenv("MH_PORT_ROOT"):
    raise ValueError("Set MH_PORT_ROOT to the parent of your 04_assets directory")
ROOT = Path(os.environ["MH_PORT_ROOT"]).expanduser().resolve()
from arc_tool import read_entries, unpack_one

GU = Path(os.environ.get("MH_PORT_NATIVE", ROOT / "04_assets/MHGU_romfs/romfs/nativeNX"))
EXT, QDL, GMD = 0x1BBFD18E, 0x00E0BB1C, 0x242BB29A


def arc(members):
    out = bytearray(struct.pack("<4sHHI", b"ARC\0", 17, len(members), 0))
    out.extend(bytes(((len(members) * 80 + 12 + 32767) // 32768) * 32768 - 12))
    names = set()
    for i, (name, kind, data) in enumerate(members):
        key = name.lower(), kind
        if len(name.encode("ascii")) > 63 or key in names or not data:
            raise ValueError(f"Invalid or duplicate entry {key}")
        names.add(key)
        packed = zlib.compress(data, 4)
        struct.pack_into(
            "<64s4I",
            out,
            12 + i * 80,
            name.encode("ascii"),
            kind,
            len(packed),
            len(data) | 0x40000000,
            len(out),
        )
        out.extend(packed)
    return out


def member_list(path):
    data, ver, entries = read_entries(path)
    if ver != 17:
        raise ValueError("GU ARC v17 required")
    for entry in entries:
        yield entry["name"], entry["hash"], unpack_one(data, entry)[0]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def emit_quest(dest, species, quest, title, chinese, *, main_reward=None, arena=False):
    src = GU / "loc/arc/quest/q0010334.arc"
    old, new = "0010334", f"{quest:07d}"
    tag = f"em{species & 255:03d}_{species >> 8:02d}"
    if (GU / f"loc/arc/quest/q{new}.arc").exists() or (GU / f"arc/enemy/{tag}.arc").exists():
        raise FileExistsError("Native quest or species in use")

    def fixed(b, off, name):
        raw = name.encode("ascii")
        if len(raw) >= 16:
            raise ValueError(name)
        b[off : off + 16] = raw.ljust(16, b"\0")

    names = {
        "b_m16em072_00": f"b_m{9 if arena else 16:02d}{tag}",
        "supp_" + old: "supp_" + new,
        "rem_110720": "rem_791180",
        "rem_210088": "rem_891180",
        "rem_510002": "rem_991180",
    }
    if arena:
        # Arena spawn for a large ground actor. The sanctuary is a no-trap zone.
        point = next(b for n, h, b in member_list(GU / "loc/arc/quest/q0010717.arc")
                     if n.endswith(r"\b_m09em022_00"))
        if len(point) != 32 or struct.unpack_from("<fIII", point) != (1.,1,0,1):
            raise ValueError("Unsupported Arena spawn layout")
    records = []
    # Remove Shagaru's sub-goal and reward tables, keep the GU arena and generic supplies.
    neutral = next(data[40:46] for _, k, data in member_list(GU / "loc/arc/quest/q0041016.arc") if k == EXT)
    for name, kind, body in member_list(src):
        parent, leaf = name.rsplit("\\", 1)
        data = bytearray(body)
        if leaf in names:
            if arena and leaf == "b_m16em072_00":
                data = bytearray(point)
            if leaf.startswith("rem_"):
                if main_reward is not None and leaf == "rem_110720":
                    if len(main_reward) != 184 or main_reward[:8] != struct.pack("<fI", 1.0, 1):
                        raise ValueError("Unexpected rRem reward layout")
                    data = bytes(main_reward)
                else:
                    data = struct.pack("<fI", 1.0, 1) + bytes(176)
            leaf = names[leaf]
        name = parent + "\\" + leaf.replace(old, new)
        if kind == EXT:
            if (
                struct.unpack_from("<fI", data) != (203.0, 1)
                or struct.unpack_from("<I", data, 12)[0] != 10334
                or data[20] != 16
            ):
                raise ValueError("Unexpected quest layout")
            struct.pack_into("<I", data, 12, quest)
            for pos in [32, 100]:
                if struct.unpack_from("<H", data, pos)[0] != 72:
                    raise ValueError("Unexpected target")
                struct.pack_into("<H", data, pos, species)
            data[19] = 0  # village, matches solo Quickhunt saves
            if arena:
                if (data[16],data[31]) != (1,1):raise ValueError("Unexpected quest goal")
                data[16] = 0  # Hunt (capture OR slay), as in GU 10106/10107.
                data[20] = 9
            data[40:46] = neutral
            data[214] = 0
            for lang in ["chS", "chT", "eng", "spa", "ita", "fre", "ger"]:
                pos = data.index(f"{old}_{lang}".encode("ascii"))
                fixed(data, pos, f"{new}_{lang}")
        elif kind == QDL:
            for pos in range(12, len(data), 20):
                label = data[pos : pos + 16].split(b"\0")[0].decode("ascii")
                if label in names:
                    fixed(data, pos, names[label])
        elif kind == GMD:
            if struct.unpack_from("<I", data, 24)[0] != 7:
                raise ValueError("Unexpected quest text")
            lang = name.split("\\")[0]
            zh = lang in ("chS", "chT")
            target = chinese if zh else title
            goal = ("狩猎" + target) if zh else ("Hunt " + target)
            label = ("questData_" + new).encode("ascii")
            strings = ("\0".join([target, "Relink", goal, "", goal, "", ""]) + "\0").encode()
            data = data[:40] + label + b"\0" + strings
            struct.pack_into("<II", data, 32, len(strings), len(label))
        if kind in (EXT, QDL, GMD):
            write(dest / (name.replace("\\", "/") + {EXT: ".ext", QDL: ".qdl", GMD: ".gmd"}[kind]), data)
        records.append((name, kind, data))
    write(dest / f"loc/arc/quest/q{new}.arc", arc(records))
    return dict(
        quest_id=quest,
        category="village",
        star=3,
        group=[0, 0, 0],
        unlock={"kind": "always"},
        required_species=species,
    )
