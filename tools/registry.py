#!/usr/bin/env python3
"""Coordinate one species reservation per folder. Python 3.10+."""
import argparse
import configparser
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

from map_port import read_arc, BOSS, BOSS_DIR, EXT, QDL

MENU = (0x3bb318, 0x783074, 0x7838c0, 0x616164, 0x616574, 0x784b6c, 0x54b994)
ROOT = Path(__file__).resolve().parents[1]
# GU 1.4.0 large monsters already mapped by the game. Templates may reuse these IDs.
RETAIL = frozenset({
    1,2,3,4,5,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,27,30,32,
    33,34,36,37,38,42,43,44,45,46,47,49,50,55,56,57,58,60,61,62,63,65,66,67,
    68,69,70,71,72,76,77,79,80,81,82,83,84,85,86,87,88,269,513,514,525,1025,
    1026,1031,1042,1043,1044,1056,1061,1069,1081,1084,1085,1090,1103,1104,
    1105,1106,1107,1303,1323,1343,1351,
})
HEADER = '# owner\tquest_id\tspecies\tcollection\tstars\tmap_id\n'
FIELDS = 'module name source maintainer state era species icon quests items maps ranks paths hooks'
CHARS = re.compile(r'[a-z0-9][a-z0-9_.-]{0,47}')
ERAS = {'modern':'mh.modern', 'legacy':'mh.legacy', 'spinoff':'mh.legacy'}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def fields(obj, names):
    expected = set(names.split())
    require(isinstance(obj, dict), 'expected an object')
    require(obj.keys() == expected, f'unexpected/missing keys: {sorted(obj.keys() ^ expected)}')


def integer(n, low, high):
    require(type(n) is int and low <= n <= high, f'{n!r} outside {low}..{high}')
    return n


def clean_name(s):
    require(isinstance(s,str) and CHARS.fullmatch(s) and not s.endswith('.')
            and s not in {'shared','hunt-collections'}
            and not re.fullmatch(r'(con|nul|prn|aux|com[1-9]|lpt[1-9])(\..*)?',s),
            f'invalid or reserved module ID {s!r}')
    return s


def pathkey(s):
    require(isinstance(s,str) and len(s) <= 180 and
            all(re.fullmatch(r'[a-zA-Z0-9_-][a-zA-Z0-9_.-]*', t) and not t.endswith('.')
                for t in s.split('/')), f'expected a relative resource path: {s!r}')
    return s.lower()


def distinct(pairs):
    obj = {}
    for k,v in pairs:
        require(k not in obj, f'duplicate JSON key {k}')
        obj[k] = v
    return obj


def parse(text):
    return json.loads(text, object_pairs_hook=distinct)


def load(root=ROOT):
    data = {}
    for folder in sorted((root/'ports').iterdir()):
        if not folder.is_dir():
            continue
        path = folder/'port.json'
        require(not folder.is_symlink() and not path.is_symlink() and path.is_file(),
                f'{folder.name}: expected ports/<module>/port.json')
        data[folder.name] = parse(path.read_text('utf-8-sig'))
    return data


