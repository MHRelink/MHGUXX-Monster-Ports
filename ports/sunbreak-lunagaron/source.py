from pathlib import Path
import sys, struct
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'01_plugins/relink_monsters/tools'))
import sunbreak as sb
BANKS=[0,2,3,4,5]
STEM="em133_00"

def check(run):
    """Restrict the conversion to a workspace opened by the shared builder."""
    run = Path(run).resolve()
    if run.parent != ROOT / "02_build/latest/runs" or not run.name.startswith("luna-"):
        raise ValueError("Expected a Lunagaron workspace from tools/build_modern.py")
    marker = (run / ".mhgu-task").read_text("utf-8-sig").splitlines()
    if len(marker) < 2 or marker[0] != "mhgu-run-v1" or Path(marker[1]) != run:
        raise ValueError("Run marker does not match this workspace")
    return run


def load(run):
    sys.path.insert(0,str(run/'py'))
    folder=sb.extract(sb.DUMP,run/'input',133,0,BANKS,['albd','eye_albd','ice_albd','ice_alp','damage_albd','damage_alp'])
    model=sb.Model(folder/f'mod/{STEM}.mesh.2109148288')
    mt=sb.Motions(folder,STEM,BANKS,model)
    reg=sb.TypeRegistry(str(sb.REGISTRY))
    return folder, model, mt, *(sb.Contacts(folder/f'collision/{STEM}_{key}colliders.rcol.20',model,reg) for key in ('','atk_'))
