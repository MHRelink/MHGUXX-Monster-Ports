"""Run the portable source and registration checks without any game inputs."""
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from modern.project import ANJA, LUNA, project
from modern.bridge.ice_inputs import REQUIRED, missing_inputs


class ModernPorts(unittest.TestCase):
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

    def test_anjanath_both_manifests_must_describe_the_same_hunt(self):
        with patch.object(sys, 'path', [str(ROOT/'tools/modern/bridge'), *sys.path]):
            verify = runpy.run_path(str(ROOT/'ports'/ANJA/'hub.py'))['verify_pair']
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name, hits in (('content.json', 199), ('actions.json', 26)):
                moves = [dict(hits=[0]*hits)] + [dict() for _ in range(173)]
                controller = dict(moves=moves, attack_rows=49)
                actor = dict(id=180, controller=controller,
                             icon_texture=dict(code=12000100, path=r'gui\icon\anjanath_mr'))
                quest = dict(quest_id=12000100, category='hub', star=3, group=[0,0,0],
                             unlock={'kind':'always'}, required_species=180, icons=[12000100])
                data = dict(monsters=[actor], quests=[quest], items=[dict(id=i) for i in range(3180,3188)])
                (folder/name).write_text(json.dumps(data))
            self.assertTrue(verify(folder))
            for change in (dict(category='village'), dict(required_species=181), dict(quest_id=12000133)):
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, 'actions.json'):
                    wrong = dict(data, quests=[dict(quest, **change)])
                    (folder/'actions.json').write_text(json.dumps(wrong))
                    verify(folder)


if __name__ == '__main__':
    unittest.main()
