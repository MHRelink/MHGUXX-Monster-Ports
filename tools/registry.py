#!/usr/bin/env python3
"""Reserve monster ports and weapon modules for Relink. Python 3.10+."""
import argparse
import configparser
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

from registry_fields import clean_name, fields, integer, parse, pathkey, require
import weapon_registry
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
ERAS = {'modern':'mh.modern', 'legacy':'mh.legacy', 'spinoff':'mh.legacy'}


CATALOGS = (('ports', 'port.json'), ('weapons', 'weapon.json'))


def is_weapon(p):
    return 'weapons' in p


def add_record(data, mid, record, folder):
    require(isinstance(record, dict) and is_weapon(record) == (folder == 'weapons'),
            f'{mid}: unexpected record in {folder}')
    require(mid not in data, f'duplicate module ID {mid}')
    data[mid] = record


def load(root=None):
    data = {}
    for folder, filename in CATALOGS:
        parent = (root or ROOT) / folder
        if not parent.exists() and folder == 'weapons':
            continue
        require(parent.is_dir() and not parent.is_symlink(), f'expected {folder}/')
        for directory in sorted(parent.iterdir()):
            if not directory.is_dir():
                continue
            path = directory / filename
            require(not directory.is_symlink() and not path.is_symlink() and path.is_file(),
                    f'{directory.name}: expected {folder}/<module>/{filename}')
            add_record(data, directory.name, parse(path.read_text('utf-8-sig')), folder)
    return data


def runtime_id(p):
    return p.get('runtime_module', p['module'])


def installed_members(data, mod):
    return [p for p in data.values() if runtime_id(p) == mod and p['state'] != 'retired']


