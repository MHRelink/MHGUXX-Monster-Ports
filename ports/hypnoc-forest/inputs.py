"""Command-line inputs for the independent Hypnocatrice build and checks."""
import argparse
from dataclasses import dataclass
import os
from pathlib import Path
import shutil

from birds import OWNER


@dataclass(frozen=True)
class Inputs:
    out: Path
    fz: Path
    gu: Path
    tools: Path
    reader: Path
    model: Path | None = None
    forest: Path | None = None
    patch: Path | None = None
    sdk: Path | None = None
    cc: str | None = None

    @property
    def mod(self):
        return self.out / 'runtime_mods' / OWNER

    @property
    def nx(self):
        return self.mod / 'romfs/nativeNX'


def arguments(description, *, build=False):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument('--out', type=Path, required=True,
                     help='new output directory' if build else 'output from build.py')
    cli.add_argument('--root', type=Path, default=os.getenv('PORT_INPUT'), help='parent of 04_assets')
    cli.add_argument('--fz', type=Path, default=os.getenv('MHFZ'), help='MHF-Z root containing dat/')
    cli.add_argument('--gu', type=Path, default=os.getenv('MHGU_NATIVE'), help='GU nativeNX directory')
    cli.add_argument('--tools', type=Path, default=os.getenv('FRONTIER_TOOLS'), help='frontier_quest.py directory')
    cli.add_argument('--reader', type=Path, default=os.getenv('FZ_READER'), help='local verify_lance.py reader')
    if build:
        cli.add_argument('--model', type=Path, help='converted em112_00.arc')
        cli.add_argument('--forest', type=Path, help='base map ZIP')
        cli.add_argument('--patch', type=Path, help='map_com update ZIP')
        cli.add_argument('--sdk', type=Path, default=os.getenv('RELINK_ROOT'), help='Relink source root')
        cli.add_argument('--cc', default=os.getenv('WASM_CC', 'clang'), help='Clang executable')
    args = cli.parse_args()
    if build and os.path.lexists(args.out):
        cli.error(f'Choose a new output directory, {args.out} already exists')
    if not build and not args.out.is_dir():
        cli.error(f'Missing build output at {args.out}')

    def need(key, default=None, *, directory=False):
        path = getattr(args, key)
        if path is None and default and args.root:
            path = args.root / '04_assets' / default
        if path is None:
            cli.error(f'Missing --{key}')
        if not (path.is_dir() if directory else path.is_file()):
            cli.error(f'Invalid --{key} path: {path}')
        return path.resolve()

    extra = {}
    if build:
        cc = shutil.which(args.cc)
        if not cc:
            cli.error(f'Cannot find Clang: {args.cc}')
        extra = dict(model=need('model', 'hypnoc/em112_00.arc'),
                     forest=need('forest', 'hypnoc/forest.zip'),
                     patch=need('patch', 'hypnoc/map-com-1228.zip'),
                     sdk=need('sdk', directory=True), cc=str(Path(cc).absolute()))
    return Inputs(args.out.absolute(), need('fz', 'MHF-Z', directory=True) / 'dat',
                  need('gu', 'MHGU_romfs/romfs/nativeNX', directory=True),
                  need('tools', directory=True), need('reader'), **extra)
