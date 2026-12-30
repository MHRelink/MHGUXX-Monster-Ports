"""Stage a data-only Relink weapon module for Windows x64 and Android ARM64."""
import argparse
import os
from pathlib import Path
import re
import shutil
import tempfile
import zipfile

import registry
import weapon_registry
from registry_fields import clean_name, parse, require

LOADER = """-- Submit once during Relink initialization. The host owns registration and saves.
local content, err = rm.asset_read("content.json")
assert(content, err)
assert(rm.register_content(content))
"""


def build(module, out, *, content=None, native_nx=None, version='0.1.0', archive=None):
    module = clean_name(module)
    require(re.fullmatch(r'(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.0', version), 'expected MAJOR.MINOR.0')
    require(not os.path.lexists(out), f'choose a fresh output directory: {out}')
    if archive:
        require(not os.path.lexists(archive) and archive.suffix.lower() == '.zip' and
                not archive.resolve().is_relative_to(out.resolve()), 'choose a new ZIP outside --out')
    data = registry.load()
    _, claims, _ = registry.validate(data)
    row = data.get(module)
    require(row and registry.is_weapon(row) and row['state'] == 'active',
            f'{module}: activate the weapon registration on your development branch')
    require(not row['hooks'], 'data-only builds cannot implement hooks')
    source = content or registry.record_path(row).with_name('content.json')
    text = source.read_text('utf-8-sig')
    require(0 < len(text.encode('utf8')) <= 1024 * 1024, 'content.json exceeds the Relink batch limit')
    batch = parse(text)
    weapon_registry.check_content(row, batch)
    deps = weapon_registry.providers(row, claims)
    ini = (f"[mod]\nid = {module}\nname = {row['name']}\nversion = {version}\n"
           "kind = lua\napi = 1\ngame = 1.4.0\nlua = main.lua\nengine = auto\n")
    if deps:
        ini += '\n[dependencies]\n' + ''.join(f'{mid} = >=0.0.0\n' for mid in sorted(deps))
    paths = row['paths'] + [i['path']+'.tex' for i in row['icons']]
    require(not paths or native_nx, 'supply --native-nx for your declared resources')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.weapon-', dir=out.parent) as tmp:
        root = Path(tmp) / 'result'
        folder = root / 'runtime_mods' / module
        folder.mkdir(parents=True)
        sources = {'main.lua': LOADER, 'content.json': text, 'mod.ini': ini}
        for name, body in sources.items():
            (folder / name).write_text(body, encoding='utf8', newline='\n')
        for name in paths:
            src = native_nx / name
            require(src.is_file() and src.resolve().is_relative_to(native_nx.resolve()),
                    f'missing or external resource: {name}')
            dest = folder / 'romfs/nativeNX' / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
        require(not os.path.lexists(out), f'output already exists: {out}')
        root.rename(out)
    if archive:
        archive.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as package:
            for name in sorted([*sources, *('romfs/nativeNX/' + p for p in paths)]):
                path = out / 'runtime_mods' / module / name
                package.write(path, path.relative_to(out).as_posix())
    print('Staged', module, 'in', out)
    if deps:
        print('Install together with:', ', '.join(sorted(deps)))


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--module', required=True)
    cli.add_argument('--out', type=Path, required=True)
    cli.add_argument('--content', type=Path, help='defaults to weapons/<module>/content.json')
    cli.add_argument('--native-nx', type=Path, help='input nativeNX directory, declared paths only')
    cli.add_argument('--version', default='0.1.0', help='mod.ini version, e.g. 1.2.0')
    cli.add_argument('--zip', dest='archive', type=Path, help='optional fresh universal ZIP path')
    try:
        build(**vars(cli.parse_args()))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        cli.error(str(exc))


if __name__ == '__main__':
    main()
