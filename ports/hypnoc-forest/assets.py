"""Convert local MHF-Z and GU inputs into the three registered Great Forest hunts."""
from hashlib import sha256
from importlib.util import spec_from_file_location, module_from_spec
from struct import pack_into, unpack_from
from zipfile import ZipFile
import json
import re
import zipfile

from birds import BIRDS, MAP, checked
import motions
import textures


def load_helper(path, digest):
    # Execute the exact bytes that were checked, independent of local .pyc files.
    source = checked(path, digest)
    spec = spec_from_file_location(path.stem, path)
    module = module_from_spec(spec)
    exec(compile(source, str(path), "exec"), module.__dict__)
    return module


def u32(data, offset):
    return unpack_from('<I', data, offset)[0]


SLOTS={0x58a15856:0,0x76820d81:4,0x70bb64ba:26,0x5653c1b0:28,0x1ac7b52d:30,
       0x59d9c3da:32,0x48e8ac29:33,0x1bbc291e:34,0x4bf84f6f:40,0x56d892d0:41,
       0x197e4d7a:42,0x15e98d21:43,0x947f3c8:44}


class Assets:
    def __init__(self, paths):
        self.paths = paths
        self.q = load_helper(paths.tools / 'frontier_quest.py',
                             '1b81412985f3f6a37749d8eafc293f9f56f2310b323efa0adf9662bb3c31a88d')
        self.decode = load_helper(paths.reader,
                                  '9088b65f4b3d6d901dc5cc56e9923135f9a4ccb15b8902af3487f51878555fef').decode
        self._packs = {}

    def pack(self, source):
        if source not in self._packs:
            self._packs[source] = self._unpack(source)
        return self._packs[source]

    def entry(self, data, i):
        assert 0<=i<u32(data,0) and len(data)>=12+8*i
        start,n=unpack_from('<II',data,4+8*i)
        assert start>=4+8*u32(data,0) and 0<n<=len(data)-start
        return self.decode(data[start:start+n])

    def _unpack(self, source):
        bird=next(b for b in BIRDS if b.source==source)
        raw=self.decode(checked(self.paths.fz/f'emmodel/em{source:03}.pac',bird.pac))
        mesh, tex, mot=[self.entry(raw,i) for i in range(3)]
        model,skl=self.entry(mesh,0),self.entry(mesh,1)
        assert (len(model),len(skl),u32(tex,0))==(417112,12896,4)
        return model,skl,[self.entry(tex,i) for i in range(4)],mot

    def icon(self, bird):
        data=checked(self.paths.fz/'micon128.bin','ee1362fdb39a469656e0f0030cba894f2532b2844ed9a89150beb59003dde93d')
        off,size=unpack_from('<II',data,4+8*bird.picture)
        tex=textures.tex(data[off:off+size],sprite=True)
        if not bird.variant:
            assert sha256(tex).hexdigest()=='1c333d6b83cf5f7362980963e14a3e07db73d6c4330684a1295b72527f60ecb9'
        self.q.emit(self.paths.nx,bird.key+'.tex',tex)

    def monster(self, bird, hde, hts):
        q = self.q
        normal,base_skl,_,base_mot=self.pack(74)
        model,skl,images,mot=self.pack(bird.source)
        assert model==normal and skl==base_skl
        arc = self.paths.model
        base=checked(arc,'b3c3ddfc247790e986316d178ff27a15fe172308b95eda42de46c927f6aae8ee')
        omit={n for n,t,*_ in q.members(base) if not n.startswith('enemy\\') or t==0x3aabba02}
        cache_lmt,=(fn() for n,k,_,__,fn in q.members(base) if n not in omit and k==0x76820d81)
        if bird.variant:
            lmt,stats=motions.convert(skl,mot,base_mot,cache_lmt)
        else:
            lmt=cache_lmt
            stats=dict(source_slots=len(motions.directory(mot)),clips=sum(bool(u32(lmt,8+4*i)) for i in range(200)),rebuilt={})
        stats.update(source=bird.source,tag=bird.tag,model=sha256(model).hexdigest(),skeleton=sha256(skl).hexdigest(),
                     lmt=sha256(lmt).hexdigest(),pngs=[sha256(v).hexdigest() for v in images])
        (self.paths.out/f'motion-{bird.source:03}.json').write_bytes(json.dumps(stats,indent=2).encode())
        replaced=set()
        def rename(path):
            return path.replace('em112_00',bird.tag).replace('em112','em174')
        def rekey(name,kind,unpack):
            if kind==0x70bb64ba: data=hde
            elif kind==0x5653c1b0: data=hts
            elif kind==0x76820d81: data=lmt
            elif kind==0x2749c8a8:
                # Keep the MOD material labels byte-identical to their MRL hash keys.
                # Only the MRL texture references are paths.
                data=rename(unpack().decode('latin1')).encode('latin1')
            elif kind==0x241f5deb and not name.endswith('\\black'):
                i=int(name[-2:])
                data=textures.tex(images[i])
                if not bird.variant: assert data==unpack()
                replaced.add(i)
            else: data=unpack()
            return rename(name),data
        result=q.archive(arc,rekey,omit=omit)
        assert replaced==set(range(4))
        q.emit(self.paths.nx,f'arc/enemy/{bird.tag}.arc',result)
        resources=[]
        for name,kind,*_ in q.members(result):
            if kind in SLOTS: resources.append(dict(slot=SLOTS[kind],path=name))
            elif kind==0x33a84e14: resources.append(dict(slot=46+int(re.search(r'hagi_s(\d)',name)[1]),path=name))
        assert sorted(r['slot'] for r in resources)==sorted(SLOTS.values())+list(range(46,51))
        return resources,lmt

    def quest(self, bird):
        q = self.q
        # Copy HP, attack, defense and progression from an existing hunt of the same G rank.
        mirror=self.paths.gu/f'loc/arc/quest/q{bird.unlock:07}.arc'
        ext,=(fn() for _,kind,_,__,fn in q.members(mirror.read_bytes()) if kind==q.EXT)
        assert (u32(ext,12),ext[18],ext[19])==(bird.unlock,10+bird.stars,5)
        rows=[(457,1,40),(408,2,35),(450,1,25)]
        rewards=q.reward_table([dict(item=i,quantity=n,weight=w) for i,n,w in rows],set())
        fee,main,hrp=bird.payout
        template=q.ArenaQuest(11408,bird.quest,None,ext[105],rewards,stat_ranks=tuple(ext[106:108]),
                              payout=q.Payout(fee,main,0,hrp,0),star=ext[18])
        q.build_arena_quests(self.paths.gu,self.paths.nx,[template],bird.species,bird.tag,MAP,(-1738.,0.,-38.),bird.titles)
        path=self.paths.nx/f'loc/arc/quest/q{bird.quest}.arc'
        def set_area(name,kind,unpack):
            if kind==q.SUPPLY:
                src=self.paths.gu/'loc/arc/quest/q0011106.arc'
                kit,=(fn()[8:24] for _,t,_,__,fn in q.members(src.read_bytes()) if t==q.SUPPLY)
                assert kit==bytes.fromhex('b3060100')*4
                data=bytearray(unpack())
                assert len(data)==168 and not any(data[72:88])
                data[72:88]=kit
                return name,data
            if kind==q.BOSS_SET and name.endswith(bird.tag):
                data=bytearray(unpack())
                assert len(data)==32 and u32(data,12)==1
                pack_into('<If',data,12,7,44.1)
                return name,data
        path.write_bytes(q.archive(path,set_area))
        return dict(quest_id=bird.quest,category='hub',star=10+bird.stars,prowler=False,group=[0,0,1],
                    unlock=dict(kind='mirror',quest_id=bird.unlock),required_species=bird.species,
                    required_map=MAP,player_start_area=0,icons=[bird.icon])


    def forest(self):
        # Apply the pinned map_com correction after the original map package.
        q = self.q
        base, patch = self.paths.forest, self.paths.patch
        wanted = re.compile(r'(arc/stage/m71d/(?:m71d|a0[0-8])\.arc|loc/arc/stage/map_com/m71\.arc|'
                            r'(chS|chT|eng|fre|ger|ita|spa)/arc/stage/(?:mapUI/m71d/a0[0-8]_ui_\2|map_com/m71_\2)\.arc|'
                            r'sound/bgm/map/m71d/wav/m71(?:a\d\d|cmp)d\.opus)')
        with ZipFile(base) as z, ZipFile(patch) as update:
            files = {}
            for source, digest in [(z,'48ff31754bad5d4ba828eeda908b8d26d6e3a41acb350e28e7ef96ea5feae594'),
                                   (update,'5883a80f470fc02652ce3c4d0babbcb8f1269d698219e40fae9e3eb474751a3a')]:
                h = sha256()
                for name in sorted(source.namelist()):
                    rel = name.partition('X-mhfz-monsters/romfs/nativeNX/')[2]
                    if not wanted.fullmatch(rel): continue
                    assert source.getinfo(name).file_size < 12*1024**2
                    h.update(source.read(name))
                    files[rel] = zipfile.Path(source,name)
                assert h.hexdigest() == digest, (source.filename,h.hexdigest())
            assert len(files) == 94
            def rename(s):
                return s.replace('m71','m78').replace('map71','map78').replace('map_71','map_78').replace('ase71','ase78')
            def rekey(name, kind, unpack):
                new = rename(name)
                # MOD material names must retain the MRL's hashes; never substitute pixels or vertex bytes.
                if kind in (0x2749c8a8,0x15d782fb,0x1bcc4966,0x2543b93e,0x4c0db839,0x167dbbff,0x22948394):
                    data = unpack()
                    fixed = rename(data.decode('latin1')).encode('latin1')
                    if data != fixed: return new,fixed
                if new != name: return new,unpack()
            for rel, file in files.items():
                data = q.archive(file,rekey) if rel.endswith('.arc') else file.read_bytes()
                q.emit(self.paths.nx,rename(rel),data)
            return [rename(p) for p in files]
