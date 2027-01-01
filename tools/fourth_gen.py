"""Complete single-area 4G hunts on the standard GU template. No global resource edits."""
from functools import lru_cache
import struct
import zlib

from quest import EXT, GMD, GU, ROOT, arc, member_list, read_entries, unpack_one, write
import tower_icons
from hunt_data import HUNTS, DROPS, NOTES, TEXT, CONDITIONS

G_RANK = bytes((4, 9, 4))  # EXT[46:49], as in GU 11210 / 11306 / 11405


@lru_cache(maxsize=1)
def baseline():
    """Read template defaults from the same local quest used by emit_quest()."""
    ext, = (body for _, kind, body in member_list(GU / 'loc/arc/quest/q0010334.arc') if kind == EXT)
    if len(ext) != 369 or struct.unpack_from('<I', ext, 12)[0] != 10334:
        raise ValueError('Expected GU 1.4.0 hunt template')
    return struct.unpack_from('<9I', ext, 49), ext[105:109]


@lru_cache(maxsize=1)
def scales():
    """Read the two games' own difficulty tables instead of assuming row equivalence."""
    data, version, rows = read_entries(GU / 'loc/arc/resident.arc')
    entry, = (e for e in rows if e['name'] == r'enemy\resident\em_nando_tbl')
    gu = unpack_one(data, entry)[0]
    if version != 17 or gu[:4] != b'NAN\0' or len(gu) != 16 + 141 * 32:
        raise ValueError('Expected the GU 1.4.0 difficulty table')
    with (ROOT / '04_assets/MH4G exefs/exefs_up/code.bin').open('rb') as fp:
        fp.seek(0xe1a540)
        ctr = fp.read(110 * 32)
    if ctr[:32] != struct.pack('<8f', .1, .5, 1, 1, 1, 1, 1, 1):
        raise ValueError('Expected the MH4G JP 1.2 difficulty table')
    return ctr, gu[16:]