def validate(data, *, historical=False):
    require(data, 'empty registry')
    owners, hooks, routes, maps = {}, {n:{'hunt-collections':False} for n in MENU}, [], {}
    states = {}
    def take(kind, key):
        old = owners.get((kind,key))
        require(old is None, f'{kind} {key} already claimed by {old}')
        owners[kind,key] = mid
    for mid,p in data.items():
        try:
            weapon = is_weapon(p)
            if weapon:
                fields(p, weapon_registry.FIELDS)
            else:
                fields(p, FIELDS + (' runtime_module' if 'runtime_module' in p else '')
                       + (' retired_items' if 'retired_items' in p else ''))
            runtime = runtime_id(p)
            if 'runtime_module' in p:
                parent = data.get(clean_name(runtime))
                require(parent and not is_weapon(parent) and 'runtime_module' not in parent and
                        parent['maintainer'] == p['maintainer'],
                        'runtime_module must name a direct monster owner with the same maintainer')
            # Retirement detaches one species, never its claims or its runtime ID.
            if p['state'] != 'retired':
                require(states.setdefault(runtime, p['state']) == p['state'],
                        'runtime_module members must agree on active/reserved status')
            require(clean_name(mid) == p['module'], 'module must match the folder')
            for name in ('name','source','maintainer'):
                s = p[name]
                require(isinstance(s,str) and s.strip() and s.isprintable(), f'invalid {name}')
            require(p['state'] in ('reserved','active','retired'), 'state')
            for name in ('items','paths','hooks'):
                require(isinstance(p[name],list), f'expected list for {name}')
            for path in p['paths']:
                take('path', pathkey(path))
            retired = p.get('retired_items', [])
            require(isinstance(retired, list), 'expected list for retired_items')
            for item in p['items'] + retired:
                take('item',integer(item,2991,65534))
            for hook in p['hooks']:
                fields(hook, 'offset mode scope' + (' size' if 'size' in hook else ''))
                require(re.fullmatch(r'0x[0-9a-f]{1,8}', hook['offset']), 'invalid hook offset')
                offset = int(hook['offset'],16)
                require(offset and offset%4 == 0 and hook['mode'] in ('before','after','exclusive')
                        and hook['scope'] in ('weapon' if weapon else 'species','global'), 'invalid hook')
                shared = hook['mode'] != 'exclusive' and hook['scope'] == 'species'
                size = hook.get('size',4)
                require(type(size) is int and 4 <= size <= 4096 and size % 4 == 0
                        and offset+size <= 2**32 and
                        (size == 4 or hook['mode']=='exclusive'), 'invalid hook size')
                # Extended patches also consume the words after their entry point.
                for address in range(offset,offset+size,4):
                    prior = hooks.setdefault(address, {})
                    require(mid not in prior and (not prior or shared and all(prior.values())),
                            f'hook {address:#x} conflicts with {list(prior)}')
                    prior[mid] = shared
            if weapon:
                weapon_registry.describe(p, take)
                continue
            require(p['era'] in ERAS, 'era')
            for name in ('quests','maps','ranks'):
                require(isinstance(p[name],list), f'expected list for {name}')
            sid = integer(p['species'],1,4095)
            require(sid % 256 and sid not in RETAIL, f'unavailable species {sid}')
            take('species',sid)
            take('path',f'arc/enemy/em{sid%256:03}_{sid//256:02}.arc')
            fields(p['icon'], 'code path')
            take('icon', integer(p['icon']['code'],197,2**32-1))
            icon = pathkey(p['icon']['path'])
            require(len(icon)<=63 and '.' not in icon,'icon path must be an extensionless resource key')
            if not historical and icon.startswith('gui/'):
                prefix = 'GUI/icon/' if icon.startswith('gui/icon/') else 'GUI/'
                require(p['icon']['path'].startswith(prefix), f'monster icon path must start with {prefix}')
            take('path',icon+'.tex')
            for rank in p['ranks']:
                take('part/capture', (sid,integer(rank,0,4)))
            for custom in p['maps']:
                take('custom-map',integer(custom,28,99))
                maps[custom] = runtime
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
    weapon_registry.check_dependencies(data, owners)
    for mid,p in data.items():
        for q in p.get('quests', []):
            base = q['map']%100
            if base >= 28:
                require(base in maps and (p['state']!='active' or states.get(maps[base])=='active'),
                        f'{mid}: missing provider for map {base}')
    # This registry uses a private resource row for every active port.
    require(sum(p['state']=='active' and not is_weapon(p) for p in data.values())<=118, 'more than 118 active monster rows')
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
    for path in git('ls-tree','-r','--name-only',sha,'--','ports/', 'weapons/').splitlines():
        parts = path.split('/')
        if len(parts) == 3 and (parts[0], parts[2]) in CATALOGS:
            add_record(old, parts[1], parse(git('show',sha+':'+path)), parts[0])
    if not old:
        return
    # Old revisions used gui/. Compare their case-insensitive claims without
    # imposing the new runtime spelling on the base revision.
    for key, module in validate(old, historical=True)[1].items():
        require(claims.get(key)==module, f'{key} belongs to {module}. Retire instead of recycling.')
    for mid,p in old.items():
        require(mid in data and is_weapon(data[mid]) == is_weapon(p), f'{mid}: missing or changed module')
        if is_weapon(p):
            continue
        require(set(p.get('retired_items', [])) <= set(data[mid].get('retired_items', [])),
                f'{mid}: cannot reactivate retired items')
        require(data[mid]['species']==p['species'],f'{mid}: species changed')
        if p['state'] in ('active', 'retired'):
            require(runtime_id(data[mid]) == runtime_id(p), f"{mid}: {p['state']} runtime_module changed")


def check_weapon_sources(data, root=None):
    for mid, p in data.items():
        if is_weapon(p):
            path = (root or ROOT) / 'weapons' / mid / 'content.json'
            if path.exists():
                require(path.is_file() and not path.is_symlink(), f'invalid {path}')
                weapon_registry.check_content(p, parse(path.read_text('utf-8-sig')))


def check_portrait(label, monster, icon):
    sid = monster['id']
    require(('icon_texture' in monster) != ('texture' in monster), f'{label}: expected one icon for {sid}')
    tex = monster.get('texture', monster.get('icon_texture'))
    require(tex['code'] == icon['code'] and tex['path'].replace('\\', '/') == icon['path'],
            f"{label}: icon mismatch for {sid}, expected {icon['path']} (case sensitive)")


