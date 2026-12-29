"""Synthetic weapon records. Never reserve sample IDs or touch a real installation."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
import build_weapon
import registry as reg
import weapon_registry as wr
from test_registry import port


def weapon(mid, kind, eid):
    return dict(module=mid, name=mid, source='fixture', maintainer='dev', state='active',
                weapons=[dict(weapon=kind, equipments=[eid])], styles=[], icons=[],
                paths=[], items=[], hooks=[])


def custom(mid, kind, eid, slot, style):
    record = weapon(mid, kind, eid)
    record['icons'].append(dict(slot=slot, path='gui/'+mid))
    record['styles'].append(dict(weapon=kind, id=style, icon=slot))
    return record


def batch(kind, eid):
    row = dict(id=eid, name='Test', details='Test', levels=[dict(attack=10)])
    return dict(weapons=[dict(weapon=kind, equipments=[row])])


class Weapons(unittest.TestCase):
    def test_low_indices_are_per_class_high_ids_are_global(self):
        a = weapon('a', 0, 137)
        b = weapon('b', 1, 137)
        _, claims, _ = reg.validate({'a':a, 'b':b})
        self.assertEqual(claims['weapon-row', (1,137)], 'b')
        for other in (weapon('b',0,137), weapon('b',1,128), weapon('b',5,300),
                      weapon('b',15,300), weapon('b',16,255), weapon('b',0,65536),
                      weapon('b',0,False)):
            with self.subTest(other=other), self.assertRaises(ValueError):
                reg.validate({'a':a,'b':other})
        for kind, first in wr.FIRST_FREE.items():
            reg.validate({'a':weapon('a',kind,first)})
            with self.assertRaises(ValueError):
                reg.validate({'a':weapon('a',kind,first-1)})
        for eid in (256,65535):
            with self.assertRaisesRegex(ValueError,'equipment'):
                reg.validate({'a':weapon('a',0,eid), 'b':custom('b',16,eid,128,10)})

    def test_sharing_classes_and_protecting_other_domains(self):
        a = custom('a',16,1000,128,10)
        b = weapon('b',16,1001)
        reg.validate({'b':b,'a':a})
        with self.assertRaisesRegex(ValueError,'missing provider'):
            reg.validate({'b':b})
        for state in ('retired','reserved'):
            with self.assertRaisesRegex(ValueError,'unavailable'):
                reg.validate({'a':dict(a,state=state),'b':b})
        for other in (custom('b',16,2000,129,11), custom('b',17,2000,128,11),
                      custom('b',17,2000,129,10), custom('b',17,2000,127,11),
                      custom('b',17,2000,129,9)):
            with self.subTest(other=other), self.assertRaises(ValueError):
                reg.validate({'a':a,'b':other})
        c = custom('c',17,2000,129,11)
        c['weapons'].append(b['weapons'][0])
        a['weapons'].append(dict(weapon=17,equipments=[2001]))
        with self.assertRaisesRegex(ValueError,'cycle'):
            reg.validate({'a':a,'c':c})

    def test_monster_paths_items_and_hooks_are_shared_but_icons_are_separate(self):
        a = port('a',201)
        a['items'] = [3150]
        a['icon']['code'] = 215
        a['hooks'] = [dict(offset='0x1000',mode='before',scope='species')]
        b = custom('b',16,3150,215,31000)
        self.assertEqual(reg.validate({'a':a})[0],reg.validate({'a':a,'b':b})[0])
        for changes in (dict(items=[3150]),dict(paths=['GUI/icon/ONE.tex','GUI/ICON/A.tex']),
                        dict(hooks=[dict(offset='0x1000',mode='before',scope='weapon')]),
                        dict(hooks=[dict(offset='0x3bb318',mode='exclusive',scope='global')])):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                reg.validate({'a':a,'b':dict(b,**changes)})

    def test_explicit_models_and_private_icon_projection(self):
        data = batch(14,401)
        native = data['weapons'][0]['equipments'][0]
        native.update(model_id=150, icon_slot=200, icon='GUI\\blade')
        claim = dict(weapon('a',14,401), **wr.from_content(data))
        owners = reg.validate({'a':claim})[1]
        self.assertEqual(owners['weapon-model',(14,150)],'a')
        self.assertEqual(owners['path','gui/blade.tex'],'a')
        wr.check_content(claim,data)
        for change in (dict(id=402),dict(model_id=151),dict(icon_slot=201),
                       dict(icon='GUI\\different'),dict(id=81),dict(model_id=149,model='new')):
            wrong = deepcopy(data)
            wrong['weapons'][0]['equipments'][0].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                wr.check_content(claim,wrong)
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            wr.check_content(claim,dict(data,icons=[dict(slot=200,path='GUI\\blade')]))
        b = weapon('b',14,403)
        b['weapons'][0]['models'] = [150]
        with self.assertRaisesRegex(ValueError,'weapon-model'):
            reg.validate({'a':claim,'b':b})

    def test_build_requires_levels_and_matching_local_controllers(self):
        data = batch(0,301)
        data['styles'] = [dict(weapon=0, id=10, name='A', details='B',
                               controller='registered', art_slots=1)]
        data['controllers'] = [dict(weapon=0, id=10, art_slots=1, input='stock')]
        record = dict(weapon('a',0,301), **wr.from_content(data))
        wr.check_content(record, data)
        for changes in (dict(input='other'), dict(art_slots=0), dict(weapon=1), dict(id=11)):
            wrong = deepcopy(data)
            wrong['controllers'][0].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                wr.check_content(record,wrong)
        for levels in ([], [{}], [dict(attack=True)], [dict(attack=1)] * 256):
            wrong = deepcopy(data)
            wrong['weapons'][0]['equipments'][0]['levels']=levels
            with self.subTest(count=len(levels)), self.assertRaises(ValueError):
                wr.check_content(record,wrong)

    def test_base_and_retirement_keep_equipment_and_binding(self):
        old = weapon('a',0,301)
        old['styles'] = [dict(id=60001, weapon=0)]
        def git(args,**_):
            return {'rev-parse':'base','ls-tree':'weapons/a/weapon.json',
                    'show':json.dumps(old)}[args[3]]
        with patch.object(reg.subprocess,'check_output',git):
            def check(record):
                entries = {'a':record}
                reg.check_base('main',entries,reg.validate(entries)[1])
            check(dict(old,state='retired'))
            for changed in (dict(weapons=[dict(weapon=1,equipments=[301])]),
                            dict(styles=[dict(weapon=1,id=60001)]),
                            dict(weapons=[dict(weapon=0,equipments=[302])])):
                with self.subTest(change=changed),self.assertRaisesRegex(ValueError,'belongs'):
                    check(dict(old,**changed))
        with self.assertRaisesRegex(ValueError,'equipment'):
            reg.validate({'a':dict(old,state='retired'),'b':weapon('b',3,301)})

    def test_load_disallows_cross_category_module_collision(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for folder, name, obj in (('ports','port.json',port('a',201)),
                                      ('weapons','weapon.json',weapon('a',1,301))):
                path=root/folder/'a'/name
                path.parent.mkdir(parents=True)
                path.write_text(json.dumps(obj))
            with self.assertRaisesRegex(ValueError,'duplicate module'):
                reg.load(root)

    def test_cli_import_build_check_and_retire(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(reg,'ROOT',Path(tmp)):
            root=Path(tmp)
            (root/'ports').mkdir()
            path=root/'batch.json'
            path.write_text(json.dumps(batch(0,301)))
            args=['registry.py','reserve-weapon','--module','blade','--name','Blade',
                  '--maintainer','dev','--source','test','--content',str(path)]
            with patch.object(sys,'argv',args):
                reg.main()
                with self.assertRaises(ValueError):
                    reg.main()
            record=reg.load()['blade']
            self.assertEqual(record['state'],'reserved')
            self.assertEqual(record['weapons'][0]['equipments'],[301])
            self.assertNotIn('attack',json.dumps(record))
            with self.assertRaises(ValueError):
                build_weapon.build('blade', root/'out', content=path)
            record['state']='active'
            reg.record_path(record).write_text(json.dumps(record))
            build_weapon.build('blade',root/'out',content=path)
            mods=root/'out/runtime_mods'
            self.assertIn('rm.register_content',(mods/'blade/main.lua').read_text())
            reg.check_mods(mods,reg.load())
            with self.assertRaises(ValueError):
                build_weapon.build('blade',root/'out',content=path)
            (mods/'blade/content.json').write_text(json.dumps(batch(0,302)))
            with self.assertRaisesRegex(ValueError,'equipment'):
                reg.check_mods(mods,reg.load())
            reg.retire('blade',reg.load(),dry_run=True)
            self.assertEqual(reg.load()['blade'],record)
            reg.retire('blade',reg.load())
            self.assertEqual(reg.load()['blade'],dict(record,state='retired'))
            with self.assertRaisesRegex(ValueError,'retired'):
                reg.check_mods(mods,reg.load())

    def test_type_provider_dependencies_and_path_audit(self):
        provider=custom('blade',23,501,200,61000)
        user=weapon('branch',23,502)
        first=batch(23,501)
        first.update(icons=[dict(slot=200,path='gui\\blade')],
                     styles=[dict(id=61000,weapon=23,name='Trial',details='Trial',
                                  controller='stock',art_slots=1,
                                  weapon_type=dict(name='Trial',ranged=False,icon=200))])
        data={'blade':provider,'branch':user}
        with tempfile.TemporaryDirectory() as tmp, patch.object(reg,'ROOT',Path(tmp)):
            root=Path(tmp)
            (root/'ports').mkdir()
            for mid,content in (('blade',first),('branch',batch(23,502))):
                file=reg.record_path(data[mid])
                file.parent.mkdir(parents=True)
                file.write_text(json.dumps(data[mid]))
                file.with_name('content.json').write_text(json.dumps(content))
            reg.check_weapon_sources(data)
            (root/'gui').mkdir()
            (root/'gui/blade.tex').write_bytes(b'test')
            build_weapon.build('branch',root/'second')
            mods=root/'second/runtime_mods'
            with self.assertRaisesRegex(ValueError,'install blade'):
                reg.check_mods(mods,data)
            build_weapon.build('blade',root/'first',native_nx=root)
            (root/'first/runtime_mods/blade').rename(mods/'blade')
            reg.check_mods(mods,data)
            (mods/'blade/romfs/nativeNX/gui/blade.tex').unlink()
            with self.assertRaisesRegex(ValueError,'missing'):
                reg.check_mods(mods,data)


if __name__ == '__main__':
    unittest.main()
