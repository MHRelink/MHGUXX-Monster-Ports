"""Verify the Hypnocatrice table and shared Pub routes without local assets."""
from pathlib import Path
from copy import deepcopy
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import registry
sys.path.insert(0, str(ROOT / 'ports' / 'hypnoc-forest'))
import pub

OWNER = 'hypnoc-forest'
FORMS = (
    (OWNER, '眠鸟 Hypnocatrice', 174, 11974001, 19774, 1),
    ('mhfz-em078', '苍眠鸟 Breeding Hypnocatrice', 430, 11974002, 19778, 2),
    ('mhfz-em082', '苍白眠鸟 Silver Hypnocatrice', 686, 11974003, 19782, 3),
)


class Hypnocatrice(unittest.TestCase):
    def setUp(self):
        self.data = registry.load()
        self.table, self.claims, _ = registry.validate(self.data)

    def test_pub_group_links(self):
        body = (ROOT / 'README.md').read_text(encoding='utf-8')
        group = body.split('## 柜台分组 / Pub groups', 1)[1].split('\n## ', 1)[0]
        rows = [[s.strip() for s in line.strip('|').split('|')]
                for line in group.splitlines() if line.startswith('|')]
        for module, label, species, quest, _, _ in FORMS:
            with self.subTest(module=module):
                link = f'[{label}](ports/{module})'
                matches = [row for row in rows if row[1] == link]
                self.assertEqual(len(matches), 1)
                row, = matches
                self.assertEqual(len(row), 5)
                self.assertEqual(row[:4], ['旧 / Old', link, str(species), str(quest)])
                self.assertIn('源码', row[4])
                self.assertTrue((ROOT / 'ports' / module / 'README.md').is_file())
                self.assertEqual(self.data[module]['name'].replace(' / ', ' '), label)

    def test_three_hunts_one_runtime(self):
        routes = self.table.splitlines()
        for module, _, species, quest, icon, stars in FORMS:
            with self.subTest(module=module):
                record = self.data[module]
                self.assertEqual(record['source'], 'MHF-Z')
                self.assertEqual(record['era'], 'spinoff')
                self.assertEqual(record['hooks'], [])
                self.assertEqual(record.get('runtime_module', module), OWNER)
                self.assertEqual(self.claims['species', species], module)
                self.assertEqual(self.claims['quest', quest], module)
                self.assertEqual(self.claims['icon', icon], module)
                expected = f'{OWNER}\t{quest}\t{species}\tmh.legacy\t{stars}\t78'
                self.assertEqual(routes.count(expected), int(record['state'] == 'active'))

    def test_retire_any_subset_including_runtime_owner(self):
        original = deepcopy(self.data)
        for module, *_ in FORMS:
            original[module]['state'] = 'active'
        baseline, claims, _ = registry.validate(original)
        for mask in range(8):
            data = deepcopy(original)
            removed = set()
            for i, (module, _, _, quest, _, _) in enumerate(FORMS):
                if not mask & (1 << i):
                    data[module]['state'] = 'retired'
                    removed.add(str(quest))
            with self.subTest(active_mask=mask), patch.object(registry, 'load', return_value=data):
                table, current, _ = registry.validate(data)
                self.assertEqual(current, claims)
                self.assertEqual(table.splitlines(), [line for line in baseline.splitlines()
                                                       if line.split('\t')[1] not in removed])
                self.assertEqual(pub.active_mask(data), mask)
                if mask:
                    self.assertEqual(pub.catalog()[1], table)
                    self.assertEqual([b.species for b in pub.active_birds(data)],
                                     [r[2] for i, r in enumerate(FORMS) if mask & (1 << i)])
                else:
                    with self.assertRaisesRegex(ValueError, 'All hunts retired'):
                        pub.catalog()

    def test_only_one_map_provider(self):
        self.assertEqual(self.claims['custom-map', 78], OWNER)
        self.assertEqual(self.data[OWNER]['maps'], [78])
        for module, *_ in FORMS[1:]:
            self.assertEqual(self.data[module]['maps'], [])
            self.assertEqual(self.data[module]['paths'], [])
        names = {row[0] for row in FORMS}
        paths = {key for (kind, key), owner in self.claims.items()
                 if kind == 'path' and owner in names}
        self.assertEqual(len(paths), 130)
        self.assertIn('loc/arc/stage/map_com/m78.arc', paths)


if __name__ == '__main__':
    unittest.main()