def validate(data):
    require(data, 'empty registry')
    owners, hooks, routes, maps = {}, {n:{'hunt-collections':False} for n in MENU}, [], {}
    def take(kind, key):
        old = owners.get((kind,key))
        require(old is None, f'{kind} {key} already claimed by {old}')
        owners[kind,key] = mid
    for mid,p in data.items():
        try:
            fields(p, FIELDS + (' runtime_module' if 'runtime_module' in p else ''))
            runtime = p.get('runtime_module', mid)
            if 'runtime_module' in p:
                parent = data.get(clean_name(runtime))
                require(parent and 'runtime_module' not in parent and
                        parent['maintainer']==p['maintainer'] and parent['state']==p['state'],
                        'runtime_module must name a direct owner with the same maintainer and state')
            require(clean_name(mid) == p['module'], 'module must match the folder')
            for name in ('name','source','maintainer'):
                s = p[name]
                require(isinstance(s,str) and s.strip() and s.isprintable(), f'invalid {name}')
            require(p['state'] in ('reserved','active','retired'), 'state')
            require(p['era'] in ERAS, 'era')
            for name in ('quests','items','maps','ranks','paths','hooks'):
                require(isinstance(p[name],list), f'expected list for {name}')
            sid = integer(p['species'],1,4095)
            require(sid % 256 and sid not in RETAIL, f'unavailable species {sid}')
            take('species',sid)
            take('path',f'arc/enemy/em{sid%256:03}_{sid//256:02}.arc')
            fields(p['icon'], 'code path')
            take('icon', integer(p['icon']['code'],197,2**32-1))
            icon = pathkey(p['icon']['path'])
            require(len(icon)<=63 and '.' not in icon,'icon path must be an extensionless resource key')
            take('path',icon+'.tex')
            for path in p['paths']:
                take('path', pathkey(path))
            for item in p['items']:
                take('item',integer(item,2991,65534))
            for rank in p['ranks']:
                take('part/capture', (sid,integer(rank,0,4)))
            for custom in p['maps']:
                take('custom-map',integer(custom,28,99))
                maps[custom]=p['state']
            for hook in p['hooks']:
                fields(hook, 'offset mode scope')
                require(re.fullmatch(r'0x[0-9a-f]{1,8}', hook['offset']), 'invalid hook offset')
                offset = int(hook['offset'],16)
                require(offset and offset%4 == 0 and hook['mode'] in ('before','after','exclusive')
                        and hook['scope'] in ('species','global'), 'invalid hook')
                shared = hook['mode'] != 'exclusive' and hook['scope'] == 'species'
                prior = hooks.setdefault(offset, {})
                require(mid not in prior and (not prior or shared and all(prior.values())),
                        f'hook {offset:#x} conflicts with {list(prior)}')
                prior[mid] = shared
            require(p['quests'], 'at least one quest reservation required')
            for q in p['quests']:
                fields(q,'id map stars rem order' + (' template' if 'template' in q else ''))
                qid = integer(q['id'],10_000_000,99_999_999)
                take('quest',qid)
                for slot in (7,8,9):
                    take('reward',slot*100000+integer(q['rem'],0,99999))
                for key in (f'loc/arc/quest/q{qid}.arc', f'loc/quest/questdata/questdata_{qid}.ext',
                            f'loc/quest/questlink/questlink_{qid}.qdl'):
                    take('path',key)
                for lang in ('chs','cht','eng','fre','ger','ita','spa'):
                    take('path',f'{lang}/quest/questdata/questdata_{qid}_{lang}.gmd')
                m = integer(q['map'],1,199)
                require(m!=100,'invalid map 100')
                if 'template' in q:
                    integer(q['template'],1,9_999_999)
                    require(1<=m%100<=27, 'template must point to a native map')
                star = integer(q['stars'],1,8)
                sort = integer(q['order'],0,99_999_999)
                if p['state'] == 'active':
                    routes.append((sort,qid,runtime,sid,ERAS[p['era']],star,m))
        except (KeyError, ValueError, TypeError) as e:
            raise ValueError(f'{mid}: {e}') from e
    for mid,p in data.items():
        for q in p['quests']:
            base = q['map']%100
            if base >= 28:
                require(base in maps and (p['state']!='active' or maps[base]=='active'),
                        f'{mid}: missing provider for map {base}')
    # This registry uses a private resource row for every active port.
    require(sum(p['state']=='active' for p in data.values())<=118, 'more than 118 active monster rows')
    require(len(routes)<=256,'more than 256 active quests')
    text = HEADER + ''.join(f'{mid}\t{qid}\t{sid}\t{era}\t{star}\t{m}\n'
                             for _,qid,mid,sid,era,star,m in sorted(routes))
    require(len(text.encode())<=32768, 'registry exceeds menu size')
    return text,owners,hooks

def check_base(ref, data, claims):
    """Changing a map is OK. Reusing another port's IDs or deleting old claims is not."""
    def git(*args):
        return subprocess.check_output(['git','-C',str(ROOT),*args],encoding='utf8')
    sha = git('rev-parse','--verify','--end-of-options',ref+'^{commit}').strip()
    old = {}
    for path in git('ls-tree','-r','--name-only',sha,'--','ports/').splitlines():
        if re.fullmatch(r'ports/[^/]+/port\.json',path):
            old[path.split('/')[1]]=parse(git('show',sha+':'+path))
    if old:
        for key, module in validate(old)[1].items():
            require(claims.get(key)==module, f'{key} belongs to {module}. Retire instead of recycling.')
        for mid,p in old.items():
            require(data[mid]['species']==p['species'],f'{mid}: species changed')
            if p['state']=='active':
                require(data[mid].get('runtime_module',mid)==p.get('runtime_module',mid),
                        f'{mid}: active runtime_module changed')