def check_mods(root, data):
    """Optional local audit. Reads unpacked build inputs only, never ZIPs."""
    require(root.is_dir(),'expected a runtime_mods directory')
    table, claims, _ = validate(data)
    runtime = {mid:runtime_id(p) for mid,p in data.items()}
    # A map and its declared files are owned by the whole installed runtime.
    # Enemy, icon and quest resources are always private to the individual form.
    required = {(owner, key) for (kind,key),owner in claims.items()
                if kind == 'path' and data[owner]['state'] != 'retired'}
    for mid, p in data.items():
        if p.get('maps') and installed_members(data, runtime[mid]):
            required.update((mid, pathkey(key)) for key in p['paths'])
    paths, seen, providers = {}, set(), set()
    for folder in sorted(root.iterdir()):
        if not (folder/'mod.ini').is_file():
            continue
        mod = folder.name
        rom=folder/'romfs/nativeNX'
        spellings = {}
        for f in rom.rglob('*'):
            if f.is_file():
                relative = f.relative_to(rom).as_posix()
                key = relative.casefold()
                owner=claims.get(('path',key))
                require((runtime.get(owner)==mod and (owner, key) in required) or (owner is None and mod not in data),
                        f'{mod}: {key} owned by {owner or "no port (add to paths)"}')
                require(key not in paths,f'{mod} and {paths.get(key)} overlay {key}')
                paths[key]=mod
                spellings[key] = relative
        if mod=='hunt-collections':
            actual = (folder/'hunts.tsv').read_text('utf-8-sig')
            require(actual==table,'hunt-collections: stale table, regenerate from main')
            continue
        file=folder/'content.json'
        if mod not in data:
            if file.exists():
                other = parse(file.read_text('utf-8-sig'))
                require(not any(other.get(k) for k in ('monsters','weapons','styles','icons')),
                        f'{mod}: unregistered monster or weapon module')
                for item in other.get('items', []):
                    require(('item',item['id']) not in claims, f"{mod}: claimed item {item['id']}")
            continue
        require(runtime[mod]==mod,f'{mod}: install under {runtime[mod]}')
        members = installed_members(data, mod)
        ini=configparser.ConfigParser(interpolation=None)
        ini.read(folder/'mod.ini',encoding='utf-8-sig')
        require(ini['mod']['id']==mod and members,f'{mod}: module ID or retired runtime')
        for owner, key in required:
            if runtime[owner] == mod:
                require(paths.get(key)==mod, f'{mod}: missing {key}')
        d=parse(file.read_text('utf-8-sig'))
        if is_weapon(data[mod]):
            weapon_registry.check_content(data[mod], d)
            for dep in weapon_registry.providers(data[mod], claims):
                require(ini.has_option('dependencies', dep), f'{mod}: declare dependency {dep}')
            seen.add(mod)
            continue
        require(not any(d.get(k) for k in ('weapons','styles','icons')),
                f'{mod}: undeclared weapon content')
        maps = [m for mid,p in data.items() if runtime[mid] == mod for m in p['maps']]
        require(sorted(i['id'] for i in d.get('maps', [])) == sorted(maps), f'{mod}: maps mismatch')
        providers.update(maps)
        monsters = d['monsters']
        require(sorted(m['id'] for m in monsters)==sorted(p['species'] for p in members),
                f'{mod}: species mismatch')
        require(sorted(i['id'] for i in d.get('items', [])) == sorted(i for p in members for i in p['items']),
                f'{mod}: items mismatch')
        ranks = [(r['species'],r['rank']) for r in d.get('rewards',[])]
        for m in monsters:
            sid=m['id']
            icon=data[claims['species',sid]]['icon']
            check_portrait(f'{mod}/content.json', m, icon)
            # Windows resolves an incorrectly cased path too. Use the actual directory entries.
            texture = icon['path'] + '.tex'
            require(spellings.get(texture.casefold()) == texture,
                    f'{mod}: expected exact icon file spelling {texture}')
            if mod == 'anjanath-lab':
                actor, = parse((folder/'actions.json').read_text('utf-8-sig'))['monsters']
                require(actor['id'] == sid, f'{mod}/actions.json: species mismatch')
                check_portrait(f'{mod}/actions.json', actor, icon)
            if 'rewards' in m.get('controller',{}):
                ranks.extend((sid,i) for i in range(5))
        require(sorted(ranks)==sorted((p['species'],r) for p in members for r in p['ranks']),
                f'{mod}: capture/break ranks {ranks}')
        qs=d['quests']
        records=[rec for p in members for rec in p['quests']]
        require(sorted(q['quest_id'] for q in qs)==sorted(q['id'] for q in records),f'{mod}: quests')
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
            seen.add(p['module'])
    require(seen,'no registered ports in runtime_mods')
    for mod in seen:
        if is_weapon(data[mod]):
            for dep in weapon_registry.providers(data[mod], claims):
                require(dep in seen, f'{mod}: install {dep}')
            continue
        for q in data[mod]['quests']:
            base=q['map']%100
            require(base<28 or base in providers, f'{mod}: install provider of map {base}')
    print('Checked local build:',', '.join(sorted(seen)))


