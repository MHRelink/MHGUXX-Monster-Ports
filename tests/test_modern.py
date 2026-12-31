"""Run the portable source and registration checks without any game inputs."""
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from modern.project import ANJA, LUNA, project
PORT = ROOT/'ports'/'anjanath-lab'
with patch.object(sys, 'path', [str(PORT), *sys.path]):
    import materials
    import migrate_materials
from modern.bridge import ice_inputs
from modern.bridge.ice_inputs import REQUIRED, missing_inputs


class ModernPorts(unittest.TestCase):
    def test_six_portrait_recipes_match_registered_files(self):
        # Load the actual declarations without importing game converters or Pillow.
        modules = {'quest': SimpleNamespace(ROOT=ROOT, write=None),
                   'sources': SimpleNamespace(ICON=ice_inputs.ICON, write=None),
                   'iceborne': SimpleNamespace(texture=None), 'ice_inputs': ice_inputs,
                   'source': SimpleNamespace(sb=None), 'params.inputs': SimpleNamespace(inputs=None),
                   'PIL': SimpleNamespace(Image=None)}
        adapters = {ANJA: 'quest_icon.py', LUNA: 'portrait.py'}
        for name in (ANJA, LUNA, 'stygian-zinogre', 'molten-tigrex', 'pink-rathian', 'azure-rathalos'):
            with self.subTest(module=name), patch.dict(sys.modules, modules):
                port = ROOT/'ports'/name
                claim = json.loads((port/'port.json').read_bytes())
                if name in adapters:
                    recipe = runpy.run_path(str(port/adapters[name]))
                    icon, file = recipe['PORTRAIT'], recipe['RESOURCE']
                else:
                    cells = runpy.run_path(str(port/'hunt_data.py'))['CELLS']
                    sys.modules['hunt_data'] = SimpleNamespace(CELLS=cells)
                    recipe = runpy.run_path(str(ROOT/'tools/tower_icons.py'))
                    icon = recipe['portrait'](claim['species'])
                    file = recipe['resource'](claim['species'])
                key = claim['icon']['path']
                self.assertTrue(key.startswith('GUI/icon/'))
                self.assertEqual(icon, dict(code=claim['icon']['code'], path=key.replace('/', '\\')))
                self.assertEqual(file, key+'.tex')

    def test_source_layout(self):
        for module in (ANJA, LUNA):
            with self.subTest(module=module), TemporaryDirectory() as tmp:
                work = Path(tmp).resolve()
                source, bridge, formats, run = project(module, work)
                self.assertEqual((run/'.mhgu-task').read_text().splitlines(),
                                 ['mhgu-run-v1', str(run)])
                for name in ('quest.py', 'pub_quests.py', 'arc_tool.py', 'species_pack.py', 'monster_ir.py'):
                    self.assertTrue((bridge/name).is_file(), name)
                self.assertTrue((formats/'re_efx/scene.h').is_file())
                if module == ANJA:
                    required = ['fresh_base.py', 'prepare_actions.py', 'hub.py', 'reuse.py',
                                'native/anjanath.c', 'native/pose_control.inc', 'texture_blocks.py']
                else:
                    required = ['catalog.py', 'data.py', 'think_data.py', 'params/motions.py',
                                'stage07.py', 'vfx/catalog_fx.py', 'vfx/bake_fx.py',
                                'audio/build_audio.py', 'luna.c']
                for name in required:
                    self.assertTrue((source/name).is_file(), name)
                for folder in (work/'01_plugins', formats):
                    for script in folder.rglob('*.py'):
                        compile(script.read_bytes(), str(script), 'exec')
                self.assertFalse((source/'port.json').exists())
                self.assertFalse((run/'runtime_mods').exists())

    def test_common_iceborne_assets_can_live_in_second_tree(self):
        with TemporaryDirectory() as tmp:
            source, shared = Path(tmp)/'primary', Path(tmp)/'common'
            secondary = ['assets/default_tex/noise_lin.tex', 'assets/default_tex/sphere_bm.tex',
                         'sound/wwise/windows/init.nbnk']
            for key in REQUIRED:
                file = (shared if key in secondary else source) / key
                file.parent.mkdir(parents=True, exist_ok=True)
                file.touch()
            self.assertEqual(missing_inputs(source, None), [source/key for key in secondary])
            self.assertEqual(missing_inputs(source, shared), [])

    def anjanath_inputs(self, folder, path, prior=False):
        for name, hits in (('content.json', 199), ('actions.json', 26)):
            moves = [dict(hits=[0]*hits)] + [dict() for _ in range(173)]
            controller = dict(moves=moves, attack_rows=49)
            actor = dict(id=180, controller=controller, icon_texture=dict(code=12000100, path=path))
            quest = dict(quest_id=12000100, category='hub', star=3, group=[0,0,0],
                         unlock={'kind':'always'}, required_species=180, icons=[12000100])
            controller['rewards'] = materials.bonuses()
            data = dict(monsters=[actor], quests=[quest], items=materials.items())
            if prior:
                for row in data['items']:
                    row['id'] = row['sort_id'] = migrate_materials.legacy(row['id'])
                for group in controller['rewards']:
                    for row in group['items']:
                        row[2] = migrate_materials.legacy(row[2])
            (folder/name).write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        return data, quest

    def test_anjanath_both_manifests_must_describe_the_same_hunt(self):
        with patch.object(sys, 'path', [str(ROOT/'tools/modern/bridge'), *sys.path]):
            verify = runpy.run_path(str(ROOT/'ports'/ANJA/'hub.py'))['verify_pair']
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            data, quest = self.anjanath_inputs(folder, r'GUI\icon\anjanath_mr')
            self.assertTrue(verify(folder))
            for change in (dict(category='village'), dict(required_species=181), dict(quest_id=12000133)):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'actions.json'):
                    wrong = dict(data, quests=[dict(quest, **change)])
                    (folder/'actions.json').write_text(json.dumps(wrong))
                    verify(folder)

    def test_material_ids_and_rewards(self):
        import struct
        ids = set(range(3510, 3518))
        self.assertEqual({row['id'] for row in materials.items()}, ids)
        self.assertEqual(set(json.loads((PORT/'port.json').read_bytes())['items']), ids)
        for table, start in ((materials.carve(), 28), (materials.reward(), 24)):
            values = [struct.unpack_from('<H', table, i)[0] for i in range(start, len(table)-1, 4)]
            self.assertTrue(set(values) <= ids | {0, 2129})
            self.assertTrue(ids.intersection(values))
            self.assertEqual(2129 in values, start == 28)
        with TemporaryDirectory() as tmp:
            batch, _ = self.anjanath_inputs(Path(tmp), ice_inputs.PORTRAIT['path'], prior=True)
            batch['monsters'][0]['controller']['rewards'][0]['items'][0][2] = 1234
            with self.assertRaises(ValueError):
                migrate_materials.upgrade(batch)

    def test_carves_rebuilt_from_prepared_input(self):
        import struct
        import zlib
        from arc_tool import HEADER, RECORD, read_entries, unpack_one
        prior = bytearray(materials.carve())
        for pos in range(28, len(prior)-1, 4):
            ident, = struct.unpack_from('<H', prior, pos)
            if 3510 <= ident <= 3517:
                struct.pack_into('<H', prior, pos, ident - 330)
        packed = zlib.compress(prior)
        index = HEADER.pack(b'ARC\0', 17, 5, 0)
        start = HEADER.size + 5 * RECORD.size
        for i in range(5):
            name = fr'enemy\hagi\hagi_s{i}_em180_00'.encode()
            index += RECORD.pack(name, 0x33a84e14, len(packed), 0x40000000 | len(prior),
                                 start + i * len(packed))
        with TemporaryDirectory() as tmp:
            src, dest = Path(tmp)/'old.arc', Path(tmp)/'new.arc'
            src.write_bytes(index + packed * 5)
            dest.write_bytes(migrate_materials.rebuild_carves(src))
            data, _, rows = read_entries(dest)
            self.assertEqual(len(rows), 5)
            for row in rows:
                self.assertEqual(unpack_one(data, row)[0], materials.carve())
            with self.assertRaisesRegex(ValueError, 'v1.1'):
                migrate_materials.rebuild_carves(dest)

    def test_prepared_portraits_are_rebuilt_with_exact_case(self):
        port = ROOT/'ports'/ANJA
        with patch.dict(sys.modules, ice_inputs=ice_inputs):
            verify = runpy.run_path(str(port/'hub.py'))['verify_pair']
        for prefix in ('gui', 'GUI'):
            with self.subTest(prefix=prefix), TemporaryDirectory() as tmp:
                work = Path(tmp).resolve()
                path = prefix + r'\icon\anjanath_mr'
                _, quest = self.anjanath_inputs(work, path, prior=True)
                if prefix == 'gui':
                    with self.assertRaisesRegex(ValueError, 'content.json'):
                        verify(work)
                for name in (*ice_inputs.GENERATED, *ice_inputs.PREPARED):
                    file = work/name.replace('/GUI/', f'/{prefix}/')
                    file.parent.mkdir(parents=True, exist_ok=True)
                    file.write_bytes(b'test')
                # Only the quest conversion needs game data. Run both real manifest writes.
                with patch.dict(sys.modules, ice_inputs=ice_inputs,
                                hub=SimpleNamespace(verify_pair=verify),
                                sources=SimpleNamespace(MOD_ID=ANJA, check=None, write=Path.write_bytes),
                                challenge=SimpleNamespace(build=lambda rom: dict(quest))):
                    with patch.object(migrate_materials, 'rebuild_carves', return_value=b'new'):
                        build = runpy.run_path(str(port/'reuse.py'))['build']
                    build(work/'stage', work, work)
                output = work/'stage/delivery/runtime_mods'/ANJA
                self.assertTrue(verify(output))
                self.assertEqual([p.relative_to(output).as_posix() for p in output.rglob('*.tex')],
                                 ['romfs/nativeNX/GUI/icon/anjanath_mr.tex'])
                for name in ('content.json', 'actions.json'):
                    original = json.loads((work/name).read_bytes())
                    self.assertEqual(original['monsters'][0]['icon_texture']['path'], path)


if __name__ == '__main__':
    unittest.main()
