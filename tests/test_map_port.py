"""No game assets required. Exercise the same converter used with a local GU copy."""
from pathlib import Path
import json
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import map_port as mp
from arc_tool import read_entries, unpack_one
from pub_quests import LEGACY, SPINOFF, pub_menu, read_routes, stock_quest


QID = 12000257
HUNT = dict(quest_id=QID, required_species=257, category='hub', star=3)
ENCOUNTER = bytes((42,100,56,0,100,0,12,4))


def make_quest(number, stage, flag, species, area, *, encounter=None):
    point = f'b_m{stage%100:02d}em{species & 255:03d}_{species >> 8:02d}'
    ext, qdl = bytearray(369), bytearray(308)
    ext[:8] = qdl[:8] = struct.pack('<fI', 203., 1)
    struct.pack_into('<I', ext, 12, number)
    ext[20:22] = bytes((stage, flag))
    if encounter is not None:
        ext[105:113] = encounter
    for pos in (32, 100):
        struct.pack_into('<H', ext, pos, species)
    for i in range(5):
        name = point if i == 0 else 'b_m00em000_00'
        struct.pack_into('<I16s', qdl, 8+i*20, mp.BOSS, name.encode())
    for i in range(3):
        struct.pack_into('<16s', qdl, 112+i*20, b'z_m00d_000')
    return {
        (mp.BOSS_DIR + point, mp.BOSS): struct.pack('<fIII4f', 1., 1, 0, area, 15., 1., 2., 3.),
        (f'loc\\quest\\questData\\questData_{number:07d}', mp.EXT): bytes(ext),
        (f'loc\\quest\\questLink\\questLink_{number:07d}', mp.QDL): bytes(qdl),
    }


class Maps(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.table = self.root/'hunts.tsv'
        self.source = self.root/'example'
        self.rom = self.source/'romfs/nativeNX'
        self.path = Path('loc/arc/quest')/f'q{QID}.arc'
        (self.rom/self.path).parent.mkdir(parents=True)
        (self.source/'mod.ini').write_text('[mod]\nid=example\ngame=1.4.0\n')
        (self.source/'content.json').write_text(json.dumps(dict(quests=[HUNT], monsters=[dict(id=257)])))
        rows = make_quest(QID, 17, 0, 257, 1, encounter=ENCOUNTER)
        label = f'questData_{QID}'.encode()
        strings = b'Title\0Old\0Tower\0\0Goal\0Fail\0\0'
        block = b'GMD\0' + bytes(20) + struct.pack('<4I', 7, 0, len(strings), len(label))
        for lang in mp.LANGS:
            rows[f'{lang}\\quest\\questData\\questData_{QID}_{lang}', mp.GMD] = block + label + b'\0' + strings
        for (name, kind), raw in rows.items():
            if kind != mp.BOSS:
                p = self.rom / (name.replace('\\', '/') + {mp.EXT:'.ext', mp.QDL:'.qdl', mp.GMD:'.gmd'}[kind])
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(raw)
        self.original = mp.encode_arc(rows)
        (self.rom/self.path).write_bytes(self.original)
        self.donor = self.root/'q0011111.arc'
        self.donor.write_bytes(mp.encode_arc(make_quest(11111, 103, 1, 1, 8)))

    def test_night_and_no_overwrite(self):
        args = self.source, self.donor, QID, 257, 103, self.root/'output'
        result = mp.build(*args)
        self.assertEqual((self.rom/self.path).read_bytes(), self.original)
        new = mp.read_arc(result/'romfs/nativeNX'/self.path)
        ext, links, name, _, area = mp.quest_data(new, QID)
        self.assertEqual((ext[20:22], name, area), (bytes([103,1]), 'b_m03em001_01', 8))
        # The donor supplies the map and spawn, never an HP, size or stamina roll.
        self.assertEqual(ext[105:113], ENCOUNTER)
        loose = result/f'romfs/nativeNX/loc/quest/questData/questData_{QID}.ext'
        self.assertEqual(loose.read_bytes(),ext)
        self.assertEqual(links[12:28].rstrip(b'\0'), name.encode())
        for (n, kind), raw in new.items():
            if kind == mp.GMD:
                self.assertIn(b'Title\0Relink\0Goal\0', raw)
                self.assertNotIn(b'Tower', raw)
        with self.assertRaises(FileExistsError):
            mp.build(*args)

    def test_invalid_template_and_source(self):
        for q, s, m in ((QID,257,23),(QID,257,28),(QID,1,103),(QID+1,257,103)):
            with self.assertRaises(ValueError):
                mp.build(self.source,self.donor,q,s,m,self.root/'unused')
        (self.rom/f'loc/quest/questData/questData_{QID}.ext').write_bytes(b'mismatch')
        with self.assertRaises(ValueError):
            mp.build(self.source,self.donor,QID,257,103,self.root/'unused')
        self.assertFalse((self.root/'unused').exists())

    def test_build_reader_on_synthetic_archive(self):
        data, version, rows = read_entries(self.donor)
        self.assertEqual(version, 17)
        self.assertEqual({(r['name'], r['hash']): unpack_one(data, r)[0] for r in rows},
                         make_quest(11111, 103, 1, 1, 8))
        invalid = self.root / 'invalid.arc'
        invalid.write_bytes(mp.encode_arc({('../outside', mp.GMD): b'example'}))
        with self.assertRaises(ValueError):
            read_entries(invalid)

    def test_old_and_new_maps(self):
        prefix = f'example {QID} 257 mh.spinoff 3'
        self.table.write_text(prefix)
        self.assertEqual(pub_menu(SPINOFF,3)['collection'], LEGACY)
        self.assertEqual(stock_quest(HUNT,'example',LEGACY,3,self.table), HUNT)
        for n in (1, 27, 28, 99, 101, 127, 128, 199):
            self.table.write_text(prefix + f' {n}')
            q = dict(HUNT)
            if n % 100 >= 28:
                q['required_map'] = n % 100
            self.assertEqual(stock_quest(q,'example',LEGACY,3,self.table,map_id=n), q)
            for bad in (dict(HUNT,required_map=n+1),dict(q,required_species=258)):
                with self.assertRaises(ValueError):
                    stock_quest(bad,'example',LEGACY,3,self.table,map_id=n)
        for suffix in (' 0',' 100',' 025',' 200',' 255',' 17 1','\n' + prefix):
            self.table.write_text(prefix + suffix)
            with self.assertRaises(ValueError):
                read_routes(self.table)


if __name__ == '__main__':
    unittest.main()
