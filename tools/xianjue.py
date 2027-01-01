"""Optional v17 portable Xianjue renderer. No platform-specific layer."""
import os
from pathlib import Path
import json
import shutil
import subprocess
import sys


def compile_fx(root, source, run, mod):
    config = source / 'xianjue.json'
    if not config.exists():
        return []
    options = json.loads(config.read_text())
    keys = ('charge', 'ray', 'vent', 'burst', 'end')
    frames = [options[k] for k in keys]
    if not all(type(i) is int and 0 < i < 256 for i in frames) or sorted(set(frames)) != frames:
        raise ValueError("Expected five increasing Xianjue motion markers")
    (run/'fx_frames.h').write_text(''.join(f'#define FX_{k.upper()} {v}\n' for k,v in zip(keys,frames)))
    fx = Path(os.environ.get('MH_XIANJUE_ROOT', root/'01_plugins/relink_monsters/Relink-upstream/sdk/runtime-mod/examples/xianjue-fx')).resolve()
    if not (fx/'examples/relink/scene.h').is_file():
        raise ValueError('Set MH_XIANJUE_ROOT to the Relink sdk/runtime-mod/examples/xianjue-fx directory')
    subprocess.run([sys.executable, '-B', fx/'tools/atlas.py', run/'atlas'], check=True)
    atlas = run/'atlas/native655.bin'
    if atlas.stat().st_size != 768*644*4:
        raise ValueError('Unexpected native atlas layout')
    shutil.copyfile(atlas, mod/'native655.bin')
    shutil.copyfile(fx/'NOTICE', mod/'Xianjue-NOTICE.txt')
    shutil.copyfile(fx.parents[3]/'LICENSE', mod/'MulanPSL-2.0.txt')
    core = run/'xjfx.c'
    core.write_bytes((fx/'src/xjfx.c').read_bytes().replace(b'if(count>=80)return;int i=count++;', b'if(count>=80){return;} int i=count++;'))
    return ['-I',fx/'include','-I',fx/'examples/relink',core]
