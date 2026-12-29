"""Convert the local motion effects, mesh strips and GOB textures for the Relink scene API."""

from combat import read, u16, u32, coords, array_c, pack
import math
import re
from PIL import Image

LAYER_HASH = [
    "ccbbe81a650c794ab4a3981d9a6530118bcc11ef696099ee7ed00c50e4fc5a74",
    "1bd0d6ec087f73f5f729132235ffcfa038a0af699162b20ef4bff1613a61f33b",
    "4d2dfcb84f0b6610b890644d238955914aa5262b53a78d41f8061cd4afa22ba9",
    "8d3c7efcae175533937de58a982e672f9c2214306fe5c0bcaf1473c6e96a943e",
    "11cf6b1ab1eccd8bafd1d37e8a4429fd94268c3178a3b73fe35531da2749e55b",
    "1ee1543ed4ccc50af0f363760e290c088c36d51fa599dee7569692c311815c6b",
    "dfbe81fc3f1760789c8211d0fc896bcec6b6de64e89b5597eb5490d3b36603fd",
]


def timeline(raw, moves):
    entries = []
    start = 12 + 4 * u16(raw, 2)
    for p in range(start, start + 32 * u16(raw, 4), 32):
        x, y, z, clip, frame, joint, sel, bank, flags = read("<3f6H", raw, p)
        clip -= 1000
        if clip not in moves:
            continue
        assert joint < 62 and 1170 <= bank <= 1173 and flags in (0, 2, 3, 8, 72, 128)
        entries.append([clip, frame, joint, bank, sel, flags, [x, y, z], "layer7"])
    assert len(entries) == 156

    def fx(clip, fr, joint, sel, bank=1170):
        entries.append([clip, fr, joint, bank, sel, 0, [0, 0, 0], "callback/anchor adapted"])

    for clip, fr, joints in [
        (134, 140, [53]),
        (138, 10, [41, 46]),
        (139, 50, [46]),
        (140, 50, [41]),
        (141, 30, [40, 45]),
        (142, 10, [40, 45]),
        (148, 130, [22]),
        (150, 40, [40, 45, 53, 22]),
        (151, 30, [40, 45, 53, 22]),
        (153, 40, [40, 45, 53, 22]),
        (156, 2, [40, 45, 53, 22]),
        (168, 40, [22]),
    ]:
        for j in joints:
            fx(clip, fr, j, 12)
    for clip, fr, j in [
        (134, 330, 53),
        (139, 390, 46),
        (140, 390, 41),
        (141, 370, 40),
        (142, 270, 45),
        (153, 280, 53),
        (155, 136, 53),
        (156, 320, 53),
        (158, 126, 53),
        (168, 468, 22),
    ]:
        fx(clip, fr, j, 15)
        fx(clip, fr + ({134: 0, 156: 0, 158: 40}.get(clip, 20)), j, 10, 1171 if clip == 134 else 1170)
    for clip, fr in [(135, 30), (164, 90)]:
        fx(clip, fr, 53, 4)
        fx(clip, fr, 53, 5)
    for clip, fr in [(144, 60), (166, 180), (167, 580)]:
        fx(clip, fr, 255, 11)
    for fr in range(50, 211, 20):
        fx(161, fr, 53, 2, 1171)
    for fr in range(350, 511, 20):
        fx(162, fr, 53, 11)
    for clip, fr, bank, sel in [
        (133, 2, 1170, 14),
        (131, 20, 1170, 0),
        (132, 90, 1173, 11),
        (165, 88, 1173, 4),
    ]:
        fx(clip, fr, 255, sel, bank)
    return sorted(entries, key=lambda x: (x[0], x[1]))


