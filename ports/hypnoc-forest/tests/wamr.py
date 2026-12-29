"""Optional Linux x86_64 runtime test with the locally vendored WAMR 2.3.0."""
from pathlib import Path
import argparse, os, platform, subprocess, sys, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from birds import OWNER, ROOT
import pub

def run():
    if sys.platform!='linux' or platform.machine()!='x86_64':
        raise SystemExit('Optional Linux x86_64 runtime test')
    cc=os.getenv('HOST_CC','clang')
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--out', type=Path, required=True)
    cli.add_argument('--sdk', type=Path, default=os.getenv('RELINK_ROOT'))
    cli.add_argument('--core', type=Path, default=os.getenv('WAMR_CORE'))
    args = cli.parse_args()
    if not args.core or not args.sdk:
        cli.error('Set WAMR_CORE and RELINK_ROOT or pass --core and --sdk')
    core = args.core.resolve()
    mod = args.out / 'runtime_mods' / OWNER
    records, _ = pub.catalog()
    flags=[f'ACTIVE_FORMS={pub.active_mask(records)}','_GNU_SOURCE','BH_PLATFORM_LINUX','BH_MALLOC=wasm_runtime_malloc','BH_FREE=wasm_runtime_free',
           'WASM_ENABLE_INTERP=1','WASM_ENABLE_FAST_INTERP=1','WASM_ENABLE_BULK_MEMORY=1',
           'WASM_ENABLE_REF_TYPES=1','WASM_DISABLE_HW_BOUND_CHECK=1','WASM_DISABLE_STACK_HW_BOUND_CHECK=1',
           'APP_THREAD_STACK_SIZE_DEFAULT=1048576','APP_THREAD_STACK_SIZE_MIN=24576']
    folders=['shared/platform/common/libc-util','shared/platform/common/memory','shared/platform/linux',
             'shared/platform/common/posix','shared/mem-alloc','shared/mem-alloc/ems','shared/utils','iwasm/common']
    inc=['.','iwasm/include','iwasm/interpreter','shared/platform/include',*folders]
    sources=[p for d in folders for p in sorted((core/d).glob('*.c'))]
    sources.extend(['iwasm/common/arch/invokeNative_em64.s','iwasm/interpreter/wasm_loader.c',
                    'iwasm/interpreter/wasm_runtime.c','iwasm/interpreter/wasm_interp_fast.c'])
    with tempfile.TemporaryDirectory(dir=args.out.resolve()) as tmp:
        exe=Path(tmp)/'host'
        subprocess.run([cc,'-O1','-std=gnu11',*('-D'+s for s in flags),*('-I'+k for k in inc),
                        '-I',args.sdk.resolve()/'runtime',*sources,ROOT/'tests/wamr.c','-pthread','-lm',
                        '-l:libdl.so.2','-o',exe],cwd=core,check=True)
        subprocess.run([exe],cwd=mod,check=True)

if __name__=='__main__':run()
