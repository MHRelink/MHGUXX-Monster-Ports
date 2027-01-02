"""Exercise the public CLI on isolated synthetic registrations."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import registry
from test_registry import port
from test_weapon_registry import batch, custom, weapon


class Planning(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        override = patch.object(registry, 'ROOT', self.root)
        override.start()
        self.addCleanup(override.stop)
        self.write('ports/one/port.json', port('one', 201))
        self.common = ['--name', 'Sample', '--source', 'Original', '--maintainer', 'dev']
        self.monster = ['reserve', '--module', 'two', '--era', 'legacy', '--species', '202', '--map', '23']
        self.blade = ['reserve-weapon', '--module', 'blade', '--weapon', '0', '--equipment', '48011']

    def write(self, path, obj):
        path = self.root / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(obj), encoding='utf8')
        return path

    def cli(self, *args):
        out = io.StringIO()
        with patch.object(sys, 'argv', ['registry.py', *args]), redirect_stdout(out):
            registry.main()
        return out.getvalue()

    def plan(self, module, *extra):
        return json.loads(self.cli('plan', module, '--json', *extra))

    def test_previews_match_real_reservations(self):
        for flags, path in [(self.monster, 'ports/two/port.json'), (self.blade, 'weapons/blade/weapon.json')]:
            preview = json.loads(self.cli(*flags, *self.common, '--dry-run'))
            self.assertEqual(preview['target'], path)
            self.assertFalse((self.root / path).parent.exists())
            self.cli(*flags, *self.common)
            saved = self.plan(preview['record']['module'])
            self.assertEqual(saved['record'], preview['record'])
            self.assertEqual(saved['registration'], path)
            self.assertEqual(saved['record']['state'], 'reserved')
            with self.assertRaisesRegex(ValueError, 'already exists'):
                self.cli(*flags, *self.common, '--dry-run')

    def test_preview_checks_collisions_and_imports_only_ids(self):
        with self.assertRaisesRegex(ValueError, 'already claimed'):
            self.cli(*self.monster, *self.common, '--species', '201', '--dry-run')
        self.assertFalse((self.root / 'ports/two').exists())
        local = self.write('local/batch.json', batch(0, 48011))
        output = self.cli('reserve-weapon', '--module', 'blade', *self.common, '--content', str(local), '--dry-run')
        self.assertNotIn('levels', output)
        self.assertNotIn(str(local), output)
        self.assertEqual(json.loads(output)['record']['weapons'][0]['equipments'], [48011])
        self.assertFalse((self.root / 'weapons').exists())

    def test_shared_runtime_map_provider_and_hooks(self):
        hook = dict(offset='0x1000', mode='before', scope='species')
        primary = dict(port('one', 201), maps=[30], state='retired')
        self.write('ports/one/port.json', primary)
        self.write('ports/one/build.py', 'not executed')
        self.write('ports/two/port.json', dict(port('two', 202), runtime_module='one', hooks=[hook]))
        other = dict(port('three', 203), hooks=[hook])
        other['quests'][0]['map'] = 130
        self.write('ports/three/port.json', other)
        member = self.plan('two')
        self.assertEqual(member['runtime'], 'one')
        self.assertEqual(member['source']['entries'], ['ports/one/build.py'])
        self.assertEqual(member['members'], {'one': 'retired', 'two': 'active'})
        self.assertEqual(member['related'], {'three': ['dependent', 'hook:0x1000']})
        self.assertEqual(self.plan('three')['related'], {'one': ['hook:0x1000', 'requires']})
        self.assertIn('retired', self.cli('plan', 'one'))

    def test_custom_weapon_dependencies(self):
        self.write('weapons/provider/weapon.json', custom('provider', 16, 1000, 128, 10))
        self.write('weapons/extra/weapon.json', weapon('extra', 16, 1001))
        self.assertEqual(self.plan('provider')['related'], {'extra': ['dependent']})
        self.assertEqual(self.plan('extra')['related'], {'provider': ['requires']})

    def test_compatibility_is_optional_and_does_not_allocate(self):
        for bad in ('../outside', 'One', 'shared', 'con', 'hunt-collections'):
            with self.assertRaises(ValueError):
                self.plan(bad)
        self.assertIsNone(self.plan('other')['compatibility'])
        compat = self.root / 'compat'
        for folder in ('mods', 'retired', 'reservations', 'sources'):
            (compat / folder).mkdir(parents=True)
        self.write('compat/catalog/monster-ports.json', {'other': {'runtime': 'group'}})
        self.write('compat/mods/group/mod.json', {'version': '1.0'})
        self.write('compat/sources/group/source.json', {'entry': 'main.c', 'build': 'README.md'})
        self.write('compat/reservations/Other.json', {'owner': 'test'})
        self.write('compat/retired/old/mod.json', {'version': '0.1'})
        plan = self.plan('other', '--compat', str(compat))
        self.assertIsNone(plan['record'])
        records = plan['compatibility']['records']
        self.assertEqual(records['mods/group/mod.json']['version'], '1.0')
        self.assertEqual(records['sources/group/source.json']['entry'], 'main.c')
        self.assertIn('reservations/Other.json', records)
        self.assertNotIn('reserve-weapon', str(plan['steps']))
        self.assertNotIn('reserve-weapon', str(self.plan('old', '--compat', str(compat))['steps']))
        self.assertFalse((self.root / 'ports/other').exists())
