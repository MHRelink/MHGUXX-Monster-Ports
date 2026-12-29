"""Verify a built Hypnocatrice module against the local inputs and this registry."""
from configparser import ConfigParser
from hashlib import sha256
import json
import math
from pathlib import PureWindowsPath
import re
from struct import unpack_from

from assets import Assets, u32
from birds import BIRDS, OWNER, VERSION, MAP, checked
from inputs import arguments
import fz_ai
import pub
import textures
import voices


def members(assets, path):
    entries=list(assets.q.members((assets.paths.nx/path).read_bytes()))
    data={(n,k):fn() for n,k,_,__,fn in entries}
    assert len(data)==len(entries)
    return data

def one(arc,kind):
    data,=(v for (_,k),v in arc.items() if k==kind)
    return data

def check_lmt(assets, bird,lmt,moves):
    info=json.loads((assets.paths.out/f'motion-{bird.source:03}.json').read_bytes())
    assert info['lmt']==sha256(lmt).hexdigest() and info['tag']==bird.tag
    assert lmt[:8]==b'LMT\0C\0\xc8\0'
    positions={i:u32(lmt,8+4*i) for i in range(200) if u32(lmt,8+4*i)}
    assert len(positions)==len(set(positions.values()))==info['clips']==[110,95,104][bird.variant]
    assert set(map(int,info['rebuilt']))==[set(),set(range(133,140)),set(range(110,114))|set(range(120,134))][bird.variant]
    lengths={}
    ordered=sorted(positions.items(),key=lambda x:x[1])
    for (slot,p),limit in zip(ordered,[v for _,v in ordered[1:]]+[len(lmt)],strict=True):
        base,count,frames=unpack_from('<3I',lmt,p)
        events=u32(lmt,p+52)
        assert 808<=p<limit and p%16==0 and base==p+64 and 0<count<256
        assert 1<frames<65536 and base+36*count<=events<=limit-320
        lengths[slot]=frames
        if str(slot) in info['rebuilt']:assert info['rebuilt'][str(slot)]==frames
        seen=set()
        for off in range(base,base+36*count,36):
            kind,use,flag,joint,weight,size,ptr=unpack_from('<4BfII',lmt,off)
            assert (joint,use) not in seen
            seen.add((joint,use))
            assert flag==0 and weight==1 and (joint<45 if use!=4 else joint==255)
            assert use in (0,1,2,4) and kind in ((2,6) if use==0 else (1,4))
            assert all(math.isfinite(v) for v in unpack_from('<4f',lmt,off+16))
            scale=u32(lmt,off+32)
            if kind in (1,2):
                assert ptr==size==scale==0
                continue
            assert base+36*count<=ptr<=events-size and size==frames*8
            if kind==4:
                assert scale+32==ptr and base+36*count<=scale
                assert all(math.isfinite(x) for x in unpack_from('<8f',lmt,scale))
                assert lmt[ptr+6:ptr+size:8]==b'\1'*(frames-1)+b'\0'
                assert not any(lmt[ptr+7:ptr+size:8])
            else:
                assert scale==0
                assert lmt[ptr+7:ptr+size:8]==b'\1'*(frames-1)+b'\0'
        for k in range(4):
            n,ptr=unpack_from('<II',lmt,events+72*k+64)
            assert n==1 and events+288<=ptr<=limit-8 and unpack_from('<II',lmt,ptr)==(0,frames)
    ids={m['id'] for m in moves}
    assert len(ids)==len(moves)==[27,27,44][bird.variant] and max(ids)<255
    for m in moves:
        last=lengths[m['clip']]-1
        assert m['next'] in ids and 0<m.get('end',last)<=last
        stop=m.get('end',last)
        assert 0<=m.get('interrupt',0)<stop
        if 'sustain' in m:
            lo,hi=m['sustain']
            assert 0<=lo<hi<last and not m.get('track') and 'interrupt' not in m
        for link in m.get('links',[]):assert link['to'] in ids and link['to']!=68
        if 'flight' in m:
            fly=m['flight']
            assert fly['mode']==4 and fly['velocity'][1]<0 and math.hypot(*fly['velocity'])<=96
            assert not m.get('track')
        busy=[0,0]
        for hit in sorted(m.get('hits',()),key=lambda v:v['start']):
            ch=hit['channel']
            assert ch in (0,1) and busy[ch]<=hit['start']<hit['stop']<=stop
            busy[ch]=hit['stop']
            assert hit['row'] in range(14) or bird.variant==2 and 19<=hit['row']<=27
        for marker in m.get('markers',[]):assert 0<=marker['at']<=last
    return len(positions)

