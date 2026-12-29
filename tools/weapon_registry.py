"""Relink GU 1.4 weapon reservations. Only read ownership fields, never execute recipes."""
from graphlib import CycleError, TopologicalSorter
from registry_fields import fields, integer, pathkey, require

# Relink runtime/gu/bindings/src/weapon/native.rs, native_weapon_count().
# Low indices are per GU class. 256+ share EquipmentId, including custom classes.
FIRST_FREE = {0:137, 1:129, 2:132, 3:127, 4:109, 6:110, 7:127, 8:110,
              9:115, 10:108, 11:126, 12:112, 13:83, 14:81}
FIELDS = 'module name maintainer source state weapons styles icons items paths hooks'
BATCH_FIELDS = {'weapons', 'styles', 'icons', 'items', 'controllers', 'resources',
                'effect_presets', 'trait_presets'}


def kind(value):
    require(integer(value, 0, 65535) not in (5, 15), 'reserved weapon class')
    return value


def model_start(weapon):
    return 150 if weapon == 14 else 200


def icon_key(value):
    key = pathkey(value)
    require('.' not in key and len(key) < 64, 'expected an extensionless weapon icon key')
    return key


def describe(record, take):
    """Collect typed claims and return the comparable, order-independent ID projection."""
    for key in ('weapons', 'styles', 'icons', 'items'):
        require(isinstance(record[key], list), f'expected a list for {key}')
    icons, styles, rows, models = {}, {}, set(), set()
    for entry in record['icons']:
        fields(entry, 'slot path')
        slot = integer(entry['slot'], 128, 255)
        key = icon_key(entry['path'])
        take('weapon-icon', slot)
        take('weapon-icon-key', (slot, key))
        take('path', key + '.tex')
        icons[slot] = key
    for entry in record['styles']:
        weapon = kind(entry['weapon'])
        fields(entry, 'weapon id icon' if weapon >= 16 else 'weapon id')
        sid = integer(entry['id'], 10, 65535)
        take('style', sid)
        take('style-class', (sid, weapon))
        if weapon >= 16:
            icon = integer(entry['icon'], 0, 255)
            require(icon < 128 or icon in icons, f'weapon type {weapon}: missing icon slot {icon}')
            take('weapon-type', weapon)
            take('weapon-binding', (weapon, sid, icon))
        styles[sid] = (weapon, entry.get('icon'))
    classes = set()
    for entry in record['weapons']:
        fields(entry, 'weapon equipments' + (' models' if 'models' in entry else ''))
        weapon = kind(entry['weapon'])
        require(weapon not in classes, f'duplicate weapon class {weapon}')
        classes.add(weapon)
        ids = entry['equipments']
        require(isinstance(ids, list) and ids, 'empty weapon equipment list')
        for eid in ids:
            integer(eid, FIRST_FREE.get(weapon, 256), 65535)
            if eid < 256:
                take('weapon-row', (weapon, eid))
            else:
                take('equipment', eid)
                take('equipment-class', (eid, weapon))
            rows.add((weapon, eid))
        explicit = entry.get('models', [])
        require(isinstance(explicit, list) and (not explicit or weapon < 16),
                'only GU weapon classes use model IDs')
        for model in explicit:
            pair = (weapon, integer(model, model_start(weapon), 65535))
            take('weapon-model', pair)
            models.add(pair)
    require(rows or styles, 'expected equipment or a style')
    return rows, models, styles, icons, sorted(integer(i, 2991, 65534) for i in record['items'])


def from_content(content):
    """Project a native register_content batch into a shareable, ID-only declaration."""
    require(isinstance(content, dict) and not (content.keys() - BATCH_FIELDS),
            'expected a weapon batch without other content categories')
    for key in ('weapons', 'styles', 'icons', 'items'):
        require(isinstance(content.get(key, []), list), f'expected a list for {key}')
    result = dict(weapons=[], styles=[], icons=[], items=[i['id'] for i in content.get('items', [])])
    def icon(slot, path):
        require(isinstance(path, str) and '/' not in path, 'use backslashes in Relink icon keys')
        result['icons'].append(dict(slot=slot, path=path.replace('\\', '/')))
    for entry in content.get('icons', []):
        icon(entry['slot'], entry['path'])
    for entry in content.get('styles', []):
        style = dict(id=entry['id'], weapon=kind(entry['weapon']))
        custom = entry.get('weapon_type')
        require((custom is not None) == (style['weapon'] >= 16),
                'a custom style must define weapon_type, a GU style must omit it')
        if custom is not None:
            style['icon'] = custom['icon']
        result['styles'].append(style)
    for entry in content.get('weapons', []):
        weapon = kind(entry['weapon'])
        ids, models = [], set()
        require(isinstance(entry['equipments'], list), 'expected equipments array')
        for row in entry['equipments']:
            eid = integer(row['id'], 0, 65535)
            ids.append(eid)
            if 'icon_slot' in row or 'icon' in row:
                require(weapon < 16 and eid >= 256, 'per-equipment icon needs a high GU ID')
                icon(row['icon_slot'], row['icon'])
            if row.get('model_id') is not None:
                require(weapon < 16, 'custom classes use model paths')
                model = integer(row['model_id'], 0, 65535)
                if model >= model_start(weapon):
                    models.add(model)
                else:
                    require(not any(row.get(k) is not None for k in ('archive','model','offhand_model','pwl')),
                            'cannot override a retail model')
        result['weapons'].append(dict(weapon=weapon, equipments=ids, models=sorted(models)))
    return result