@lru_cache(maxsize=3)
def parameters(species):
    number, target, count = HUNTS[species]
    with tower_icons.ATLAS.with_name('quest01.arc').open('rb') as fp:
        magic, version, n, _ = struct.unpack('<4sHHI', fp.read(12))
        key = f'quest\\m{number}'.encode()
        row, = (r for r in struct.iter_unpack('<64s4I', fp.read(n * 80)) if r[0].rstrip(b'\0') == key)
        _, kind, length, size, offset = row
        fp.seek(offset)
        data = fp.read(length)
        if length != size & 0x1fffffff:
            data = zlib.decompress(data)
    if ((magic, version, kind) != (b'ARC\0', 19, EXT) or data[4:8] != b'v005'
            or len(data) != size & 0x1fffffff or struct.unpack_from('<H', data, 192)[0] != number
            or struct.unpack_from('<IHHI', data, 204) != (1, target, count, 0)
            or data[139] != 5 or data[60:68] != (data[52:60] if count == 2 else bytes(8))):
        raise ValueError(f'Expected G-rank MH4G assignment {number}')
    fee, payout, _, _, minutes = struct.unpack_from('<5I', data, 164)
    rank = tuple(data[55:58]) + (data[59],)
    if max(rank[:3]) >= 110 or minutes != 50 or fee % count or payout % count:
        raise ValueError(f'Unexpected primary monster or payment in {number}')
    # Different columns can use different rows. Only compare the HP, attack
    # and defense/part/status values actually consumed by this assignment.
    ctr, gu = scales()
    hp, atk, resist, spread = rank
    for idx, columns in [(hp, [0]), (atk, [1]), (resist, range(2, 8))]:
        for col in columns:
            at = 32 * idx + col * 4
            if struct.unpack_from('<f', ctr, at) != struct.unpack_from('<f', gu, at):
                raise ValueError(f'Incompatible GU difficulty value in {number}: {idx}/{col}')
    # Retain GU's own stamina/size settings and HR points. Divide the two-
    # target contract's fee and reward evenly for a single Pink Rathian.
    fee, payout = fee // count, payout // count
    return bytes(rank), (fee, 0, payout, 0, payout // 10, 0, 0, baseline()[0][7], 0)


# Each native GMD has seven text fields. Keep the retail failure and "none"
# strings in their respective locale. The notes describe behaviours present
# on these actors. No placeholder objective is used as a quest description.
CLIENT = {'chS': '古塔调查员', 'chT': '古塔調查員', 'eng': 'Tower Surveyor',
          'fre': 'Guetteur de la tour', 'ger': 'Turmspäher',
          'ita': 'Vedetta della torre', 'spa': 'Vigía de la torre'}


def main_reward(species):
    qid, name = DROPS[species]
    table, = (data for n, _, data in member_list(GU / f'loc/arc/quest/q{qid}.arc')
              if n == 'quest\\rem\\' + name)
    if (len(table) != 184 or table[:9] != struct.pack('<fIB', 1.0, 1, 1) or not 1 <= table[9] <= 40
            or sum(table[27:24 + 4 * table[9]:4]) != 100):
        raise ValueError(f'Unexpected main quest reward table for {name}')
    return table


@lru_cache(maxsize=1)
def reward_tables():
    data, version, rows = read_entries(GU / 'loc/arc/result.arc')
    if version != 17:
        raise ValueError('Expected GU 1.4 result tables')
    result = {}
    for rank in (1, 2, 4):
        entry, = (e for e in rows if e['name'] == f'quest\\bui\\bui_s{rank}')
        table = unpack_one(data, entry)[0]
        if struct.unpack_from('<fI', table) != (2., 94) or len(table) != 8 + 94 * 462:
            raise ValueError('Unexpected retail rBui table')
        result[rank] = table
    return result


def bonuses(species):
    """Copy the GU family's capture and break pools under the exact variant ID.

    The on-disk 462-byte record uses interleaved code/count pairs. Relink
    compiles the declared groups to its own 468-byte runtime layout.
    """
    if species not in HUNTS:
        raise ValueError(species)
    result = []
    for rank, table in reward_tables().items():
        start, = (i for i in range(8, len(table), 462)
                  if struct.unpack_from('<H', table, i)[0] == species & 255)
        expected = CONDITIONS.get(rank, []) if isinstance(CONDITIONS, dict) else CONDITIONS
        groups = []
        pos = start + 38
        for i in range(start + 2, start + 38, 2):
            condition, count = table[i:i+2]
            if not count and not condition:
                continue
            if condition not in (10, 20, 30, 40, 50) or count == 0 or pos + (count+1)*4 > start+462:
                raise ValueError('Unexpected retail capture or part-break group')
            entries = []
            for j in range(count):
                weight, quantity, item = struct.unpack_from('<BBH', table, pos + j*4)
                if not 0 < item <= 2990 or not 0 < quantity <= 99 or not 0 < weight <= 100:
                    raise ValueError('Invalid retail reward')
                entries.append(dict(item=item, quantity=quantity, weight=weight))
            pos += count * 4
            if table[pos] != 255 or sum(e['weight'] for e in entries) != 100:
                raise ValueError('Invalid retail bonus weights')
            pos += 4
            groups.append(dict(condition=condition, entries=entries))
        if [g['condition'] for g in groups] != expected:
            raise ValueError('Missing capture or part-break group')
        if groups:
            result.append(dict(species=species, rank=rank, groups=groups))
    return result


# GU 1.4.0's notes rows for Rathian, Rathalos and Tigrex all identify
# family 11. Danger stars are local ratings for these three Tower hunts.


def note(species):
    def slots(lines):
        eng, traditional, simplified = (s.replace('\n', '\r\n') for s in lines)
        return [None, eng, None, None, None, None, None, traditional, simplified]
    danger, description, tips = NOTES[species]
    return dict(family=11, danger=danger, capturable=True, after_hunt=False,
                description=slots(description), tips=slots(tips))


def quest_title(species, lang):
    """Label these G-rank hunts in the optional menu and in the stock LR list."""
    title = TEXT[species][lang][0]
    suffix = {'chS': '（G级）', 'chT': '（G級）'}.get(lang, ' (G)')
    return title + suffix


def localized(species):
    result = {}
    for name, kind, buf in member_list(GU / 'loc/arc/quest/q0010717.arc'):
        lang = name.split('\\')[0]
        if kind != GMD or lang not in CLIENT:
            continue
        label, _, _, _, other, _, fail, sub, end = buf[40:].decode('utf8').split('\0')
        if label != 'questData_0010717' or end or not fail or not sub or lang in result:
            raise ValueError('Unexpected GU failure conditions or locale')
        _, goal, brief = TEXT[species][lang]
        fields = [quest_title(species, lang), CLIENT[lang], brief.replace('\n', '\r\n'), other, goal, fail, sub]
        result[lang] = ('\0'.join(fields) + '\0').encode('utf8')
    if result.keys() != CLIENT.keys():
        raise ValueError('Missing GU locales')
    return result


def apply(rom, monster, quest):
    """Run after tower() and before writing content.json, only in a private build."""
    species = monster['id']
    qid = quest['quest_id']
    if (tower_icons.CELLS[species][0] != qid or species != quest['required_species']
            or quest['category'] != 'hub' or quest['star'] != 3 or 'pub_menu' in quest):
        raise ValueError('Expected a standard GU Tower hunt')
    path = rom / f'loc/arc/quest/q{qid}.arc'
    table = main_reward(species)
    rank, payment = parameters(species)
    texts = localized(species)
    records, loose = [], {}
    paid = awarded = False
    for name, kind, body in member_list(path):
        if kind == EXT:
            if (paid or len(body) != 369 or struct.unpack_from('<I', body, 12)[0] != qid
                    or body[16:21] != bytes([0, 10, 3, 5, 17]) or body[40:46] != bytes(6)
                    or any(struct.unpack_from('<H', body, i)[0] != species for i in (32, 100))
                    or body[46:49] not in (bytes((1, 1, 1)), G_RANK)
                    or body[105:109] not in (baseline()[1], rank)
                    or struct.unpack_from('<9I', body, 49) not in (baseline()[0], payment)):
                raise ValueError('Unexpected quest, tier or existing subquest')
            body = body[:46] + G_RANK + struct.pack('<9I', *payment) + body[85:105] + rank + body[109:]
            loose[rom / (name.replace('\\', '/') + '.ext')] = body
            paid = True
        elif kind == GMD:
            lang = name.split('\\')[0]
            label = f'questData_{qid}'.encode('ascii')
            if struct.unpack_from('<I', body, 24)[0] != 7 or not body[40:].startswith(label + b'\0'):
                raise ValueError('Unexpected quest message table')
            strings = texts.pop(lang)
            body = body[:32] + struct.pack('<II', len(strings), len(label)) + label + b'\0' + strings
            loose[rom / (name.replace('\\', '/') + '.gmd')] = body
        elif name == 'quest\\rem\\rem_7' + str(91000 + species):
            if awarded or body not in (struct.pack('<fI', 1.0, 1) + bytes(176), table):
                raise ValueError('Unexpected prior main reward')
            awarded, body = True, table
        records.append((name, kind, body))
    if texts or not paid or not awarded or len(loose) != 8:
        raise ValueError('Incomplete GU Tower hunt')
    encoded = arc(records)
    tower_icons.attach(rom, monster, quest)
    monster['note'] = note(species)
    for target, data in loose.items():
        write(target, data)
    write(path, encoded)
    return dict(monsters=[monster], quests=[quest], rewards=bonuses(species))