def check_actor(assets, bird,m):
    ctrl=m['controller']
    assert m['id']==bird.species and m['names'][8]==bird.names[8]
    assert ctrl['initial']==1 and ctrl['slain']==68 and ctrl['reaction']==66
    assert ctrl['actions'] and ctrl['callback'] and ctrl['preserve_area'] and not ctrl['trace']
    assert ctrl['watch_joints']==ctrl['pose_joints']==[34] and not m['ailments']['allow_capture']
    assert m['texture']==dict(code=bird.icon,path=bird.key.replace('/','\\'))
    icon=(assets.paths.nx/(bird.key+'.tex')).read_bytes()
    sprites=(assets.paths.fz/'micon128.bin').read_bytes()
    offset,size=unpack_from('<II',sprites,4+bird.picture*8)
    assert icon==textures.tex(sprites[offset:offset+size],sprite=True)
    ai,hde,hts=fz_ai.read(assets.paths.fz.parent,checked,bird.source)
    source='ai-source.json' if not bird.variant else f'ai-source-{bird.source:03}.json'
    assert json.loads(json.dumps(ai))==json.loads((assets.paths.out/source).read_bytes())
    arc=members(assets, f'arc/enemy/{bird.tag}.arc')
    assert len(arc)==24 and all(bird.tag in n for n,k in arc)
    assert hde==one(arc,0x70bb64ba) and hts==one(arc,0x5653c1b0)
    assert sorted(r['slot'] for r in m['resources'])==[0,4,26,28,30,32,33,34,40,41,42,43,44,46,47,48,49,50]
    assert {r['path'] for r in m['resources']}=={n for n,k in arc if k not in (0x241f5deb,0x2749c8a8)}
    n=ctrl['attack_rows']
    assert n==u32(hde,8)==(28 if bird.variant==2 else 19) and len(hde)==16+32*n
    assert ctrl['directions']==[{'owner':0}]*n
    groups=u32(hts,8)
    assert {hde[16+32*i+25] for i in range(n)}==set(range(groups))
    for i in range(groups):
        count,offset=unpack_from('<II',hts,16+8*i)
        assert 1<=count<=4 and 16+groups*8<=offset<=len(hts)-48*count
        for k in range(count):
            joint,other,shape=unpack_from('<HHH',hts,offset+48*k)
            assert (joint<44 or joint==65535) and other==65535 and shape<=1
    textures_by_name={n:v for (n,k),v in arc.items() if k==0x241f5deb}
    mrl=one(arc,0x2749c8a8)
    refs={raw.decode() for raw in re.findall(rb'enemy[^\0]+',mrl)}
    assert refs==set(textures_by_name) and len(refs)==5 and b'em112' not in mrl
    model,skl,images,mot=assets.pack(bird.source)
    assert (model,skl)==assets.pack(74)[:2]
    for i,image in enumerate(images):
        name=rf'enemy\em174\{bird.tag}\tex\{bird.tag}_{i:02}'
        assert textures_by_name[name]==textures.tex(image)
    moves=ctrl['moves']
    hits=sum(len(m.get('hits',[])) for m in moves)
    assert hits==(41 if bird.variant==2 else 23)
    assert sum(len(m.get('markers',[])) for m in moves)==8
    nclips=check_lmt(assets, bird,one(arc,0x76820d81),moves)
    print(bird.tag,bird.names[8],nclips,'clips,',len(moves),'moves,',n,'rows,',hits,'hits')
    return sha256(icon).hexdigest(),sha256(b''.join(images)).hexdigest()

def check_map(assets):
    forest=members(assets, 'loc/arc/stage/map_com/m78.arc')
    routes=[]
    for i in range(9):
        assert (assets.paths.nx/f'arc/stage/m78d/a{i:02}.arc').is_file()
        b=forest[rf'stage\m78d\m78a{i:02}d\m78a{i:02}d-info',0x065375d5]
        start=28+28*u32(b,24)
        routes.append({b[start+4+28*j+17] for j in range(u32(b,start))})
    assert routes==[{1,6},{0,2,3,6},{1,4,8},{1,4,6,7},{2,3,5,7},{4,6,7},{0,1,3,5,7},{3,4,5,6,8},{2,7}]
    stqr=one(members(assets, 'arc/stage/m78d/m78d.arc'),0x167dbbff)
    refs={assets.paths.nx/(p.decode().replace('\\','/')+'.opus') for p in re.findall(rb'sound[^\0]{1,80}',stqr)}
    assert len(refs)==u32(stqr,8)==13 and refs==set(assets.paths.nx.rglob('*.opus'))