def check_content(record, content):
    claimed = describe(record, lambda *_: None)
    seen = set()
    def unique(kind, key):
        require((kind, key) not in seen, f'duplicate {kind} {key} in content.json')
        seen.add((kind, key))
    actual = describe(from_content(content), unique)
    for name, expected, found in zip(('equipment', 'model', 'style', 'icon', 'item'), claimed, actual):
        require(expected == found, f"{record['module']}: {name} mismatch in content.json")
    # A reservation can contain only IDs. A submitted batch also needs usable data.
    for group in content.get('weapons', []):
        for row in group['equipments']:
            require(all(isinstance(row.get(k), (str, dict)) for k in ('name', 'details')),
                    f"equipment {row['id']}: expected name and details")
            levels = row.get('levels')
            require(isinstance(levels, list) and 1 <= len(levels) <= 255,
                    f"equipment {row['id']}: expected 1..255 levels")
            for level in levels:
                integer(level.get('attack'), 0, 32767)
    controls = {}
    for entry in content.get('controllers', []):
        sid = integer(entry['id'], 10, 65535)
        require(sid not in controls, f'duplicate controller {sid}')
        controls[sid] = (kind(entry['weapon']), integer(entry['art_slots'], 0, 3), entry['input'])
    for style in content.get('styles', []):
        sid = style['id']
        require(isinstance(style.get('name'), str) and style['name'] and
                isinstance(style.get('details'), str), f'style {sid}: expected name and details')
        slots = integer(style.get('art_slots'), 0, 3)
        controller = style.get('controller')
        if controller == 'registered':
            local = controls.pop(sid, None)
            require(local and local[:2] == (style['weapon'], slots), f'style {sid}: controller mismatch')
            controller = local[2]
        require(controller in ('stock', 'swap_x_a'), f'style {sid}: invalid controller')
        if style['weapon'] >= 16:
            definition = style['weapon_type']
            require(isinstance(definition.get('name'), str) and definition['name'] and
                    type(definition.get('ranged')) is bool, f'style {sid}: missing weapon type data')
    require(not controls, f'unbound controllers: {sorted(controls)}')


def providers(record, claims):
    """An equipment-only expansion may depend on another module's custom class."""
    owners = set()
    for entry in record['weapons']:
        weapon = entry['weapon']
        if weapon >= 16:
            owner = claims.get(('weapon-type', weapon))
            require(owner, f"{record['module']}: missing provider for weapon type {weapon}")
            owners.add(owner)
    return owners - {record['module']}


def check_dependencies(data, claims):
    graph = TopologicalSorter()
    for mid, record in data.items():
        if 'weapons' not in record or record['state'] == 'retired':
            continue
        deps = providers(record, claims)
        for owner in deps:
            state = data[owner]['state']
            require(state != 'retired' and (record['state'] != 'active' or state == 'active'),
                    f'{mid}: unavailable weapon provider {owner}')
        graph.add(mid, *deps)
    try:
        graph.prepare()
    except CycleError as exc:
        raise ValueError(f'weapon dependency cycle: {exc.args[1]}') from exc


def reservation(args, parse):
    if args.content:
        require(args.weapon is None and not args.equipment and args.style is None and
                args.icon_slot is None and args.icon_path is None and not args.item and not args.model,
                'use either --content or explicit weapon claims')
        return from_content(parse(args.content.read_text('utf-8-sig')))
    require(args.weapon is not None, 'supply --weapon or --content')
    weapon = kind(args.weapon)
    require(args.equipment or not args.model, '--model requires --equipment')
    builtin = args.icon_slot is not None and 0 <= args.icon_slot < 128
    if builtin:
        require(weapon >= 16 and args.style is not None and args.icon_path is None,
                'a stock icon is a reference on a custom type, without a path')
    else:
        require((args.icon_slot is None) == (args.icon_path is None), 'set both --icon-slot and --icon-path')
    classes, styles, icons = [], [], []
    if args.equipment:
        classes.append(dict(weapon=weapon, equipments=args.equipment, models=args.model))
    if args.style is not None:
        style = dict(weapon=weapon, id=args.style)
        if weapon >= 16:
            require(args.icon_slot is not None, 'custom class needs --icon-slot')
            style['icon'] = args.icon_slot
        styles.append(style)
    if args.icon_slot is not None and not builtin:
        icons.append(dict(slot=args.icon_slot, path=args.icon_path))
    return dict(weapons=classes, styles=styles, icons=icons, items=args.item)
