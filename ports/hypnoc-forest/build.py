"""Build one Relink WASM module for the remaining Great Forest hunts."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
import json
import os
import shutil
import subprocess

from assets import Assets, u32
from birds import BIRDS, MAP, OWNER, ROOT, VERSION, checked, translated
from inputs import arguments
import fz_ai
import pub
import voices


def controller(bird,ai,hde,lmt):
    extra=ai['extra']
    base={1,31,60,66,68,70,76,96,*ai['turn'][2:]}
    nodes={k:(k,68 if k==68 else 1) for k in base}
    def chain(ids,clips):
        for move,clip,nxt in zip(ids,clips,[*ids[1:],1],strict=True):
            assert nodes.setdefault(move,(clip,nxt))==(clip,nxt)
    for macro in ai['macros']: chain(macro['ids'],macro['clips'])
    if extra: chain(extra['follow'],extra['follow'])
    rows={r:i for i,r in enumerate(ai['rows'])}
    rows.update({r:19+i for i,r in enumerate(ai['extra_rows'])})
    moves=[]
    for mid,(clip,nxt) in sorted(nodes.items()):
        pos=u32(lmt,8+4*clip)
        assert pos and pos+12<=len(lmt)
        frames=u32(lmt,pos+8)
        m=dict(id=mid,clip=clip,next=nxt)
        if mid==1 or mid in ai['turn'][2:]: m['interrupt']=2
        if clip in (31,70,76,96): m['sustain']=[12,frames-16]
        if clip in (17,19,36,41,51,57,102,103,105,106,108,109,110,111,112,113,123,124,125,128,129):
            m['track']=True
        if clip==108: m['end']=int(ai['end108'])
        if clip==11:
            duration=round(2/ai['descent'])
            m.update(end=duration,flight=dict(mode=4,velocity=[0,-ai['tracks'][18][-1][1]/duration,0]))
        if clip==40: m['interrupt']=64
        if clip==52: m['interrupt']=102
        if clip==103: m['markers']=[dict(at=ai['field_at'],bit=3)]
        if extra:
            if mid==120: m['turn']=2.5
            if mid==121: m.update(interrupt=1,flight=dict(mode=4,velocity=[0,-75,0]))
            if mid==122: m['interrupt']=extra['land_branch']
            if mid==124:
                m['links']=[dict(to=extra['dance_follow'],max=extra['follow_distance'])]
            if mid==126: m['turn']=3.1
            if mid in (212,213): m['end']=int(extra['side_ends'][mid-212])
            if mid==220: m.update(end=extra['wait']['frames'],interrupt=1)
        for frame,src in ai['hits'].get(clip,[]):
            row=rows[src]
            length=unpack_from('<H',hde,18+row*32)[0]
            stop=min(m.get('end',frames-1),frame+length)
            assert frame<stop
            hits=m.setdefault('hits',[])
            busy={h['channel'] for h in hits if h['stop']>frame}
            channel=next(c for c in range(2) if c not in busy)
            hits.append(dict(row=row,start=frame,stop=stop,channel=channel))
        for bit,(frame,*_) in enumerate(ai['shots'].get(clip,[])):
            assert frame<frames-1
            m.setdefault('markers',[]).append(dict(at=frame,bit=bit))
        moves.append(m)
    assert sum(len(m.get('hits',[])) for m in moves)==(41 if extra else 23)
    count=u32(hde,8)
    assert count==len(rows)+5
    atk,defense,rage=bird.rates
    return dict(initial=1,slain=68,reaction=66,callback=True,actions=True,pose_joints=[34],watch_joints=[34],
                preserve_area=True,trace=False,attack_rows=count,directions=[{'owner':0}]*count,
                encounter=dict(attack=atk,defense=defense,enraged_attack=rage),moves=moves)

def title(bird,resources,control):
    return dict(id=bird.species,actor='common',name=bird.names[1],names=bird.names,
                resources=resources,texture=dict(code=bird.icon,path=bird.key.replace('/','\\')),alerts_hunters=True,
                ailments=dict(allow_capture=False,base_thresholds=True),controller=control,
                note=dict(family=4,danger=4+bird.variant,capturable=False,after_hunt=True,description=bird.about,tips=bird.tips))

def header(blob,programs,sounds,nsamples,mask):
    def table(v):
        return json.dumps(v,allow_nan=False,separators=(',',':')).replace('[','{').replace(']','}')
    def choices(ai):
        return [[[k for k,n in row for _ in range(n)] for row in ai['weights'][state]] for state in ('calm','angry')]
    def attacks(ai):
        return [[m['ids'][0],int(len(m['steps'])==2)] for m in ai['macros']]
    ai,blue,silver=programs
    for key in ('aim','turn','tracks','shots','rows','radii','durations','gravity','midpoint'):
        assert ai[key]==blue[key]==silver[key]
    assert ai['pursuit']==blue['pursuit']==silver['pursuit'][:len(ai['pursuit'])]
    assert attacks(ai)==attacks(blue)==attacks(silver)[:12]
    extra=silver['extra']
    rounds=[[clip,bit,kind-25,yaw,pitch] for clip,shots in ai['shots'].items()
            for bit,(_,kind,yaw,pitch) in enumerate(shots)]
    tracks=''.join(f'static const float path{k}[][3]={table(v)};\n' for k,v in ai['tracks'].items())
    return f'''static const char content[] = {json.dumps(blob,ensure_ascii=False)};
static const unsigned char choices[3][2][5][32]={table([choices(p) for p in programs])};
static const unsigned char attacks[21][2]={table(attacks(silver))};
static const float dive_gravity={ai['gravity']/4};
static const float limits[3][4]={table([p['thresholds'] for p in programs])};
static const unsigned turn[5]={table(ai['turn'])};
static const int aim[11][2]={table(ai['aim'])};
static const int rounds[][5]={table(rounds)};
enum {{ SHOT_ROW={len(ai['rows'])}, FIELD_ROW=SHOT_ROW+2, SAMPLES={nsamples}, ACTIVE_FORMS={mask} }};
static const float midpoint={ai['midpoint']};
static const float duration[3]={table(ai['durations'])};
static const float radius[5]={table(ai['radii'])};
static const float pursuit[][5]={table(silver['pursuit'])};
static const unsigned dodge[3]={table(extra['wait']['branches'])};
static const float dodge_range={extra['wait']['radius']};
static const float follow_range={extra['follow_distance']};
static const float leap_limit={extra['target_limit']};
static const float lift_at={extra['takeoff']};
static const float follow_at={extra['land_branch']};
{tracks}
static const unsigned sounds[3][5][2]={table(sounds)};
'''

def compile_guest(paths):
    CLANG, OUT, MOD = paths.cc, paths.out, paths.mod
    version=subprocess.check_output([CLANG,'--version'],text=True).splitlines()[0]
    flags=['--target=wasm32','-std=c17','-Oz','-ffreestanding','-nostdlib','-Wall','-Wextra','-Werror']
    command=[CLANG,*flags,'-I',paths.sdk/'sdk/runtime-mod/wasm','-I',paths.sdk/'runtime','-I',OUT,ROOT/'main.c']
    wasm=MOD/'mod.wasm'
    native=shutil.which('wasm-ld') or Path(CLANG).with_name('wasm-ld.exe' if os.name=='nt' else 'wasm-ld').is_file()
    if native:
        linker='wasm-ld'
        subprocess.run([*command,'-Wl,--no-entry,--export-memory,--strip-all','-o',wasm],check=True)
    else:
        import link_wasm
        linker='link_wasm.py'
        obj=OUT/'main.o'
        subprocess.run([*command,'-c','-o',obj],check=True)
        link_wasm.link(obj,wasm)
    result=dict(compiler=version,linker=linker,flags=flags,wasm_sha256=sha256(wasm.read_bytes()).hexdigest())
    (OUT/'toolchain.json').write_bytes(json.dumps(result,indent=2).encode())
    print('WASM:',version,linker,wasm.stat().st_size,'bytes',flush=True)

def build(paths):
    records, table = pub.catalog()
    assets = Assets(paths)
    paths.nx.mkdir(parents=True)
    forest = assets.forest()
    if sorted(forest) != sorted(records[OWNER]['paths']):
        raise ValueError('The map assets differ from the registered Great Forest paths')
    # Reference only. The installable menu always comes from tools/build_menu.py.
    (paths.out / 'hunts.tsv').write_bytes(table.encode('utf-8'))
    monsters,quests,programs=[],[],[]
    mask = pub.active_mask(records)
    for b in BIRDS:
        # All three programs feed shared tables indexed by the original variant.
        ai,hde,hts=fz_ai.read(paths.fz.parent,checked,b.source)
        programs.append(ai)
        if not mask & (1 << b.variant):
            continue
        print('Building',b.tag,b.names[8],flush=True)
        name='ai-source.json' if not b.variant else f'ai-source-{b.source:03}.json'
        (paths.out/name).write_bytes(json.dumps(ai,ensure_ascii=False,indent=2).encode())
        resources,lmt=assets.monster(b,hde,hts)
        assets.icon(b)
        monsters.append(title(b,resources,controller(b,ai,hde,lmt)))
        quests.append(assets.quest(b))
    area=dict(id=MAP,areas=9,name='Great Forest',names=translated('樹海','Great Forest','樹海','树海'))
    blob=json.dumps(dict(monsters=monsters,maps=[area],quests=quests),ensure_ascii=False,allow_nan=False,separators=(',',':'))
    for target in (paths.out,paths.mod): (target/'content.json').write_bytes(blob.encode())
    sounds,count=voices.generate(assets)
    (paths.out/'hunt.h').write_bytes(header(blob,programs,sounds,count,mask).encode())
    label = '树海眠鸟三种 · Hypnocatrice Trio' if mask == 7 else '树海眠鸟 · Hypnocatrice'
    ini = (f'[mod]\nid = {OWNER}\nname = {label}\n'
           f'version = {VERSION}\nkind = wasm\napi = 1\ngame = 1.4.0\nwasm = mod.wasm\n')
    (paths.mod / 'mod.ini').write_bytes(ini.replace('\n', '\r\n').encode('utf-8'))
    compile_guest(paths)
    assert blob.encode() in (paths.mod / 'mod.wasm').read_bytes()
    pub.check(paths)


def main():
    paths = arguments(__doc__, build=True)
    paths.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=paths.out.parent, prefix='.hypnoc-') as temp:
        staging = Path(temp) / 'output'
        build(replace(paths, out=staging))
        if os.path.lexists(paths.out):
            raise FileExistsError(paths.out)
        staging.rename(paths.out)
    print('Built', paths.mod, VERSION)


if __name__ == '__main__':
    main()
