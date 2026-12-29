"""Offline conversion of the main em080 dust and blast emitters."""
import struct

EFL, EAN, TEX = 0x6D5AE854, 0x4E397417, 0x241F5DEB
MOD, MRL = 0x58A15856, 0x2749C8A8
CLOUD = r'effect\base\em032_02_802'
STONE = r'effect\base\em032_02_803'
ATLAS = {
    'cm000': ('core_common.arc', r'effect\base\em032_02_800', '_GSM_HQ_NOMIP'),
    'qe001': ('core_quest.arc', r'effect\base\em032_02_801', '_BM_NOMIP'),
}


def path(fx):
    return r'effect\em\em032\em032_02_%03d' % (800+fx)


def u(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def la8(tex):
    import numpy as np
    from PIL import Image
    # CTR LA8, Morton order inside 8x8 tiles. The byte order is alpha/luma.
    w, h = (u(tex, 8) >> 6) & 8191, u(tex, 8) >> 19
    assert (w, h, tex[13], u(tex, 8) & 63) == (512, 256, 7, 1)
    pixels = np.frombuffer(tex, dtype=np.uint8, offset=20)
    tiles = pixels.reshape(h//8, w//8, 2, 2, 2, 2, 2, 2, 2)
    a, l = tiles.transpose(0, 2, 4, 6, 1, 3, 5, 7, 8).reshape(h, w, 2).transpose(2, 0, 1)
    return Image.fromarray(np.stack((l, l, l, a), axis=2))


def atlas(base, rows, read, key, gu_header):
    import texwrite
    from skin import decode
    archive, name, suffix = ATLAS[key]
    src = base/archive
    records = {(r[0].split('\\')[-1], r[1]): r for r in rows(src)}
    data = bytearray(read(src, records[key, EAN]))
    tex = read(src, records[key+suffix, TEX])
    assert data[:8] == b'EAN\0\x24\x09\x10\x20' and u(data, 8)+16 == len(data)
    assert gu_header[:8] == b'EAN\0\x24\x02\x12\x20' and gu_header[15] == 1
    data[:8] = gu_header[:8]
    data[15] = gu_header[15]
    for offset in range(16, 16+data[12]*32, 32):
        pos, count = struct.unpack_from('<IH', data, offset)
        assert pos >= data[12]*32 and pos+count*24 <= u(data, 8)
    image = la8(tex) if key == 'cm000' else decode(tex)
    yield name, EAN, bytes(data)
    yield name+suffix, TEX, texwrite.encode_tex(image, fmt=7, mip_count=1)


def one_group(src, stock, group, mat_index, fmt_name, geom):
    """Use a one-group GU header and only the referenced CTR geometry."""
    gu = next(v for n, k, v in stock if k == MOD and n.endswith('cm200_212'))
    donor = next(v for n, k, v in stock if k == MOD and n.endswith(fmt_name))
    assert src.startswith(b'MOD\0\xe6') and gu.startswith(b'MOD\0\xd4')
    material = src[u(src,48)+128*mat_index:u(src,48)+128*(mat_index+1)]
    assert donor[u(donor,44):u(donor,44)+128] == material
    assert gu[8:12] == b'\x01\0\x01\0' and u(gu, 128) == 1
    table = u(src, 52)
    mesh, = [i for i in range(src[8]) if src[table+48*i+4] == group]
    desc = table+mesh*48
    stride = src[desc+10]
    num = struct.unpack_from('<H', src, desc+2)[0]
    first, offset, fmt, ib, count = struct.unpack_from('<5I', src, desc+12)
    assert (num, count) == geom
    assert (stride, fmt, src[desc+5] >> 4) == (24, 0x82917009, mat_index)
    fmt_at = u(donor,48)
    packed_fmt = u(donor,fmt_at+20)
    assert packed_fmt in (0x207d603b,0xa7d7d03a)
    start = u(src, 56)+offset+first*stride
    vb = bytearray()
    for j in range(num):
        at = start+j*stride
        xyz = src[at:at+12]
        nx, ny, nz, _ = struct.unpack_from('<4b', src, at+12)
        packed = 3 << 30
        for shift, v in enumerate((nx, ny, nz)):
            packed |= ((127+v)*1023//254) << (10*shift)
        uv = struct.unpack_from('<2f', src, at+16)
        vb.extend(xyz+struct.pack('<I2e', packed, *uv))
        if packed_fmt == 0x207d603b:
            vb.extend(bytes((0,0,0,255)))
    assert len(vb)==num*donor[fmt_at+10]
    indices = [i-first for i in struct.unpack_from('<%dH' % count, src, u(src, 60)+2*ib)]
    assert min(indices) == 0 and max(indices) == num-1
    faces = sum(len({a, b, c}) == 3 for a, b, c in zip(indices, indices[1:], indices[2:]))
    index_data = struct.pack('<%dH' % count, *indices)
    # CTR stores bounds by descriptor order, not the source group value.
    at = table+48*src[8]+4+mesh*144
    bounds = b'\xff'+bytes(15)+src[at+16:at+144]
    center = u(src, 44)+32*group+16
    assert bounds[16:28] == src[center:center+12]
    assert u(gu, 52) == u(gu, 48)+48+144
    out = bytearray(gu[:u(gu, 52)])
    out[64:112] = bounds[16:64]
    out[148:164] = src[center:center+16]
    off = u(gu, 48)
    out[u(gu,44):off] = material
    out[off:off+48] = donor[fmt_at:fmt_at+48]
    struct.pack_into('<H', out, off+2, num)
    struct.pack_into('<I', out, off+28, count)
    struct.pack_into('<H', out, off+42, num-1)
    out[off+48:off+48+144] = bounds
    struct.pack_into('<4I', out, 12, num, count, faces, len(vb))
    struct.pack_into('<II', out, 56, len(out)+len(vb), len(out)+len(vb)+len(index_data))
    out += vb+index_data+bytes(4)
    return bytes(out)


def cloud(base, rows, read, stock):
    f = base/'core_quest.arc'
    src = read(f, next(r for r in rows(f) if r[1] == MOD and r[0].endswith('qe001_000')))
    out = one_group(src,stock,38,0,'cm200_212',(430,838))
    def donor(kind):
        return next(v for n, k, v in stock if k == kind and n.endswith('cm200_212'))
    material = bytearray(donor(MRL))
    assert material.startswith(b'MRL\0') and u(material, 8) == u(material, 12) == 1
    assert material[40:104].startswith(rb'effect\base\cm200_212_HQ_NOMIP')
    _, name, suffix = ATLAS['qe001']
    material[40:104] = (name+suffix).encode().ljust(64, b'\0')
    yield CLOUD, MRL, bytes(material)
    yield CLOUD, MOD, bytes(out)


def stone(assets,stock):
    """em080_002 selects group 3, material 1 and its first CTR texture."""
    import texwrite
    from skin import decode
    src, = (v for n,k,v in assets if k==MOD and n.endswith('ef_em080'))
    mrl, = (v for n,k,v in assets if k==MRL and n.endswith('ef_em080'))
    assert u(mrl,8)==3 and u(mrl,u(mrl,24)+60+52)==928
    assert u(mrl,928+28)==1
    src_tex=mrl[40:104].rstrip(b'\0').decode()
    assert src_tex.endswith('em080_000_BM_NOMIP')
    tex, = (v for n,k,v in assets if k==TEX and n==src_tex)
    material = bytearray(next(v for n,k,v in stock if k==MRL and n.endswith('cm200_106')))
    assert u(material,8)==u(material,12)==1
    assert material[40:104].startswith(rb'effect\base\cm200_106_HQ_NOMIP')
    name=STONE+'_BM_NOMIP'
    material[40:104]=name.encode().ljust(64,b'\0')
    yield name,TEX,texwrite.encode_tex(decode(tex),fmt=7,mip_count=1)
    yield STONE,MRL,bytes(material)
    yield STONE,MOD,one_group(src,stock,3,1,'cm200_106',(71,123))


def convert(src, mask, template):
    assert src[:8] == b'EFL\0\x04\x11\x11\x30' and len(src) == 48+u(src, 8)
    assert template[:8] == b'EFL\0\x06\x03\x12\x20'
    # The two moving effects 002 and 020 have no timed end record.
    end = u(src, 44)
    assert len(src) == 64+end if end else (len(src),mask) in ((1856,0xffffffff),(2240,1))
    count, joints = struct.unpack_from('<HH', src, 16)
    joint_at = [48+u(src, 48+16*count+4*i) for i in range(joints)]
    refs = []
    addresses = set(joint_at+[48+end if end else len(src)])
    for index in range(count):
        words = struct.unpack_from('<4I', src, 48+16*index)
        tags = tuple(x & 255 for x in words)
        offsets = tuple(48+(x >> 8) for x in words)
        addresses.update(offsets)
        # Keep the cloud and the main projectile. Skip unrelated debris.
        cloud_layer = tags[1] == 5 and src[offsets[1]+80:offsets[1]+144].rstrip(b'\0').endswith(b'qe001_000')
        stone_layer = tags[1] == 5 and not end and src[offsets[1]+80:offsets[1]+144].rstrip(b'\0').endswith(b'ef_em080')
        if (tags[1] in (0, 1) or cloud_layer or stone_layer) and u(src, offsets[0]) & mask:
            refs.append((tags, offsets))
    addresses = sorted(addresses)

    def record(start, sizes):
        end = addresses[addresses.index(start)+1]
        assert end-start in sizes
        return bytearray(src[start:end])

    used = sorted(set(tags[0] for tags, _ in refs))
    out = bytearray(src[:48])
    out[:8] = template[:8]
    struct.pack_into('<HH', out, 16, len(refs), len(used))
    out += bytes(16*len(refs)+4*len(used))
    out += bytes(-len(out) % 16)
    moved = {}
    for col, sizes in enumerate(((192,), (320, 352, 384, 416, 448, 544), (16,), (16, 80))):
        for i, (tags, offsets) in enumerate(refs):
            old = offsets[col]
            if old not in moved:
                block = record(old, sizes)
                if col == 0:
                    assert u(block, 4) in (0x22, 0xffffffff)
                    struct.pack_into('<I', block, 0, u(block, 0) & mask)
                    struct.pack_into('<I', block, 4, 0xffffffff)
                if col == 1 and tags[1] == 5:
                    # cParticleGeneratorModel, GU 0xc99d20/0xc99de0.
                    # Bits 12..21 select the source group. Group 0 in GU.
                    rock=block[80:144].rstrip(b'\0').endswith(b'ef_em080')
                    assert u(block,256)==(0x3064 if rock else 0x26164) and not u(block,264)
                    assert struct.unpack_from('<f',block,260)[0]==(7 if rock else 47)
                    if len(block)==352:
                        assert struct.unpack_from('<3H',block,66)==(320,0,0)
                    struct.pack_into('<If',block,256,u(block,256)&4095,0)
                    block[80:144]=(STONE if rock else CLOUD).encode().ljust(64,b'\0')
                elif col == 1:
                    assert (tags[1], len(block)) in ((0, 416), (0, 448), (1, 544))
                    assert all(x == 0 or x in (416, 512) and x+32 <= len(block)
                               for x in struct.unpack_from('<3H', block, 66))
                    key = block[304:368].rstrip(b'\0').decode().split('\\')[-1]
                    _, atlas_name, suffix = ATLAS[key]
                    assert block[112:176].rstrip(b'\0').endswith((key+suffix).encode())
                    assert not any(block[176:304])
                    block[112:176] = (atlas_name+suffix).encode().ljust(64, b'\0')
                    block[304:368] = atlas_name.encode().ljust(64, b'\0')
                moved[old] = len(out)-48
                out.extend(block)
            tag = tags[col] if col else used.index(tags[0])
            struct.pack_into('<I', out, 48+16*i+4*col, (moved[old] << 8) | tag)
    for i, joint in enumerate(used):
        block = record(joint_at[joint], (112,))
        assert block[0] == joint and all(u(block, o) == 0xffffffff for o in (44, 76, 96))
        block[0] = i
        struct.pack_into('<I', out, 48+16*len(refs)+4*i, len(out)-48)
        out.extend(block)
    if end:
        struct.pack_into('<I', out, 44, len(out)-48)
        out += src[-16:]
    struct.pack_into('<I', out, 8, len(out)-48)
    return bytes(out)


def effects(assets, stock, bindings, base, rows, read):
    gu_ean = next(v for n, k, v in stock if k == EAN and n.endswith('cm090_010'))
    gu_efl = next(v for n, k, v in stock if k == EFL and n.endswith('cm104_000'))
    for key in ATLAS:
        yield from atlas(base, rows, read, key, gu_ean)
    yield from cloud(base, rows, read, stock)
    yield from stone(assets,stock)
    masks = {}
    for fx, _, bit, *_ in bindings.values():
        masks[fx] = masks.get(fx, 0) | bit
    assert masks == {5: 48, 6: 6, 8: 2, 9: 2, 14: 2}
    for fx, mask in sorted(masks.items()):
        src = next(v for n, k, v in assets if k == EFL and n.endswith('em080_%03d' % fx))
        converted = convert(src, mask, gu_efl)
        print('4G EFL', fx, 'mask', mask, 'layers', converted[16])
        yield path(fx), EFL, converted