def check_hunt(assets, bird, quest):
    q = assets.q
    qid=bird.quest
    assert quest==dict(quest_id=qid,category='hub',star=10+bird.stars,prowler=False,group=[0,0,1],
                        unlock=dict(kind='mirror',quest_id=bird.unlock),required_species=bird.species,
                        required_map=MAP,player_start_area=0,icons=[bird.icon])
    arc=members(assets, f'loc/arc/quest/q{qid}.arc')
    ext=one(arc,q.EXT);link=one(arc,q.LINK)
    assert len(ext)==369 and u32(ext,12)==qid and (ext[16],ext[18],ext[20],ext[22])==(1,10+bird.stars,78,50)
    assert (ext[19],ext[46],ext[48])==(5,4,4)
    assert tuple(u32(ext,p) for p in (49,57,77))==bird.payout and u32(ext,61)==u32(ext,81)==0
    assert all(unpack_from('<H',ext,p)[0]==bird.species for p in (32,100))
    original=(assets.paths.gu/f'loc/arc/quest/q{bird.unlock:07}.arc').read_bytes()
    ref,=(fn() for _,k,_,__,fn in q.members(original) if k==q.EXT)
    assert ref[105:108]==ext[105:108] and ref[18:20]==ext[18:20]
    boss=arc[rf'quest\boss\setEmMain\b_m78{bird.tag}',q.BOSS_SET]
    assert len(boss)==32 and u32(boss,12)==7 and unpack_from('<3f',boss,20)==(-1738,0,-38)
    assert abs(unpack_from('<f',boss,16)[0]-44.1)<.001
    assert len(link)==308
    for p in range(8,len(link),20):
        kind,key=unpack_from('<I16s',link,p)
        key=key.rstrip(b'\0').decode()
        assert (kind,'questPlus_0000' if key=='0000' else key) in {(k,PureWindowsPath(n).name) for n,k in arc}
    langs=set()
    for (n,k),data in arc.items():
        path=PureWindowsPath(n)
        if k==q.MESSAGE:
            lang=path.parts[0]
            assert lang not in langs and f'{qid}_{lang}\0'.encode() in ext
            langs.add(lang)
            _,strings=q.quest_messages(data)
            title,objective,*description=bird.titles[lang]
            assert (strings[0],strings[4],strings[2])==(title,objective,description[0] if description else objective)
        if k in (q.EXT,q.LINK,q.MESSAGE):
            suffix={q.EXT:'.ext',q.LINK:'.qdl',q.MESSAGE:'.gmd'}[k]
            assert data==(assets.paths.nx/path.with_suffix(suffix).as_posix()).read_bytes()
    assert langs==set('chS chT eng fre ger ita spa'.split())
    assert one(arc,q.SUPPLY)[72:88]==bytes.fromhex('b3060100')*4
    rewards=arc[rf'quest\rem\rem_7{qid%100000:05}',0x5b3c302d]
    assert [unpack_from('<HBB',rewards,p) for p in (24,28,32)]==[(457,1,40),(408,2,35),(450,1,25)]

def check_voice(assets):
    pcm=(assets.paths.mod/'voice.pcm').read_bytes()
    assert 0<len(pcm)<=8*1024**2
    audit=json.loads((assets.paths.out/'voice-source.json').read_bytes())
    ranges=set()
    for b,row in zip(BIRDS,audit,strict=True):
        name,digest,indices=voices.BANKS[b.source]
        assert (name,digest,b.species)==(row['source'],row['digest'],row['form'])
        ogg,slices=voices.source(assets, b)
        backend,clips=voices.decode(ogg,slices)
        for d,(src,n),idx,cue,clip in zip(row['cues'],slices,indices,voices.CUES,clips,strict=True):
            assert (d['count'],d['source_bytes'],d['index'],d['cue'])==(n,src,idx,cue)
            a=2*d['first'];end=a+2*n
            assert 0<=a<end<=len(pcm) and sha256(pcm[a:end]).hexdigest()==d['sha256']
            if backend==row['backend']:assert pcm[a:end]==clip
            ranges.add((a,end))
    prev=0
    for a,end in sorted(ranges):
        assert a==prev
        prev=end
    assert prev==len(pcm)

def verify(assets):
    cfg=ConfigParser()
    cfg.read(assets.paths.mod/'mod.ini',encoding='utf-8')
    assert (cfg['mod']['id'],cfg['mod']['version'],cfg['mod']['kind'])==(OWNER,VERSION,'wasm')
    blob=(assets.paths.out/'content.json').read_bytes()
    wasm=(assets.paths.mod/'mod.wasm').read_bytes()
    assert (assets.paths.mod/'content.json').read_bytes()==blob and len(blob)<1<<20 and wasm.count(blob)==1
    assert sha256(wasm).hexdigest()==json.loads((assets.paths.out/'toolchain.json').read_bytes())['wasm_sha256']
    data=json.loads(blob)
    area,=data['maps']
    assert area['id']==78 and area['areas']==9
    assert [(b.source,b.species,b.quest,b.icon) for b in BIRDS]==[(74,174,11974001,19774),(78,430,11974002,19778),(82,686,11974003,19782)]
    records, _ = pub.catalog()
    active = pub.active_birds(records)
    icons=set();skins=set()
    for bird,monster,quest in zip(active,data['monsters'],data['quests'],strict=True):
        icon,skin=check_actor(assets, bird,monster);icons.add(icon);skins.add(skin)
        check_hunt(assets, bird,quest)
    assert len(icons)==len(skins)==len(active)
    check_map(assets)
    check_voice(assets)
    paths=[p.relative_to(assets.paths.nx).as_posix().casefold() for p in assets.paths.nx.rglob('*') if p.is_file()]
    assert len(paths) == len(set(paths)) == len(records[OWNER]['paths']) + 12*len(active)
    pub.check(assets.paths)
    print(f'PASS: {len(active)} forms, {7*len(active)} quest texts, 9 areas, 13 sound references, 15 cues, {len(paths)} paths')


if __name__ == '__main__':
    verify(Assets(arguments(__doc__)))
