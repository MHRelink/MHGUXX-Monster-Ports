"""Read em140's two PC dispatchers and shared EMD scripts. Never load either DLL."""

from hashlib import sha256
from struct import unpack_from
import json

SD = "69b65205b1f23a6989395cd811c414d410fe43d7acd3c33a565e2c564ad184f4"
HD = "95c580195f4080d2e9582c8c9df36abeb280476e088b6366583c5f138da8f301"
EMD = "db0d1f33e58129814cea48857d930d609e0c346490eaf5e11a4e1f78135cc74a"
# File offsets of the clip operands (push), in state order, not numeric clip order.
SITES = {
    1: [0xDF3D2D, 0xDF40E6],
    2: [0xDF4226],
    3: [0xDF43D5],
    4: [0xE4685],
    5: [0xDF442B],
    6: [0xDF4585],
    7: [0xDF45B2],
    8: [0xDF46A9, 0xDF4708],
    9: [0xDF4755],
    10: [0xDF479F],
    11: [0xDF47E5],
    12: [0xDF4825],
    15: [0xDF498F, 0xDF49BC],
    16: [0xDF4A37],
    17: [0xDF4BC5],
    19: [0xDF4C45],
    20: [0xDF4CA2, 0xDF4D6A],
    21: [0xE4705],
    22: [0xDB5555],
    23: [0xDF4DB5],
    25: [0xDF4AFD],
    26: [0xDF44C8],
    27: [0xDF4545],
    28: [0xDF4E3F],
    30: [0x56391],
    31: [0x563C3, 0x565FC],
    32: [0x567D2],
    33: [0x567E2],
    34: [0x56825],
    35: [0x56D2F],
    36: [0x56D91],
    37: [0x56B79],
}


def word(b, p):
    return unpack_from("<I", b, p)[0]