def check_mods(root, data):
    """Optional local audit. Reads unpacked build inputs only, never ZIPs."""
    require(root.is_dir(),'expected a runtime_mods directory')
    table, claims, _ = validate(data)
    runtime = {mid:p.get('runtime_module',mid) for mid,p in data.items()}
    paths, seen, providers = {}, set(), set()
    for folder in sorted(root.iterdir()):
        if not (folder/'mod.ini').is_file():
            continue
        mod = folder.name
        rom=folder/'romfs/nativeNX'
        for f in rom.rglob('*'):
            if f.is_file():
                key=f.relative_to(rom).as_posix().casefold()
                owner=claims.get(('path',key))
                require(runtime.get(owner)==mod or (owner is None and mod not in data),
                        f'{mod}: {key} owned by {owner or "no port (add to paths)"}')
                require(key not in paths,f'{mod} and {paths.get(key)} overlay {key}')
                paths[key]=mod
        if mod=='hunt-collections':
            actual = (folder/'hunts.tsv').read_text('utf-8-sig')
            require(actual==table,'hunt-collections: stale table, regenerate from main')
            continue
        file=folder/'content.json'
        if mod not in data:
            require(not file.exists() or not parse(file.read_text('utf-8-sig')).get('monsters'),
                    f'{mod}: unregistered monster module')
            continue
        require(runtime[mod]==mod,f'{mod}: install under {runtime[mod]}')
        members = [data[mid] for mid,owner in runtime.items() if owner==mod]
        ini=configparser.ConfigParser(interpolation=None)
        ini.read(folder/'mod.ini',encoding='utf-8-sig')
        require(ini['mod']['id']==mod and data[mod]['state']!='retired',f'{mod}: module ID or state')
        d=parse(file.read_text('utf-8-sig'))
        monsters = d['monsters']
        require(sorted(m['id'] for m in monsters)==sorted(p['species'] for p in members),
                f'{mod}: species mismatch')
        for key in ('items','maps'):
            require(sorted(i['id'] for i in d.get(key,[]))==sorted(i for p in members for i in p[key]),
                    f'{mod}: {key} mismatch')
        ranks = [(r['species'],r['rank']) for r in d.get('rewards',[])]
        for m in monsters:
            sid=m['id']
            icon=data[claims['species',sid]]['icon']
            require(('icon_texture' in m) != ('texture' in m), f'{mod}: expected one icon for {sid}')
            tex=m.get('texture',m.get('icon_texture'))
            require(tex['code']==icon['code'] and pathkey(tex['path'].replace('\\','/'))==pathkey(icon['path']),
                    f'{mod}: icon mismatch for {sid}')
            if 'rewards' in m.get('controller',{}):
                ranks.extend((sid,i) for i in range(5))
        require(sorted(ranks)==sorted((p['species'],r) for p in members for r in p['ranks']),
                f'{mod}: capture/break ranks {ranks}')
        qs=d['quests']
        records=[rec for p in members for rec in p['quests']]
        require(sorted(q['quest_id'] for q in qs)==sorted(q['id'] for q in records),f'{mod}: quests')
        for (kind,key),owner in claims.items():
            if kind=='path' and runtime[owner]==mod:
                require(paths.get(key)==mod, f'{mod}: missing {key}')
        for rec in records:
            qid, raw = rec['id'],rec['map']
            p=data[claims['quest',qid]]
            sid=p['species']
            q,=(v for v in qs if v['quest_id']==qid)
            require(q['category']=='hub' and q['required_species']==sid and 'pub_menu' not in q and
                    q['star'] in (*range(1,8),*range(11,15)) and p['icon']['code'] in q['icons'],
                    f'{mod}: invalid Hub manifest {qid}')
            base=raw%100
            require(q.get('required_map')==(base if base>=28 else None),f'{mod}: required_map {qid}')
            quest=rom/'loc/quest'
            ext=(quest/f'questData/questData_{qid}.ext').read_bytes()
            require(len(ext)==369 and struct.unpack_from('<I',ext,12)[0]==qid and ext[20]==raw and
                    all(struct.unpack_from('<H',ext,i)[0]==sid for i in (32,100)),f'{mod}: EXT {qid}')
            qdl=(quest/f'questLink/questLink_{qid}.qdl').read_bytes()
            names=[qdl[i:i+16].split(b'\0')[0] for i in range(12,len(qdl)-15,20)]
            spawn=f'b_m{base:02}em{sid%256:03}_{sid//256:02}'.encode()
            require(len(qdl)==308 and names[0]==spawn and names[13]==f'supp_{qid}'.encode(),f'{mod}: expected {spawn} on {qid}')
            for group in (7,8,9):
                require(f"rem_{group}{rec['rem']:05}".encode()==names[group+1],f'{mod}: rem group {group}')
            arc=read_arc(rom/f'loc/arc/quest/q{qid}.arc')
            require(arc.get((f'loc\\quest\\questData\\questData_{qid}',EXT))==ext and
                    arc.get((f'loc\\quest\\questLink\\questLink_{qid}',QDL))==qdl and
                    (BOSS_DIR+spawn.decode('ascii'),BOSS) in arc, f'{mod}: inconsistent quest ARC {qid}')
        for p in members:
            providers.update(p['maps'])
            seen.add(p['module'])
    require(seen,'no registered ports in runtime_mods')
    for mod in seen:
        for q in data[mod]['quests']:
            base=q['map']%100
            require(base<28 or base in providers, f'{mod}: install provider of map {base}')
    print('Checked local build:',', '.join(sorted(seen)))