def record_path(p):
    folder, filename = CATALOGS[int(is_weapon(p))]
    return ROOT / folder / clean_name(p['module']) / filename


def reserve(a, data, *, dry_run=False):
    mid = clean_name(a.module)
    require(mid not in data, f'{mid} already exists')
    p = dict(module=mid, name=a.name, source=a.source, maintainer=a.maintainer,
             state='reserved', paths=[], hooks=[])
    if a.action == 'reserve-weapon':
        p.update(weapon_registry.reservation(a, parse))
        p['paths'] = a.path
    else:
        sid = a.species
        qid = a.quest if a.quest is not None else 12000000 + sid
        p.update(era=a.era, species=sid, items=[], maps=[], ranks=[],
                 icon=dict(code=qid, path='GUI/icon/'+mid.replace('-','_').replace('.','_')),
                 quests=[dict(id=qid, map=a.map, stars=a.stars, rem=91000+sid, order=qid)])
    validate({**data, mid:p})
    path = record_path(p)
    require(not path.parent.exists() and not path.parent.is_symlink(),
            f'{mid}: reservation directory already exists')
    if dry_run:
        print(json.dumps(dict(target=path.relative_to(ROOT).as_posix(), record=p),
                         indent=2, ensure_ascii=False))
        return
    path.parent.mkdir(parents=True)
    with path.open('x', encoding='utf8', newline='\n') as f:
        json.dump(p, f, indent=2, ensure_ascii=False)
        f.write('\n')
    print('Review and submit the reservation:', path.relative_to(ROOT))


def retire(mid, data, *, dry_run=False):
    require(mid in data, f'unknown module {mid}')
    current = data[mid]
    require(current['state'] != 'retired', f'{mid} is already retired')
    updated = {**data, mid:dict(current, state='retired')}
    table, claims, _ = validate(updated)
    require(claims == validate(data)[1], 'retirement would change ownership')
    if not dry_run:
        path = record_path(current)
        before = path.read_text('utf-8-sig')
        require(parse(before) == current, f'{mid} changed on disk, retry')
        after = re.sub(r'("state"\s*:\s*)"(active|reserved)"', r'\1"retired"', before, count=1)
        require(parse(after) == updated[mid], 'expected a single state change')
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf8', newline='\n',
                                         dir=path.parent, delete=False) as temp:
            temp.write(after)
        try:
            require(path.read_text('utf-8-sig') == before, f'{mid} changed on disk, retry')
            os.replace(temp.name, path)
        finally:
            Path(temp.name).unlink(missing_ok=True)
    remaining = installed_members(updated, runtime_id(current))
    print('Preview' if dry_run else 'Retired', mid, 'keeping IDs and runtime', runtime_id(current))
    print('Remaining members:', ', '.join(p['module'] for p in remaining) or '(none)')
    print('Active hunts:', len(table.splitlines())-1)


