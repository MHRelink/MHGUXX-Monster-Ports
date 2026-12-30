"""Convert the original 4G monster menu cells into individual GU quest textures."""
from functools import lru_cache
import struct
import zlib

from quest import ROOT, write
from hunt_data import CELLS

ATLAS = ROOT / '04_assets/MH4G romfs/000400000011D700/data/core_common.arc'
MEMBER = rb'lyt\common\texture\cmn_micon_BM_MQ_NOMIP'
SIZE = 36

HEADER = struct.pack('<4s5I', b'TEX\0', 0x200080a0, (SIZE << 19) | (SIZE << 6) | 1,
                     0x00010701, 3 * 8 * 512, 0)


@lru_cache(maxsize=1)
def sheet():
    with ATLAS.open('rb') as fp:
        magic, ver, count, _ = struct.unpack('<4sHHI', fp.read(12))
        if (magic, ver) != (b'ARC\0', 19):
            raise ValueError('Expected the MH4G JP common asset file')
        rows = struct.iter_unpack('<64s4I', fp.read(count * 80))
        _, kind, length, size, offset = next(row for row in rows if row[0].rstrip(b'\0') == MEMBER)
        if kind != 0x241f5deb or size & 0x1fffffff != 20 + 512 * 512 * 2:
            raise ValueError('Unexpected MH4G menu atlas size or type')
        fp.seek(offset)
        data = fp.read(length)
        if length != size & 0x1fffffff:
            data = zlib.decompress(data)
    if (len(data) != size & 0x1fffffff or
            struct.unpack_from('<4s4I', data) != (b'TEX\0', 0x200000a5, 0x10008001, 0x00010101, 0)):
        raise ValueError('Expected the 512x512 RGBA4444 atlas with one mip')
    return data[20:]


def texture(species):
    _, col, row, _ = CELLS[species]
    data = sheet()
    surface = bytearray(3 * 8 * 512)
    coverage = 0
    for j in range(SIZE):
        for i in range(SIZE):
            # 3DS packs each 8x8 tile in Morton order.
            x, y = col * SIZE + i, row * SIZE + j
            pixel = ((y // 8) * 64 + x // 8) * 64 + (x & 1) + ((y & 1) << 1)
            pixel += ((x & 2) << 1) + ((y & 2) << 2) + ((x & 4) << 2) + ((y & 4) << 3)
            value, = struct.unpack_from('<H', data, pixel * 2)
            rgba = bytes(((value >> shift) & 15) * 17 for shift in (12, 8, 4, 0))
            if rgba[3]:
                coverage += 1
            # GU reads the whole 36x36 in Tegra block-linear RGBA8 order.
            b = i * 4
            off = ((b // 64) * 8 + j // 8) * 512 + (b % 64 // 32) * 256
            off += (j % 8 // 2) * 64 + (b % 32 // 16) * 32 + (j % 2) * 16 + b % 16
            surface[off:off + 4] = rgba
    if not 0 < coverage < SIZE * SIZE:
        raise ValueError('Expected a nonempty transparent icon')
    return HEADER + surface


def portrait(species):
    code, _, _, name = CELLS[species]
    return dict(code=code, path='GUI\\icon\\' + name)


def resource(species):
    return portrait(species)['path'].replace('\\', '/') + '.tex'


def attach(rom, monster, quest):
    species = monster['id']
    icon = portrait(species)
    if quest['required_species'] != species or quest['quest_id'] != icon['code']:
        raise ValueError('Wrong quest for the requested 4G icon')
    if (any(k in monster for k in ('texture', 'atlas', 'icon_tile')) or
            monster.get('icon_texture', icon) != icon or quest.get('icons', [icon['code']]) != [icon['code']]):
        raise ValueError('Existing portrait is owned by a different resource')
    write(rom / resource(species), texture(species))
    monster['icon_texture'] = icon
    quest['icons'] = [icon['code']]


def check(rom, monster, quest):
    species = monster['id']
    icon = portrait(species)
    path = rom / resource(species)
    if (quest['required_species'] != species or quest['quest_id'] != icon['code'] or
            monster.get('icon_texture') != icon or quest.get('icons') != [icon['code']] or
            path.resolve() != path or path.stat().st_size != len(HEADER) + 3 * 8 * 512):
        raise ValueError(f'Wrong monster or quest portrait: {species}')
    with path.open('rb') as fp:
        if fp.read(len(HEADER)) != HEADER:
            raise ValueError(f'Unexpected icon format: {path}')
    return path