def untile(d):
    size = u32(d, 8)
    w = size >> 6 & 8191
    h = size >> 19
    assert w == h and w in (64, 128, 256) and len(d) == 24 + w * h * 4
    out = bytearray(w * h * 4)
    height = min(h // 8, 16)
    for i in range(0, len(out), 16):
        y, x = divmod(i, w * 4)
        gob = (y // (8 * height) * (w // 16) + x // 64) * height + y // 8 % height
        addr = 24 + 512 * gob + (x // 32 % 2) * 256 + (y % 8 // 2) * 64 + (x // 16 % 2) * 32 + y % 2 * 16
        out[i : i + 16] = d[addr : addr + 16]
    return Image.frombytes("RGBA", (w, h), bytes(out))


def sample(keys, t, default):
    if not keys:
        return default
    prev = keys[0]
    for stop, val in keys:
        if stop >= t:
            w = max(0.0, (t - prev[0]) / max(1, stop - prev[0]))
            return [a + (b - a) * w for a, b in zip(prev[1], val)]
        prev = stop, val
    return keys[-1][1]


def compile(q, arc, mod, out, data, verified, reference):
    source = [verified(reference / f"layer-{i + 1}.bin", h) for i, h in enumerate(LAYER_HASH)]
    assets = {
        (k, n.split("\\")[-1]): fn()
        for n, k, _, _, fn in q.members(arc)
        if n.startswith("effect\\") and k in (0x58A15856, 0x2749C8A8, 0x241F5DEB)
    }
    ev = data["effects"] = timeline(source[-1], data["moves"][1])
    needed = {(e[3], e[4]) for e in ev}
    for shots in data["shots"]:
        for r in shots:
            pair = data["src"][r["shell"]]["fx"]
            if pair:
                needed.add(pair)
    atlas = Image.new("RGBA", (1024, 1024))
    tiles = {}
    meshes = {}
    types = []
    vertices = bytearray()
    indices = bytearray()
    keys = bytearray()

    def mesh_id(m):
        if m in meshes:
            return meshes[m]
        name = f"m{m}"
        d = assets[0x58A15856, name]
        mat = assets[0x2749C8A8, name]
        tex = re.search(rb"effect\\frontier_em074_02\\(t\d+)\x00", mat)[1].decode()
        if tex not in tiles:
            i = len(tiles)
            assert i < 16
            im = untile(assets[0x241F5DEB, tex])
            xx, yy = i % 4 * 256, i // 4 * 256
            tiles[tex] = xx, yy, im.width
            atlas.paste(im, (xx, yy))
        xx, yy, w = tiles[tex]
        nv = u32(d, 12)
        offset = u32(d, 52)
        index = u32(d, 56)
        assert index - offset == 24 * nv
        first = len(vertices) // 20
        start = len(indices) // 2
        assert first + nv <= 65535
        for p in range(offset, index, 24):
            uv = [t % 1 if t < 0 or t > 1 else t for t in read("<ee", d, p + 16)]
            vertices.extend(
                pack(
                    "<5f",
                    *coords(d, p),
                    (xx + 0.5 + uv[0] * (w - 1)) / 1024,
                    (yy + 0.5 + uv[1] * (w - 1)) / 1024,
                )
            )
        strip = []
        for p in range(index, index + 2 * u32(d, 16), 2):
            k = u16(d, p)
            if k == 65535:
                strip.clear()
                continue
            assert k < nv
            strip.append(first + k)
            if len(strip) >= 3:
                a, b, c = strip[-3:]
                if a != b and b != c and a != c:
                    indices.extend(pack("<HHH", a, b, c) if len(strip) % 2 else pack("<HHH", b, a, c))
        meshes[m] = len(types)
        types.append([start, len(indices) // 2 - start])
        return meshes[m]

    routes = {}
    layers = []
    report = {}
    tables = {}
    for bank, sel in sorted(needed):
        if bank not in tables:
            raw = source[bank - 1170]
            pos = 28
            tables[bank] = []
            for n, size in enumerate((112, 24, 16, 16, 56, 140)):
                end = pos + u16(raw, 2 + n * 2) * size
                tables[bank].append([raw[p : p + size] for p in range(pos, end, size)])
                pos = end
            assert pos == len(raw)
        rows, vec, col, _, short, wide = tables[bank]
        lo = len(layers)
        catalog = []
        for r in rows:
            if u16(r, 80) != sel:
                continue
            broad = u32(r, 84) & 1
            delay = u16(r, 78)
            rate = read("<f", r, 92)[0]
            rate = rate if rate >= 0.01 else 1.0
            for df in wide if broad else short:
                if u16(df, 4) != u16(r, 76) or u16(df, 6) > 1:
                    continue
                m = u16(df, 8)
                m = m if u16(df, 6) == 1 and m < 120 else 32768 + m
                if (0x58A15856, f"m{m}") not in assets:
                    continue
                life = min(
                    900, max(1, math.ceil(u16(df, 12) * rate))
                )  # shortcut: bound looping particles to longest em140 move

                def curve(key):
                    return [(u32(a, 12), coords(a, 0)) for a in vec if key and a[18] == key]

                motion = curve(u16(df, 14))
                scale = curve(0 if broad else u16(df, 18))
                color = [(u32(a, 0), a[8:12]) for a in col if a[6] == u16(df, 110 if broad else 32)]
                first = len(keys) // 28
                for t in range(0, life, 2):
                    v = sample(motion, t / rate, (0, 0, 0))
                    s = sample(scale, t / rate, (1, 1, 1))
                    rgba = sample(color, t / rate, (255,) * 4)
                    pos = [x + y for x, y in zip(coords(r, 0), v)]
                    size = [x * y for x, y in zip(coords(r, 48), s)]
                    assert all(math.isfinite(x) for x in pos + size)
                    keys.extend(pack("<6f4B", *pos, *size, *(round(x) for x in rgba)))
                layers.append([mesh_id(m), delay, life, first])
                catalog.append([m, delay, life])
        routes[bank, sel] = (lo, len(layers) - lo)
        report[f"{bank}:{sel}"] = catalog
    data["particles"] = dict(hashes=LAYER_HASH, routes=report, meshes=list(meshes), textures=list(tiles))
    q.emit(mod, "silver.rgba", atlas.tobytes())
    q.emit(mod, "silver.bin", keys + vertices + indices)
    assert len(vertices) + len(indices) + len(keys) < 8 * 1024 * 1024 and len(keys) % 28 == 0
    header = f"#define KEYS {len(keys) // 28}\n#define VERTS {len(vertices) // 20}\n#define INDICES {len(indices) // 2}\n"

    def add(typ, name, values):
        nonlocal header
        header += "static const " + typ + " " + name + "=" + array_c(values) + ";\n"

    add("Mesh", "mesh[]", types)
    add("Layer", "layers[]", layers)
    add(
        "Effect",
        "effects[]",
        [[c, t, j, *routes[bank, sel], flags, v] for c, t, j, bank, sel, flags, v, _ in ev],
    )
    add("Cue", "cues[]", [[m, f, k] for m, seq in data["audio"].items() for f, k in seq])
    add("Turn", "turns[]", [[m, *v] for m, seq in data["turns"].items() for v in seq])
    shots = []
    for z, seq in enumerate(data["shots"]):
        for r in seq:
            assert r["frame"] <= data["moves"][z][r["clip"]]
            shots.append(
                [
                    z,
                    *[
                        r[k]
                        for k in (
                            "clip",
                            "frame",
                            "shell",
                            "joint",
                            "angle",
                            "row",
                            "life",
                            "delay",
                            "radius",
                            "offset",
                            "start",
                            "end",
                            "velocity",
                        )
                    ],
                    *routes.get(data["src"][r["shell"]]["fx"], (0, 0)),
                ]
            )
    add("Shot", "shots[]", shots)
    add("float", "sine[91]", [round(math.sin(math.radians(i)), 8) for i in range(91)])
    (out / "events.h").write_text(header)
    print(
        "Effects",
        len(ev),
        len(layers),
        len(types),
        len(tiles),
        "blank routes:",
        [k for k, v in report.items() if not v],
    )