def list_weapons(data):
    print('module\tstate\tmaintainer\tweapon\tequipment\tstyles\ticons')
    for mid, p in data.items():
        if not is_weapon(p):
            continue
        kinds = {c['weapon'] for c in p['weapons'] + p['styles']}
        for weapon in sorted(kinds):
            ids = [i for c in p['weapons'] if c['weapon'] == weapon for i in c['equipments']]
            styles = [s['id'] for s in p['styles'] if s['weapon'] == weapon]
            icons = {s['icon'] for s in p['styles'] if s['weapon'] == weapon and 'icon' in s}
            icons.update(i['slot'] for i in p['icons'])
            print(mid, p['state'], p['maintainer'], weapon, ','.join(map(str, ids)),
                  ','.join(map(str, styles)), ','.join(map(str, sorted(icons))), sep='\t')


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    sub=cli.add_subparsers(dest='action',required=True)
    check=sub.add_parser('check')
    check.add_argument('--mods',type=Path,help='a local runtime_mods build directory')
    check.add_argument('--base',help='also preserve existing reservations, e.g. origin/main')
    gen=sub.add_parser('render')
    gen.add_argument('--out',required=True,type=Path)
    sub.add_parser('list')
    sub.add_parser('list-weapons', help='list weapon classes, equipment, styles and icons')
    plan = sub.add_parser('plan', help='inspect a registration, runtime, source and review steps without writing')
    plan.add_argument('module', help='existing or proposed registration ID')
    plan.add_argument('--compat', type=Path, help='also look up IDs in a local MHGUXX-Mod-Compatibility tree')
    plan.add_argument('--json', action='store_true')
    remove = sub.add_parser('retire', help='retire one registration and preserve all its claims')
    remove.add_argument('--module', required=True)
    remove.add_argument('--dry-run', action='store_true')
    new=sub.add_parser('reserve')
    weapon = sub.add_parser('reserve-weapon', help='reserve IDs for a weapon runtime module')
    for parser in (new, weapon):
        parser.add_argument('--dry-run', action='store_true', help='validate and print target and JSON without writing')
        for k in ('module','name','source','maintainer'):
            parser.add_argument('--'+k,required=True)
    weapon.add_argument('--content', type=Path, help='import IDs from local Relink content.json')
    weapon.add_argument('--weapon', type=int, help='GU class or independent weapon type')
    for key in ('equipment', 'model', 'item'):
        weapon.add_argument('--'+key, type=int, action='append', default=[], help='repeat for more IDs')
    weapon.add_argument('--style', type=int)
    weapon.add_argument('--icon-slot', type=int, help='private slot 128..255, or a stock icon for a custom class')
    weapon.add_argument('--icon-path', help='extensionless resource key, with / separators')
    weapon.add_argument('--path', action='append', default=[], help='extra nativeNX path, repeatable')
    new.add_argument('--era',choices=ERAS,required=True)
    new.add_argument('--species',type=int,required=True)
    new.add_argument('--map',type=int,required=True)
    new.add_argument('--stars',type=int,default=3)
    new.add_argument('--quest',type=int)
    a=cli.parse_args()
    data=load()
    if a.action in ('reserve','reserve-weapon'):
        reserve(a, data, dry_run=a.dry_run)
        return
    table,claims,hooks=validate(data)
    if a.action == 'plan':
        from port_plan import registration_plan, show_plan
        result = registration_plan(clean_name(a.module), data, claims, hooks, ROOT, a.compat)
        if a.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            show_plan(result)
    elif a.action=='list':
        for k,p in data.items():
            for q in p.get('quests', []):
                print(k,p['state'],p['maintainer'],p['species'],q['id'],ERAS[p['era']],q['map'],q['rem'],sep='\t')
    elif a.action=='list-weapons':
        list_weapons(data)
    elif a.action=='retire':
        retire(a.module, data, dry_run=a.dry_run)
    elif a.action=='render':
        require(table!=HEADER,'no active hunts')
        with a.out.open('x',encoding='utf8',newline='\n') as stream:
            stream.write(table)
    else:
        check_weapon_sources(data)
        if a.base:
            check_base(a.base,data,claims)
        if a.mods:
            check_mods(a.mods,data)
        for off,group in hooks.items():
            if len(group)>1:
                print(f'Mix-test shared hook {off:#x}:', ', '.join(group))
        weapons = sum(is_weapon(p) for p in data.values())
        print(f'OK: {len(data)-weapons} monster records, {weapons} weapon modules, {len(table.splitlines())-1} active hunts')


if __name__=='__main__':
    try:
        main()
    except (ValueError, AttributeError, KeyError, OSError, TypeError, configparser.Error, struct.error, subprocess.CalledProcessError) as exc:
        sys.exit(f'Registry error: {exc}')
