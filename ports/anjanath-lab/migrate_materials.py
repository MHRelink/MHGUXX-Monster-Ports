"""Read only the matching v1.1 controller inputs; generate v1.2 loot from source."""
import struct
import zlib

from arc_tool import HEADER, RECORD, read_entries, unpack_one
import materials as m


def legacy(item):
    if item == m.TEAR:
        return item
    if not m.BASE <= item < m.BASE + len(m.CATALOG):
        raise ValueError('Unknown Anjanath material')
    return m.LEGACY_BASE + item - m.BASE


def upgrade(batch):
    expected = m.items()
    for row in expected:
        row['id'] = row['sort_id'] = legacy(row['id'])
    rewards = m.bonuses()
    for group in rewards:
        for item in group['items']:
            item[2] = legacy(item[2])
    controller = batch['monsters'][0]['controller']
    if batch['items'] != expected or controller.get('rewards') != rewards:
        raise ValueError('Expected unmodified v1.1 Anjanath items and rewards')
    batch['items'] = m.items()
    controller['rewards'] = m.bonuses()


def rebuild_carves(src):
    data, _, rows = read_entries(src)
    names = {fr'enemy\hagi\hagi_s{i}_em180_00' for i in range(5)}
    current = m.carve()
    prior = bytearray(current)
    for pos in range(28, len(prior)-1, 4):
        ident, = struct.unpack_from('<H', prior, pos)
        if ident:
            struct.pack_into('<H', prior, pos, legacy(ident))
    end = HEADER.size + RECORD.size * len(rows)
    out = bytearray(data[:end])
    out.extend(bytes(-end % 32768))
    for i, record in enumerate(rows):
        start = record['offset']
        packed = data[start:start + record['csize']]
        if record['name'] in names:
            names.remove(record['name'])
            if record['hash'] != 0x33a84e14 or record['dsize'] != len(prior):
                raise ValueError('Invalid Anjanath carve record')
            decoded, mode = unpack_one(data, record)
            if decoded != prior or mode != 'zlib':
                raise ValueError('Expected original v1.1 Anjanath carve tables')
            packed = zlib.compress(current, 4)
        at = HEADER.size + RECORD.size * i
        struct.pack_into('<I', out, at + 68, len(packed))
        struct.pack_into('<I', out, at + 76, len(out))
        out.extend(packed)
    if names:
        raise ValueError('Incomplete Anjanath carve tables')
    return out