def reserve(a, data):
    mid=clean_name(a.module)
    sid=a.species
    qid=a.quest if a.quest is not None else 12000000+sid
    p=dict(module=mid,name=a.name,source=a.source,maintainer=a.maintainer,
           state='reserved',era=a.era,species=sid,icon=dict(code=qid,path='gui/icon/'+mid.replace('-','_').replace('.','_')),
           quests=[dict(id=qid,map=a.map,stars=a.stars,rem=91000+sid,order=qid)],
           items=[],maps=[],ranks=[],paths=[],hooks=[])
    require(mid not in data,f'{mid} already exists')
    validate({**data,mid:p})
    path=ROOT/'ports'/mid/'port.json'
    path.parent.mkdir()
    with path.open('x',encoding='utf8',newline='\n') as f:
        json.dump(p,f,indent=2,ensure_ascii=False)
        f.write('\n')
    print('Review and submit the reservation:',path.relative_to(ROOT))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='action',required=True)
    check=sub.add_parser('check')
    check.add_argument('--mods',type=Path,help='a local runtime_mods build directory')
    check.add_argument('--base',help='also preserve existing reservations, e.g. origin/main')
    gen=sub.add_parser('render')
    gen.add_argument('--out',required=True,type=Path)
    sub.add_parser('list')
    new=sub.add_parser('reserve')
    for k in ('module','name','source','maintainer'):
        new.add_argument('--'+k,required=True)
    new.add_argument('--era',choices=ERAS,required=True)
    new.add_argument('--species',type=int,required=True)
    new.add_argument('--map',type=int,required=True)
    new.add_argument('--stars',type=int,default=3)
    new.add_argument('--quest',type=int)
    a=cli.parse_args()
    data=load()
    table,claims,hooks=validate(data)
    if a.action=='list':
        for k,p in data.items():
            for q in p['quests']:
                print(k,p['state'],p['maintainer'],p['species'],q['id'],ERAS[p['era']],q['map'],q['rem'],sep='\t')
    elif a.action=='reserve':
        reserve(a,data)
    elif a.action=='render':
        require(table!=HEADER,'no active hunts')
        with a.out.open('x',encoding='utf8',newline='\n') as stream:
            stream.write(table)
    else:
        if a.base:
            check_base(a.base,data,claims)
        if a.mods:
            check_mods(a.mods,data)
        for off,group in hooks.items():
            if len(group)>1:
                print(f'Mix-test shared hook {off:#x}:', ', '.join(group))
        print(f'OK: {len(data)} modules, {len(table.splitlines())-1} active hunts')


if __name__=='__main__':
    try:
        main()
    except (ValueError, AttributeError, KeyError, OSError, TypeError, configparser.Error, struct.error, subprocess.CalledProcessError) as exc:
        sys.exit(f'Registry error: {exc}')
