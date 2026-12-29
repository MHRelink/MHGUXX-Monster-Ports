"""Run the repository's Pub implementation with the active quest EXT files."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from birds import OWNER, REPOSITORY
import pub


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', required=True, type=Path, help='output from build.py')
    cli.add_argument('--sdk', type=Path, default=os.getenv('RELINK_ROOT'), help='Relink checkout')
    cli.add_argument('--cc', default=os.getenv('HOST_CC', 'clang'), help='host C compiler')
    args = cli.parse_args()
    if not args.sdk:
        cli.error('Set RELINK_ROOT or pass --sdk')
    records, table = pub.catalog()
    if (args.out / 'hunts.tsv').read_text(encoding='utf-8-sig') != table:
        cli.error('Output uses a different Pub catalog. Rebuild the module.')
    quests = args.out / 'runtime_mods' / OWNER / 'romfs/nativeNX/loc/quest/questData'
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copyfile(args.out / 'hunts.tsv', work / 'hunts.tsv')
        for bird in pub.active_birds(records):
            filename = f'questData_{bird.quest}.ext'
            shutil.copyfile(quests / filename, work / filename)
        exe = work / ('counter.exe' if os.name == 'nt' else 'counter')
        subprocess.run([args.cc, '-std=c17', '-O2', '-Wall', '-Werror',
                        f'-DACTIVE_FORMS={pub.active_mask(records)}',
                        '-I', REPOSITORY / 'menu', '-I', args.sdk / 'runtime',
                        Path(__file__).with_name('pub.c'), '-o', exe], check=True)
        subprocess.run([exe], cwd=work, check=True)


if __name__ == '__main__':
    main()
