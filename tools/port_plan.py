"""Read validated declarations and file names only. Never import project recipes or run builds."""
from collections import defaultdict

from registry_fields import parse, require
from weapon_registry import providers


def compatibility(root, module, runtime):
    """Look for the exact member, its runtime and case variants without executing the other checkout."""
    snapshot = root / 'catalog/monster-ports.json'
    table = parse(snapshot.read_text('utf-8-sig'))
    require(isinstance(table, dict), 'invalid Monster-Ports snapshot')
    wanted = {module, runtime}
    members = {}
    for key, port in table.items():
        if key.lower() in wanted:
            members[key] = port['runtime']
    names = wanted | {name.lower() for name in members.values()}
    records = {}
    for directory, pattern in (('mods', '*/mod.json'), ('reservations', '*.json'),
                               ('sources', '*/source.json'), ('retired', '*/mod.json')):
        folder = root / directory
        require(folder.is_dir(), f'expected compatibility checkout with {directory}/')
        for path in sorted(folder.glob(pattern)):
            key = path.stem if directory == 'reservations' else path.parent.name
            if key.lower() in names:
                meta = parse(path.read_text('utf-8-sig'))
                fields = ('owner', 'version', 'port', 'entry', 'build', 'repo', 'ref', 'visibility')
                records[path.relative_to(root).as_posix()] = {k: meta[k] for k in fields if k in meta}
    return dict(members=members, records=records)


def related_runtimes(runtime, data, claims, hooks):
    """Separate the actual runtime from registrations sharing the same package."""
    owners = {key: record.get('runtime_module', key) for key, record in data.items()}
    related = defaultdict(set)
    for key, record in data.items():
        if record['state'] == 'retired':
            continue
        user = owners[key]
        deps = set()
        if 'weapons' in record:
            deps.update(providers(record, claims))
        for quest in record.get('quests', []):
            base = quest['map'] % 100
            if base >= 28:
                deps.add(owners[claims['custom-map', base]])
        for provider in deps - {user}:
            if user == runtime:
                related[provider].add('requires')
            if provider == runtime:
                related[user].add('dependent')
    for offset, group in hooks.items():
        if len(group) < 2:
            continue
        runtimes = {owners[key] for key in group if data[key]['state'] != 'retired'}
        if runtime in runtimes:
            for other in runtimes - {runtime}:
                related[other].add(f'hook:{offset:#x}')
    return {key: sorted(related[key]) for key in sorted(related)}


def registration_plan(module, data, claims, hooks, root, compat=None):
    record = data.get(module)
    runtime = record.get('runtime_module', module) if record else module
    steps = []
    result = dict(module=module, runtime=runtime, record=record, registration=None,
                  members={}, source=None, related={}, compatibility=None,
                  steps=steps, guide='AI-REGISTRATION.md')
    if compat is not None:
        lookup = result['compatibility'] = compatibility(compat, module, runtime)
        if not record and (lookup['members'] or lookup['records']):
            steps.append('兼容库已有同名记录，先核对归属与同步状态。Review existing compatibility records first.')
            return result
        if module in lookup['members'] and lookup['members'][module] != runtime:
            steps.append('两库运行归属不同，先协调。Resolve the runtime mismatch before editing.')
    else:
        steps.append('尚未查询兼容库。Check the compatibility checkout with --compat.')
    if not record:
        steps.append('查待合并 PR，先用 reserve 或 reserve-weapon --dry-run。Check open PRs and preview claims.')
        steps.append('首个 PR 只交预留 JSON，合入后再交源码。Submit only the reservation in the first PR.')
        return result

    weapon = 'weapons' in record
    folder, filename = ('weapons', 'weapon.json') if weapon else ('ports', 'port.json')
    result['registration'] = f'{folder}/{module}/{filename}'
    result['members'] = {key: p['state'] for key, p in data.items()
                         if p.get('runtime_module', key) == runtime}
    result['related'] = related_runtimes(runtime, data, claims, hooks)
    directory = root / folder / runtime
    entries = [p.relative_to(root).as_posix() for p in sorted(directory.iterdir())
               if p.is_file() and not p.is_symlink() and p.name in
               {'README.md', 'BUILD.md', 'recipe.py', 'build.py', 'content.json', 'native.c', 'main.c'}]
    result['source'] = dict(directory=f'{folder}/{runtime}', entries=entries)
    if not entries:
        steps.append('未找到常见源码或构建入口，核对负责人和外链。Verify the source location with the maintainer.')
    if record['state'] == 'retired':
        steps.append('保留退役编号和路径，不重复占用。Keep retired IDs and paths reserved.')
        return result
    if runtime != module:
        steps.append('单独保留成员登记，共用主包。Keep the member record and reuse the primary runtime.')
    if record['state'] == 'reserved':
        steps.append('确认预留已合并，再提交实现。Verify the reservation merged before submitting code.')
    else:
        steps.append('原位更新，保留负责人和占用。Update in place, preserve credits and ownership.')
    if len(result['members']) > 1:
        steps.append('核对同包未退役成员状态和依赖。Check all non-retired members of this runtime.')
    if weapon:
        steps.append('核对装备、风格、图标和种类提供者。Review equipment, styles, icons and class providers.')
    else:
        steps.append('核对物种、任务、地图和酒馆清单。Review species, quests, maps and the Pub catalog.')
    steps.append('按指南检查暂存文件、基线和跨库变化。Check the index, base and cross-repository changes.')
    return result


def show_plan(plan):
    print(plan['module'], '·', plan['guide'])
    if plan['record']:
        print(plan['registration'], plan['record']['state'], plan['record']['maintainer'])
        print('Runtime:', plan['runtime'], plan['members'])
        print('Source:', plan['source']['directory'], *plan['source']['entries'])
        for key, reasons in plan['related'].items():
            print('Review:', key, ', '.join(reasons))
    if plan['compatibility'] is not None:
        print('Snapshot:', plan['compatibility']['members'])
        for path, meta in plan['compatibility']['records'].items():
            print('Compatibility:', path, meta)
    for n, step in enumerate(plan['steps'], 1):
        print(f'{n}. {step}')
