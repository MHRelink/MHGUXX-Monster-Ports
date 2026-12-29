"""Make a private build tree for the two source adapters.

The adapters share a tools layout. Their original relative imports and C
includes stay local to the build. Nothing is installed into the source tree.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent
ROOT = TOOLS.parent
ANJA = 'anjanath-lab'
LUNA = 'sunbreak-lunagaron'
NAMES = {ANJA: 'iceborne_anjanath', LUNA: 'sunbreak_lunagaron'}
RISE_TOOLS = {
    'build_animation_bank.py': 'hbg_mobile_repair/hbg_mobile_shot',
    'rise_motion.py': 'hbg_mobile_repair/hbg_mobile_shot',
    'rise_hud_inputs.py': 'sharpness_hud',
    'source_flow.py': 'mhw_ls_rebuild/runtime',
    'stage_rise_audio.py': 'rathian_ride/tools',
}


def copy_input(src, dst):
    if not src.is_file() or src.is_symlink() or src.resolve() != src or dst.exists():
        raise ValueError(f'Expected a regular, local input and fresh destination: {src} -> {dst}')
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)


def copy_sources(folder, destination, suffixes):
    for src in sorted(folder.rglob('*')):
        if src.suffix in suffixes and not src.is_dir():
            copy_input(src, destination / src.relative_to(folder))


def project(module, work):
    """Project only source files, never staged content from a previous build."""
    plugins = work / '01_plugins'
    port = plugins / NAMES[module]
    bridge = plugins / 'relink_monsters/tools'
    formats = work / '06_tools'
    copy_sources(ROOT / 'ports' / module, port, {'.py', '.h', '.inc', '.c'})
    copy_sources(HERE / 'bridge', bridge, {'.py'})
    copy_sources(HERE / 'formats', formats, {'.py', '.h'})
    for name in ('quest.py', 'pub_quests.py', 'arc_tool.py'):
        copy_input(TOOLS / name, bridge / name)
    if module == LUNA:
        for name, parent in RISE_TOOLS.items():
            copy_input(HERE / 'rise' / name, plugins / parent / name)
    scratch = work / '02_build/latest/runs' / ('guem-build' if module == ANJA else 'luna-build')
    scratch.mkdir(parents=True)
    (scratch / '.mhgu-task').write_text(f'mhgu-run-v1\n{scratch}\n', encoding='utf8')
    return port, bridge, formats, scratch


def writer(work, scratch, env, tools, offline):
    project = work / '01_plugins/relink_monsters/writer'
    for name in ('Cargo.toml', 'Cargo.lock', 'src/main.rs'):
        copy_input(HERE / 'writer' / name, project / name)
    relative = Path('frontier-weapon-sdk/crates/mhgu-resource')
    local = work / '.tools' / relative
    copy_input(tools / relative / 'Cargo.toml', local / 'Cargo.toml')
    copy_sources(tools / relative / 'src', local / 'src', {'.rs'})
    command = ['cargo', '+nightly', 'build', '--release', '--locked', '--manifest-path',
               project / 'Cargo.toml', '--target-dir', scratch / 'writer-build']
    if offline:
        command.append('--offline')
    subprocess.run(command, cwd=work, env=env, check=True)
    if not (scratch / 'writer-build/release/relink-monster-writer.exe').is_file():
        raise ValueError('The resource writer requires Windows x64')


def build_native(module, source, scratch, mod, cc, clang, env):
    if module == ANJA:
        library = 'anjanath'
        cfile = source / 'native/anjanath.c'
        extra = ['-I', scratch / 'gen', '-DANJA_MEDIA']
    else:
        library = 'luna'
        cfile = source / 'luna.c'
        extra = ['-I', scratch / 'audio', '-I', scratch / 'fx', '-I', scratch]
    flags = ['-std=c11', '-O2', '-Wall', '-Wextra', '-Werror', '-shared', '-s',
             '-I', scratch / 'src/runtime', *extra, cfile]
    for command in ([cc, *flags, '-o', mod / f'{library}.dll'],
                    [clang, *flags, '--target=aarch64-linux-android29', '-fPIC',
                     '-fvisibility=hidden', '-ldl', '-lm', '-Wl,--no-undefined,-z,max-page-size=16384',
                     '-o', mod / f'lib{library}.so']):
        subprocess.run(command, cwd=scratch, env=env, check=True)


def convert(args, work, table):
    source, bridge, formats, scratch = project(args.module, work)
    for header in args.sdk.glob('*.h'):
        copy_input(header, scratch / 'src/runtime' / header.name)
    paths = [bridge, formats]
    if args.module == ANJA and not args.prepared:
        paths.extend([args.anim, args.efx])
    if os.getenv('PYTHONPATH'):
        paths.append(os.environ['PYTHONPATH'])
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONUTF8='1',
               PYTHONPATH=os.pathsep.join(map(str, paths)), TEMP=str(scratch), TMP=str(scratch),
               MH_PORT_ROOT=str(work), MH_PORT_NATIVE=str(args.gu), MHGU_NATIVE=str(args.gu),
               MH_PORT_ROUTES=str(table), MH_PORT_SDK=str(args.sdk), MH_PORT_CLANG=str(args.clang),
               MHGU_TOOLS=str(args.tools), PATH=str(args.cc.parent) + os.pathsep + os.environ['PATH'])

    def step(script, *params):
        print(f'{args.module}: {script}', flush=True)
        subprocess.run([sys.executable, '-B', '-X', 'utf8', source / script, scratch, *params],
                       cwd=work, env=env, check=True)

    if not args.prepared:
        writer(work, scratch, env, args.tools, args.offline)
    if args.module == LUNA:
        env['MHGU_NSW'] = str(args.sunbreak)
        for name in ('catalog.py', 'data.py', 'think_data.py', 'params/motions.py',
                     'stage07.py', 'vfx/catalog_fx.py', 'vfx/bake_fx.py'):
            step(name)
        mod = scratch / 'candidate/runtime_mods' / LUNA
        step('audio/build_audio.py', mod)
    else:
        mod = scratch / 'delivery/runtime_mods' / ANJA
        if args.prepared:
            step('reuse.py', args.prepared, args.generated)
        else:
            env['MHGU_ICE'] = str(args.iceborne)
            if args.ice_shared:
                env['MHGU_ICE_SHARED'] = str(args.ice_shared)
            step('fresh_base.py')
            step('prepare_actions.py', scratch / 'base')
        step('hub.py')
    build_native(args.module, source, scratch, mod, args.cc, args.clang, env)
    return mod
