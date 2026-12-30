"""Build a registered Iceborne or Sunbreak Runtime Mod from local inputs."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import map_port
import registry
from modern.project import ANJA, LUNA, NAMES, convert
from modern.bridge.ice_inputs import GENERATED, PREPARED, missing_inputs, prepared_input
from registry_fields import require


def absolute(path):
    return Path(path).expanduser().resolve()


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('module', choices=NAMES)
    p.add_argument('--root', type=absolute, help='parent of 04_assets and .tools')
    p.add_argument('--gu', type=absolute, help='override GU romfs/nativeNX')
    p.add_argument('--tools', type=absolute, default=os.getenv('MHGU_TOOLS'))
    p.add_argument('--cc', required=True, help='MinGW-w64 x64 GCC')
    p.add_argument('--ndk', required=True, type=absolute, help='Android NDK r27c')
    p.add_argument('--sdk', required=True, type=absolute, help='Relink runtime directory')
    p.add_argument('--sunbreak', type=absolute, help='Switch Sunbreak romfs')
    p.add_argument('--iceborne', type=absolute, help='merged, decoded Iceborne asset tree')
    p.add_argument('--ice-shared', type=absolute, default=os.getenv('MHGU_ICE_SHARED'))
    p.add_argument('--anim', type=absolute, help='mhw-anim-tools folder containing core/')
    p.add_argument('--efx', type=absolute, help='MHW-EFX-Editor folder containing efx_format and epv_format')
    p.add_argument('--prepared', type=absolute, help='Anjanath local module containing prepared assets')
    p.add_argument('--generated', type=absolute, help='matching Anjanath gen directory for --prepared')
    p.add_argument('--offline', action='store_true', help='use the local Cargo cache only')
    p.add_argument('--check-inputs', action='store_true', help='check prerequisites without building')
    p.add_argument('--out', type=Path, help='fresh destination for runtime_mods')
    p.add_argument('--work', type=Path, help='keep intermediates in this fresh scratch directory')
    a = p.parse_args()
    if not __debug__:
        p.error('Use Python without -O')
    if not a.check_inputs and not a.out:
        p.error('provide --out or use --check-inputs')
    if not (a.root or a.gu):
        p.error('provide --root or --gu')
    if a.module != ANJA and (a.prepared or a.generated or a.iceborne):
        p.error('Iceborne inputs are for anjanath-lab only')
    if bool(a.prepared) != bool(a.generated) or (a.prepared and a.iceborne):
        p.error('choose --iceborne or the pair --prepared and --generated')
    a.gu = a.gu or a.root / '04_assets/MHGU_romfs/romfs/nativeNX'
    a.tools = a.tools or (a.root or Path.cwd()) / '.tools'
    if a.module == ANJA:
        if not a.prepared:
            a.iceborne = a.iceborne or absolute(os.getenv('MHGU_ICE') or (a.root or Path.cwd())/'04_assets/Iceborne')
            a.anim = a.anim or a.tools / 'mhw_anim_tools'
            a.efx = a.efx or a.tools / 'mhw_efx'
    else:
        a.sunbreak = a.sunbreak or absolute(os.getenv('MHGU_NSW') or (a.root or Path.cwd())/'04_assets/MHRS_dump/0100559011740000/romfs')
    cc = shutil.which(a.cc)
    if not cc:
        p.error('missing --cc compiler')
    a.cc = absolute(cc)
    a.clang = a.ndk / 'toolchains/llvm/prebuilt/windows-x86_64/bin/clang.exe'
    for path in (a.out, a.work):
        if path and os.path.lexists(path):
            p.error(f'choose a new path: {path}')
    if a.out and a.work and (a.out.resolve().is_relative_to(a.work.resolve()) or
                             a.work.resolve().is_relative_to(a.out.resolve())):
        p.error('keep --out and --work separate')
    return a


def preflight(a, data):
    require(sys.platform == 'win32', 'this source pipeline expects Windows x64')
    require(data[a.module]['state'] == 'active', f'{a.module} is not active')
    q, = data[a.module]['quests']
    require(q['map'] == 17 or 'template' in q, 'register a native quest template for other maps')
    files = [a.cc, a.clang, a.sdk/'mod_native.h', a.sdk/'mod_native_content.h',
             a.sdk/'mod_native_pcm.h', a.sdk/'mod_native_monster.h']
    files += [a.gu/f'loc/arc/quest/q{x:07d}.arc' for x in (10334, 10643, 10717, 41016)]
    if 'template' in q:
        files.append(a.gu / f"loc/arc/quest/q{q['template']:07d}.arc")
    if not a.prepared:
        require(shutil.which('cargo'), 'install Rust nightly and Cargo')
        files += [a.tools/'frontier-weapon-sdk/crates/mhgu-resource/Cargo.toml',
                  a.tools/'frontier-weapon-sdk/crates/mhgu-resource/src/lib.rs',
                  a.tools/'mhw_audio_tools/wwiser-master/wwiser.py',
                  a.tools/'mhw_audio_tools/vgmstream-r2168/vgmstream-cli.exe']
        files += [a.gu/f'arc/enemy/em{x:03}_00.arc' for x in (30, 43)]
    if a.module == LUNA:
        reasy = a.tools / 'reasy-8c35b7c/source'
        files += [a.sdk/'nvn/astc.c', a.clang.with_name('ld.lld.exe'),
                  a.sunbreak/'re_chunk_000.pak', a.sunbreak/'re_chunk_000.pak.patch_015.pak',
                  reasy/'resources/data/enums/mhrise_enums.json',
                  reasy/'resources/data/dumps/rszmhrise.json', reasy/'file_handlers/rsz/inspection.py',
                  a.tools/'re-engine/RE_RSZ/rszmhrise.json',
                  a.tools/'re-engine/REE.PAK.Tool/Projects/MHR_NSW_Release.list']
    elif a.prepared:
        files += [prepared_input(a.prepared, name) for name in ('actions.json', 'content.json', *PREPARED)]
        files += [a.generated/name for name in GENERATED]
    else:
        files += [a.anim/'core/formats/lmt/reader.py', a.efx/'efx_format/efxfile.py',
                  a.efx/'epv_format/epv.py', a.iceborne/'em/em100/00/mod/em100_00.mod3',
                  a.iceborne/'em/em100/00/mod/em100_00_tail.mod3']
        files += missing_inputs(a.iceborne, a.ice_shared)
    missing = [str(path) for path in files if not path.is_file()]
    require(not missing, 'Missing inputs:\n  ' + '\n  '.join(missing))
    target = subprocess.check_output([a.cc, '-dumpmachine'], text=True).strip()
    require(target.startswith('x86_64-') and 'mingw' in target, f'expected MinGW x64, got {target}')


@contextmanager
def workspace(a):
    if a.work:
        a.work.mkdir(parents=True)
        yield a.work.resolve()
    else:
        with TemporaryDirectory(prefix='.modern-', dir=a.out.parent) as folder:
            yield Path(folder).resolve()


def build(a):
    data = registry.load()
    table, _, _ = registry.validate(data)
    preflight(a, data)
    if a.check_inputs:
        print('Prerequisite paths OK. Conversion and compilation not run.')
        return
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with workspace(a) as work:
        routes = work / 'hunts.tsv'
        routes.write_text(table, encoding='utf8', newline='\n')
        mod = convert(a, work, routes)
        record = data[a.module]
        q, = record['quests']
        if 'template' in q:
            donor = a.gu / f"loc/arc/quest/q{q['template']:07d}.arc"
            mod = map_port.build(mod, donor, q['id'], record['species'], q['map'], work/'mapped')
        registry.check_mods(mod.parent, data)
        # Finish into a new directory on the target volume, even with --work elsewhere.
        with TemporaryDirectory(dir=a.out.parent, prefix='.stage-') as tmp:
            staged = Path(tmp) / 'result'
            shutil.copytree(mod, staged/'runtime_mods'/a.module)
            require(not os.path.lexists(a.out), f'output already exists: {a.out}')
            staged.rename(a.out)
    print('Windows x64 + Android ARM64:', a.out/'runtime_mods'/a.module)


if __name__ == '__main__':
    try:
        build(arguments())
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc
