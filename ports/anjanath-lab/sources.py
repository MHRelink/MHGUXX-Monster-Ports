"""Read the user's merged, decoded Iceborne tree."""
from pathlib import Path
import sys
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BRIDGE = HERE.parent / "relink_monsters"
sys.path[:0] = [str(BRIDGE / "tools"), str(ROOT / "06_tools")]
from quest import write
from ice_inputs import MOD_ID, QUEST, SPECIES, PREFIX, ICON, REQUIRED, FIRE_EFFECTS
import os, shutil

def check(run):
    directory = Path(run).resolve()
    if (directory.parent != ROOT/'02_build/latest/runs' or not directory.name.startswith('guem-')
            or (directory/'.mhgu-task').read_text('utf8').splitlines() != ['mhgu-run-v1', str(directory)]):
        raise ValueError('Use tools/build_modern.py with a fresh output directory')
    return directory


def extract(run):
    """Read a user-supplied, already decoded tree. No archive keys or helper DLLs."""
    src=Path(os.environ.get('MHGU_ICE', ROOT/'04_assets/Iceborne')).resolve()
    overlay=Path(os.environ['MHGU_ICE_SHARED']).resolve() if os.environ.get('MHGU_ICE_SHARED') else None
    base=src/PREFIX
    if not base.is_dir():raise FileNotFoundError(base)
    keys=set(REQUIRED)
    for n in FIRE_EFFECTS:
        if (src/n).is_file() or (overlay and (overlay/n).is_file()): keys.add(n)
    for p in base.rglob('*'):
        if p.is_file() and '/event/tutorial/' not in p.relative_to(src).as_posix():
            keys.add(p.relative_to(src).as_posix())
    for name in sorted(keys):
        raw=src/name
        if overlay and not raw.is_file():raw=overlay/name
        if not raw.is_file():raise FileNotFoundError(raw)
        if raw.resolve()!=raw or not (raw.is_relative_to(src) or overlay and raw.is_relative_to(overlay)):
            raise ValueError('Use regular input files: '+name)
        dst=run/'ice'/name
        dst.parent.mkdir(exist_ok=True,parents=True)
        with dst.open('xb') as w,raw.open('rb') as f:shutil.copyfileobj(f,w)
    return run/'ice'/PREFIX