def client(b, hd):
    pe = word(b, 60)

    def half(p):
        return unpack_from("<H", b, p)[0]

    assert b[pe : pe + 4] == b"PE\0\0" and half(pe + 24) == 267
    sections = [unpack_from("<III", b, pe + 24 + half(pe + 20) + 40 * i + 12) for i in range(half(pe + 6))]

    def ptr(p):
        r = word(b, p) - word(b, pe + 52)
        return next(file + r - va for va, n, file in sections if va <= r < va + n)

    def scalar(p):
        return unpack_from("<f", b, ptr(p))[0]

    desc = ptr(ptr((0x86D63C if hd else 0x8529BC) + (140 - 132) * 4) + 1)
    addr = ptr(ptr(0x852B91 if hd else 0x838091) + 140 * 40)
    limits = unpack_from("<4f", b, addr)
    assert limits == (600, 1200, 2500, 4000)
    roots = ptr(desc)
    root, special = ptr(roots + 8), ptr(roots)
    scripts = []
    for i in range(26):
        start = ptr(ptr(desc + 72) + 4 * i)
        scripts.append(b[start : b.index(b"\xff\x02", start, start + 64)])
    base = ptr(0xE0F436 if hd else 0xDEF836)
    zen = ptr(0x6ED9B if hd else 0x54A4B)
    normal, override = ptr(base + 0xA34), ptr(zen + 0xA34)
    assert ptr(base + 0xA7C) == ptr(zen + 0xA7C)
    assert override + 8 + unpack_from("<i", b, override + 4)[0] == normal

    # The EMD[0x24] loads are paired writes to script slots 3,4 via vtable +0xa7c.
    def pair(site):
        assert b[site - 1] == b[site + 29] == 0x24 and b[site] == b[site + 30] == 0x8B
        assert word(b, site + 10) == 0xA7C and b[site + 15 : site + 17] == b"\x6a\x03"
        a, c = word(b, site + 2), word(b, site + 32)
        assert a % 4 == c % 4 == 0
        return [a // 4, c // 4]

    pairs = [pair(normal + x) for x in (0x1BA, 0x18B, 0x149)]
    jump = ptr(override + 0x62)
    pairs += [pair(ptr(jump + i * 4) + 9) for i in range(4)]
    assert pairs == [[147, 148], [149, 150], [151, 152], [480, 484], [481, 485], [482, 486], [483, 487]]
    q, zq = ptr(base + 0xA44), ptr(zen + 0xA44)

    def hp(p, offsets):
        return [round(100 * scalar(p + x)) for x in offsets]

    standard = hp(q, [0xAE, 0xFA, 0x114, 0x12A])
    mid = hp(zq - 0xA0, [0x18, 0x28, 0x35])
    top = hp(zq - 0xA0, [0x4C, 0x59, 0x66, 0x73])
    assert (standard, mid, top) == ([80, 50, 25, 5], [75, 50, 25], [80, 60, 40, 20])
    grades = ptr(override + 0x3A)
    levels = zq + 0x6C + unpack_from("<i", b, zq + 0x68)[0]
    assert (
        b[grades : grades + 19] == b[levels + 64 : levels + 83] == bytes([0, 1, 2, 3] + [4] * 11 + [0] * 4)
    )
    assert scalar(zq + 0x1A1) == 1000 and b[zq + 0x244 : zq + 0x246] == b"\x24\x02"
    start = ptr(zen + 600 + 35 * 4)
    flags = ptr(start + 0x15B)
    value = ptr(ptr(start + 0x162) + 4)
    assert b[flags : flags + 19] == bytes([0, 1, 1, 1] + [2] * 11 + [0] * 4)
    assert b[value : value + 7] == bytes.fromhex("c6 86 a8 01 00 00 01")
    clear = ptr(zen + 600 + 4) + 0x803
    assert b[clear : clear + 7] == bytes.fromhex("c6 86 a8 01 00 00 00")
    return (
        ptr,
        base,
        zen,
        dict(
            pairs=pairs,
            limits=limits,
            hp=[standard] * 3 + [[], mid, mid, top],
            root=b[root : root + 66],
            special=b[special : special + 117],
            scripts=scripts,
        ),
    )


def clips(sd, hd, s, h):
    def read(group, slot, sites, zen=False):
        result = []
        for site in sites:
            offset = 200 * group + slot * 4
            delta = site - s[0](s[1 + zen] + offset)
            assert 0 <= delta < 2200, (group, slot, delta)
            other = h[0](h[1 + zen] + offset) + delta
            assert sd[site] in (0x68, 0x6A)
            n = 5 if sd[site] == 0x68 else 2
            assert sd[site : site + n] == hd[other : other + n], (hex(site), hex(other))
            result.append(word(sd, site + 1) if n == 5 else sd[site + 1])
        return result

    slots = {i: read(3, i, v, i >= 30) for i, v in SITES.items()}
    assert slots[1] == read(3, 1, [0x55A45, 0x5621F], True) == [131, 132]
    assert slots[25] == read(3, 25, [0x562CF], True) == [156]
    for i in slots.keys() - {1, 25}:
        if i < 30:
            assert s[0](s[1] + 600 + 4 * i) == s[0](s[2] + 600 + 4 * i)
    assert read(1, 1, [0xDF16FF, 0xDF16F7, 0xDF16F3]) == [7, 8, 9]
    assert read(1, 2, [0xDF1820, 0xDF1844]) == [25, 26] and read(0, 1, [0xDF00E5]) == [11]
    assert [unpack_from("<f", sd, s[0](p))[0] for p in (0xDF158D, 0xDF15D6)] == [16, 54]
    # Distinguish a new action request from a second clip within the same action.
    chains = {25: 26}
    for seq in slots.values():
        chains.update(zip(seq, seq[1:]))
    cuts = {}
    for i, j, p, at in [
        (5, 26, 0xDF4471, 0xDF444A),
        (26, 27, 0xDF4504, 0xDF44DD),
        (16, 25, 0xDF4A98, 0xDF4A71),
        (34, 37, 0x56A52, None),
    ]:
        assert sd[p : p + 4] == bytes([106, j, 106, 3])
        first = slots[i][-1]
        chains[first] = slots[j][0]
        if at:
            cuts[first] = int(unpack_from("<f", sd, s[0](at + 2))[0])
    assert cuts == {136: 116, 157: 58, 150: 196} and word(sd, 0xDF4CFD) == 0x10624DD3
    return slots, chains, cuts


def decode_macro(i, code):
    # Compile the small set of em140 forms, rejecting any unrecognised suffix.
    hx = bytes.fromhex
    if i == 0:
        assert not code
        return {}
    if i == 2:
        assert code == hx(
            "7d00017d0110 79000100790101 05030100 7902 05010300 7903 7d02 06020000 05010300 05010200 79000100790101 05030100 7902 84 7903 7d03"
        )
        return dict(standard="1:3,1:2,query0 ? 3:1 : 84", zenith="query0 ? 3:1 : 1:3")
    skip = code.startswith(hx("79000102790101847902"))
    if skip:
        assert code.endswith(hx("7903"))
        code = code[10:-2]
    turn, angle = 255, 0
    face = hx("05010100")
    if code.startswith(face):
        turn, code = 0, code[4:]
    elif code.startswith(hx("1400")):
        if code[3:7] == face:
            assert code[7:9] == hx("1402")
            turn, code = code[2], code[9:]
        else:
            assert code[7:] == hx("1401841402")
            angle, code = code[2], code[3:7]
    wall = code.startswith(hx("79000103790101"))
    if wall:
        assert code[7:11] == hx("05010200") and code[15:17] == hx("7902")
        assert code[11:15] == code[17:21] and code[21:] == hx("7903")
        code = code[11:15]

    def slot(data):
        assert len(data) == 4 and data[:2] == hx("0503") and not data[3], (i, data.hex())
        return data[2]

    if code.startswith(hx("78000080")):
        assert code[8:10] == hx("7801") and code[14:] == hx("7802")
        pos, neg = slot(code[4:8]), slot(code[10:14])
    elif code.startswith(hx("200001200180")):
        assert code[10:12] == hx("2002") and code[16:] == hx("2003")
        pos, neg = slot(code[6:10]), slot(code[12:16])
    else:
        pos = neg = slot(code)
    return dict(
        positive=pos, negative=neg, turn=turn, min_angle=angle, skip_query2=skip, backstep_query3=wall
    )


def script(b, start, index):
    p = start

    def expect(*values):
        nonlocal p
        assert b[p : p + len(values)] == bytes(values), (index, hex(p), values)
        p += len(values)

    forced = {}
    if index in (481, 482, 483, 485, 486, 487):
        expect(0x79, 0, 2, 4, 0x79, 1, 1, 0x80, 0, 1, 0x80, 1, 32, 0x82, 3)
        forced[1] = b[p]
        p += 1
        expect(0x80, 255, 0x79, 1, 2, 0x82, 3)
        forced[2] = b[p]
        p += 1
        expect(0x79, 2)
        assert forced == {1: 20, 2: 2}
    expect(0x83, 0, 4)
    rows = []
    for band in range(1, 6):
        expect(0x83, band, 0x80, 0)
        n = b[p]
        p += 1
        row = []
        for k in range(1, n + 1):
            expect(0x80, k)
            w = b[p]
            p += 1
            expect(0x82, 3)
            i = b[p]
            p += 1
            assert 0 < w <= 32 and 0 < i < 26
            row.append([i, w])
        assert sum(w for i, w in row) == 32
        rows.append(row)
        expect(0x80, 255)
    expect(0x83, 255)
    if index == 481:
        expect(0x83, 255)
    if forced:
        expect(0x79, 3)
    expect(255, 1)
    return dict(offset=hex(start), size=p - start, query4=forced, bands=rows)


def flash(code):
    assert code[:8] == bytes.fromhex("39007d00017d0110") and code[113:] == bytes.fromhex("7d033902")

    def parse(p, count):
        assert code[p : p + 3] == bytes([128, 0, count])
        p += 3
        rows = []
        for k in range(1, count + 1):
            assert code[p : p + 2] == bytes([128, k])
            weight = code[p + 2]
            p += 3
            gated = count == 6 and k == 6
            if gated:
                assert code[p : p + 10] == bytes.fromhex("79000102790101847902")
                p += 10
            assert code[p] == 5 and code[p + 3] == 0
            rows.append([code[p + 1], code[p + 2], weight])
            p += 4
            if gated:
                assert code[p : p + 2] == bytes([121, 3])
                p += 2
        assert sum(w for g, i, w in rows) == 32 and code[p : p + 4] == bytes([128, 255, 255, 0])
        return rows

    return [parse(71, 5), parse(8, 6)]


def generate(out, verified, folder, dat):
    sd = verified(folder / "mhfo.dll", SD)
    hd = verified(folder / "mhfo-hd.dll", HD)
    b = verified(dat / "mhfemd.bin", EMD)
    for pos in (0x8356FC, 0xDEF934):
        assert word(sd, pos + 2) == 176 and word(sd, pos + 9) == 0xFF53
        assert sd[pos : pos + 15] in hd
    assert sd[0x84B7DC:0x84B7E0] == bytes.fromhex("66 83 e2 1f")
    assert sd[0x84E853:0x84E85A] == bytes.fromhex("66 ff 86 48 04 00 00")
    s, h = client(sd, False), client(hd, True)
    assert s[3] == h[3], "SD/HD dispatch mismatch"
    data = s[3]
    root = data.pop("root")
    assert (
        sha256(root[14:52]).hexdigest()
        == "2648f5a7918ea61ea83bc3c93f473be2b9455e0cceb1cdf53b59866db5ba208f"
    )
    special = flash(data.pop("special"))
    macros = [decode_macro(i, c) for i, c in enumerate(data.pop("scripts"))]
    slots, chains, cuts = clips(sd, hd, s, h)
    directory = word(b, 0x24)
    assert directory == 0x268C0 and unpack_from("<H", b, word(b, 0) + 16)[0] == 505
    tables = {i: script(b, word(b, directory + i * 4), i) for pair in data["pairs"] for i in pair}
    assert len(tables) == 14 and tables[147]["bands"][0] == [[4, 10], [9, 4], [10, 7], [14, 7], [16, 4]]
    ray = word(b, word(b, 12) + 140 * 192 + 176) + (200 + 168) * 40 + 20
    trace = unpack_from("<f", b, ray)[0] + 1000
    assert trace == 4000

    def expand(row):
        return [i for i, w in row for _ in range(w)]

    choices = [[[expand(row) for row in tables[i]["bands"]] for i in pair] for pair in data["pairs"]]
    assert all(len(row) == 32 for pair in choices for table in pair for row in table)
    blind = [[c for g, i, w in row for c in [slots[i][0] if g == 3 else 11] * w] for row in special]
    assert special[1][-1][:2] == [3, 17] and blind[1][-1] == 151
    compiled = []
    for m in macros:
        compiled.append(
            [
                slots[m["positive"]][0],
                slots[m["negative"]][0],
                m["turn"],
                m["min_angle"],
                int(m["skip_query2"]),
                int(m["backstep_query3"]),
            ]
            if "positive" in m
            else [0] * 6
        )

    def values(a):
        return json.dumps(a).replace("[", "{").replace("]", "}")

    # No GU rank is inferred from star count: bind the two existing quests explicitly.
    profiles = [0, 6]
    hp = [row + [0] * (4 - len(row)) for row in data["hp"]]
    header = "".join(
        "static const unsigned char " + name + "=" + values(val) + ";\n"
        for name, val in [
            ("profiles[2]", profiles),
            ("choices[7][2][5][32]", choices),
            ("hp_steps[7][4]", hp),
            ("blind[2][32]", blind),
        ]
    )
    header += "static const unsigned short table_ids[7][2]=" + values(data["pairs"]) + ";\n"
    header += f"static const float trace_length={trace};\n"
    header += (
        "static const float limits[4]="
        + values(data["limits"])
        + ";\nstatic const Macro macros[26]="
        + values(compiled)
        + ";\n"
    )
    (out / "ai.h").write_text(header, encoding="ascii")
    data.update(
        sources={"mhfo.dll": SD, "mhfo-hd.dll": HD, "mhfemd.bin": EMD},
        quests={11914001 + i: data["pairs"][profile] for i, profile in enumerate(profiles)},
        tables=tables,
        macros=macros,
        slots=slots,
        chain=chains,
        cut=cuts,
        blind=special,
        trace=trace,
    )
    (out / "ai.json").write_text(json.dumps(data, indent=2) + "\n", encoding="ascii")
    return data
