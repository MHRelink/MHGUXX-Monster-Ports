"""Synthetic claims, no local installation required."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import registry as reg
import map_port as mp
from test_map_port import make_quest


def port(name,sid):
    qid=12000000+sid
    return dict(module=name,name=name,source='Test',maintainer='dev',state='active',
                era='legacy',species=sid,icon=dict(code=qid,path='GUI/icon/'+name),
                quests=[dict(id=qid,map=17,stars=3,rem=91000+sid,order=qid)],
                items=[],maps=[],ranks=[],paths=[],hooks=[])


class Claims(unittest.TestCase):
    def setUp(self):
        self.a,self.b=port('one',201),port('two',202)
        self.data={'one':self.a,'two':self.b}

    def check(self):
        return reg.validate(self.data)[0]

    def test_groups_and_states(self):
        self.a.update(era='spinoff')
        self.b.update(era='modern')
        self.b['quests'][0].update(map=23,template=11210)
        self.b['quests'].append(dict(id=12001001,map=103,stars=3,order=1,rem=94001))
        table=self.check()
        self.assertIn('mh.legacy\t3\t17',table)
        self.assertIn('mh.modern\t3\t23',table)
        self.assertTrue(table.splitlines()[1].startswith('two\t12001001'))
        for state in ('retired','reserved'):
            self.b.update(state=state)
            self.assertNotIn('two',self.check())
            self.b['species']=201
            with self.assertRaisesRegex(ValueError,'species'):
                self.check()
            self.b['species']=202

    def test_historical_items_remain_reserved(self):
        self.a.update(items=[3510], retired_items=[3180])
        self.assertEqual(reg.validate(self.data)[1][('item',3180)], 'one')
        for record in (self.a, self.b):
            record['items'].append(3180)
            with self.assertRaisesRegex(ValueError, 'already claimed'):
                self.check()
            record['items'].pop()

    def test_unique(self):
        self.a.update(paths=['FX/Test.bin'],items=[3100])
        cases=[dict(species=201),dict(species=1),dict(paths=['fx/test.BIN']),dict(items=[3100]),
               dict(paths=['eng/quest/questdata/questdata_12000201_eng.gmd']),
               dict(paths=['arc/enemy/em201_00.arc']), dict(paths=['../file']), dict(ranks=[2,2]),
               dict(icon=dict(code=12000201,path='GUI/icon/other')),dict(unknown=0),
               dict(icon=dict(code=300,path='GUI/icon/ONE')),dict(items=[2990]),dict(era='typo')]
        for change in cases:
            with self.subTest(change=change),self.assertRaises(ValueError):
                reg.validate({'one':self.a,'two':dict(self.b,**change)})
        for change in (dict(id=12000201),dict(rem=91201),dict(map=100),dict(map=200),
                       dict(map=0),dict(stars=9),dict(template=-1),dict(stars=True)):
            q=dict(self.b['quests'][0],**change)
            with self.subTest(change=change),self.assertRaises(ValueError):
                reg.validate({'one':self.a,'two':dict(self.b,quests=[q])})
        with self.assertRaisesRegex(ValueError,'duplicate JSON'):
            reg.parse('{"x": 1,"x": 2}')

    def test_maps(self):
        self.a['quests'][0]['map']=130
        with self.assertRaisesRegex(ValueError,'provider'):
            self.check()
        self.b.update(maps=[30],state='reserved')
        with self.assertRaisesRegex(ValueError,'provider'):
            self.check()
        self.b['state']='active'
        self.check()
        self.a['maps']=[30]
        with self.assertRaisesRegex(ValueError,'custom-map'):
            self.check()

    def test_hooks(self):
        hook=dict(offset='0x1000',mode='before',scope='species')
        self.a['hooks']=[hook]
        self.b['hooks']=[dict(hook,mode='after')]
        self.check()
        for change in (dict(mode='exclusive'),dict(scope='global'),dict(offset='0x3bb318')):
            self.b['hooks']=[dict(hook,**change)]
            with self.assertRaisesRegex(ValueError,'hook'):
                self.check()

    def test_three_species_and_two_result_overrides(self):
        self.data['three'] = port('three',203)
        selector = dict(offset='0x684b4',mode='before',scope='species')
        for p in self.data.values():
            p['hooks']=[dict(selector)]
        a,b = '0xb0a30','0x75338'
        self.a['hooks'].append(dict(selector,offset=a,mode='exclusive'))
        self.b['hooks'].append(dict(selector,offset=b,mode='exclusive'))
        for order in (self.data,dict(reversed(self.data.items()))):
            _,_,hooks = reg.validate(order)
            self.assertEqual(set(hooks[0x684b4]),set(order))
            for offset in (a,b):
                other = deepcopy(order)
                other['three']['hooks'].append(dict(selector,offset=offset))
                with self.assertRaisesRegex(ValueError,offset):
                    reg.validate(other)
            # A new callback that can replace the shared roll must never
            # silently displace the two remaining species.
            other = deepcopy(order)
            other['three']['hooks'][0]['mode']='exclusive'
            with self.assertRaisesRegex(ValueError,'0x684b4'):
                reg.validate(other)

    def test_extended_patch(self):
        first = dict(offset='0x3000',mode='exclusive',scope='species',size=8)
        self.a['hooks']=[first]
        self.b['hooks']=[dict(offset='0x3008',mode='before',scope='species')]
        self.check()
        self.b['hooks'][0]['offset']='0x3004'
        for ordered in (self.data,dict(reversed(self.data.items()))):
            with self.assertRaisesRegex(ValueError,'0x3004'):
                reg.validate(ordered)
        self.b['hooks']=[]
        for change in (dict(offset='0x3bb314'),dict(size=6),dict(size=0),
                       dict(mode='after'),dict(offset='0xfffffffc')):
            self.a['hooks']=[dict(first,**change)]
            with self.assertRaisesRegex(ValueError,'hook'):
                self.check()

    def test_capacity(self):
        self.a['quests']=[dict(id=13000000+i,map=17,stars=1,order=i,rem=i) for i in range(256)]
        with self.assertRaisesRegex(ValueError,'256'):
            self.check()
        data={f'p{i}':port(f'p{i}',i) for i in range(2000,2120) if i!=2048}
        with self.assertRaisesRegex(ValueError,'118'):
            reg.validate(data)

    def test_base_keeps_ids(self):
        old=deepcopy(self.data)
        old['one']['icon']['path'] = 'gui/icon/one'
        def git(args,**kwargs):
            arg=args[3]
            if arg=='rev-parse':
                return 'ref'
            if arg=='ls-tree':
                return '\n'.join('ports/'+k+'/port.json' for k in old)
            return json.dumps(old[args[-1].split('/')[1]])
        with patch.object(reg.subprocess,'check_output',git):
            self.a['quests'][0]['map']=23
            reg.check_base('main',self.data,reg.validate(self.data)[1])
            self.b['runtime_module']='one'
            with self.assertRaisesRegex(ValueError,'active runtime_module'):
                reg.check_base('main',self.data,reg.validate(self.data)[1])
            del self.b['runtime_module']
            self.a['quests'][0]['rem']=92000
            with self.assertRaisesRegex(ValueError,'belongs'):
                reg.check_base('main',self.data,reg.validate(self.data)[1])

    def test_isolated_dead_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'foreign'
            rom=folder/'romfs/nativeNX/GUI/icon'
            rom.mkdir(parents=True)
            (folder/'mod.ini').touch()
            (rom/'ONE.tex').touch()
            with self.assertRaisesRegex(ValueError,'owned by one'):
                reg.check_mods(Path(tmp),self.data)

    def test_runtime_owner(self):
        claims=reg.validate(self.data)[1]
        self.b.update(runtime_module='one')
        table,actual,_=reg.validate(self.data)
        self.assertEqual(claims,actual)
        self.assertIn('one\t12000202\t202\tmh.legacy\t3\t17',table)
        for change in (dict(runtime_module='two'),dict(runtime_module='missing'),
                       dict(maintainer='other'),dict(state='reserved')):
            with self.subTest(change=change),self.assertRaisesRegex(ValueError,'runtime_module'):
                reg.validate({'one':self.a,'two':dict(self.b,**change)})
        self.a.update(runtime_module='two')
        with self.assertRaisesRegex(ValueError,'runtime_module'):
            self.check()

    def test_monster_icon_casing_and_claims(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(reg, 'ROOT', Path(tmp)):
            req = SimpleNamespace(module='later-port', action='reserve', name='New', maintainer='dev',
                                  source='Test', species=203, quest=None, era='legacy', map=17, stars=3)
            reg.reserve(req, self.data)
            self.assertEqual(reg.load()['later-port']['icon']['path'], 'GUI/icon/later_port')
        for wrong in ('gui/icon/one', 'Gui/icon/one', 'GUI/Icon/one'):
            self.a['icon']['path'] = wrong
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, 'GUI/icon/'):
                self.check()
        self.a['icon']['path'] = 'GUI/icon/one'
        self.b['paths'] = ['gui/Icon/ONE.tex']
        with self.assertRaisesRegex(ValueError, 'already claimed'):
            self.check()

    def stage(self,folder,port,*,icon_file=None):
        root=folder/'romfs/nativeNX'
        _,claims,_=reg.validate(self.data)
        for (kind,key),owner in claims.items():
            if kind=='path' and owner==port['module'] and key.endswith(('.tex','.arc','.gmd')):
                if key == port['icon']['path'].lower()+'.tex':
                    key = icon_file or port['icon']['path']+'.tex'
                (root/key).parent.mkdir(parents=True,exist_ok=True)
                (root/key).touch()
        (folder/'mod.ini').write_text(f'[mod]\nid={folder.name}\n')
        sid=port['species']
        qid=12000000+sid
        q=dict(quest_id=qid,category='hub',star=3,icons=[qid],required_species=sid)
        m=dict(id=sid,icon_texture=dict(port['icon'], path=port['icon']['path'].replace('/','\\')))
        stage=port['quests'][0]['map']
        if stage % 100 >= 28:
            q['required_map'] = stage % 100
        rows=make_quest(qid,stage,0,sid,1)
        for key,body in rows.items():
            name,typ=key
            if typ==mp.BOSS:
                continue
            if typ==mp.QDL:
                data=bytearray(body)
                for i in (7,8,9):
                    struct.pack_into('<16s',data,12+(i+1)*20,f'rem_{i}{91000+sid}'.encode())
                struct.pack_into('<16s',data,12+13*20,f'supp_{qid}'.encode())
                body=rows[key]=bytes(data)
            path=root/(name.replace('\\','/')+('.ext' if typ==mp.EXT else '.qdl'))
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(body)
        arc=root/f'loc/arc/quest/q{qid}.arc'
        arc.write_bytes(mp.encode_arc(rows))
        return m,q,arc

    def test_icon_spelling_on_disk_and_in_both_manifests(self):
        owner = 'anjanath-lab'
        self.data = {owner: port(owner, 180)}
        p = self.data[owner]
        for wrong in ('gui/icon/anjanath-lab.tex', 'GUI/icon/ANJANATH-LAB.tex', None):
            with self.subTest(icon_file=wrong), tempfile.TemporaryDirectory() as tmp:
                folder = Path(tmp)/owner
                actor, quest, _ = self.stage(folder, p, icon_file=wrong)
                batch = dict(monsters=[actor], quests=[quest])
                for filename in ('content.json', 'actions.json'):
                    (folder/filename).write_text(json.dumps(batch))
                if wrong:
                    with self.assertRaisesRegex(ValueError, 'exact icon file spelling'):
                        reg.check_mods(Path(tmp), self.data)
                    continue
                reg.check_mods(Path(tmp), self.data)
                bad = deepcopy(batch)
                bad['monsters'][0]['icon_texture']['path'] = r'gui\icon\anjanath-lab'
                for filename in ('content.json', 'actions.json'):
                    (folder/filename).write_text(json.dumps(bad))
                    with self.assertRaisesRegex(ValueError, filename):
                        reg.check_mods(Path(tmp), self.data)
                    (folder/filename).write_text(json.dumps(batch))

    def test_shared_runtime(self):
        self.b.update(runtime_module='one',ranks=[3],items=[3101])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'one'
            m,q,_=self.stage(folder,self.a)
            n,t,_=self.stage(folder,self.b)
            n['texture']=n.pop('icon_texture')
            d=dict(monsters=[n,m],quests=[q,t],items=[dict(id=3101)],rewards=[dict(species=202,rank=3)])
            def check(**changes):
                (folder/'content.json').write_text(json.dumps(dict(d,**changes)))
                reg.check_mods(Path(tmp),self.data)
            check()
            for change in (dict(monsters=[m,m]),dict(quests=[q,dict(t,required_species=201)]),
                           dict(items=[]),dict(rewards=[dict(species=201,rank=3)]),
                           dict(monsters=[m,dict(n,texture=m['icon_texture'])])):
                with self.subTest(change=change),self.assertRaises(ValueError):
                    check(**change)
            del self.b['runtime_module']
            with self.assertRaisesRegex(ValueError,'owned by two'):
                check()

    def test_retired_primary_still_provides_map(self):
        self.a.update(maps=[78], paths=['arc/stage/m78d/a00.arc'])
        self.b.update(runtime_module='one')
        self.b['quests'][0]['map'] = 78
        old = deepcopy(self.data)
        self.a['state'] = 'retired'
        table, claims, _ = reg.validate(self.data)
        self.assertEqual(reg.validate(old)[1], claims)
        self.assertNotIn('12000201', table)
        self.assertIn('one\t12000202\t202\tmh.legacy\t3\t78', table)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'one'
            m,q,_ = self.stage(folder, self.b)
            root = folder/'romfs/nativeNX'
            # Keep map resources under the original runtime even without its own actor.
            shared = root/self.a['paths'][0]
            shared.parent.mkdir(parents=True)
            shared.touch()
            batch = dict(monsters=[m], maps=[dict(id=78)], quests=[q])
            (folder/'content.json').write_text(json.dumps(batch))
            reg.check_mods(Path(tmp), self.data)
            shared.unlink()
            with self.assertRaisesRegex(ValueError,'missing'):
                reg.check_mods(Path(tmp), self.data)
            shared.touch()
            (root/'arc/enemy/em201_00.arc').touch()
            with self.assertRaisesRegex(ValueError, 'owned by one'):
                reg.check_mods(Path(tmp), self.data)
        self.b['state'] = 'retired'
        third = port('three',203)
        third['quests'][0]['map'] = 78
        with self.assertRaisesRegex(ValueError, 'missing provider'):
            reg.validate({**self.data, 'three':third})

    def test_retired_variant_excluded_from_package(self):
        self.b.update(runtime_module='one', state='retired', ranks=[3],items=[3101])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)/'one'
            m,q,_ = self.stage(folder,self.a)
            batch = dict(monsters=[m], quests=[q])
            (folder/'content.json').write_text(json.dumps(batch))
            reg.check_mods(Path(tmp), self.data)
            for key, row in (('monsters',dict(id=202)), ('items',dict(id=3101)),
                             ('rewards',dict(species=202,rank=3)), ('quests',dict(quest_id=12000202))):
                with self.subTest(key=key), self.assertRaises(ValueError):
                    (folder/'content.json').write_text(json.dumps({**batch, key:batch.get(key,[])+[row]}))
                    reg.check_mods(Path(tmp), self.data)

    def test_mixed_arc(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)/'one'
            m,q,arc=self.stage(folder,self.a)
            qid=q['quest_id']
            (folder/'content.json').write_text(json.dumps(dict(monsters=[m],quests=[q])))
            reg.check_mods(Path(tmp),self.data)
            arc.write_bytes(mp.encode_arc(make_quest(qid,23,1,201,2)))
            with self.assertRaisesRegex(ValueError,'inconsistent quest ARC'):
                reg.check_mods(Path(tmp),self.data)


if __name__=='__main__':
    unittest.main()
