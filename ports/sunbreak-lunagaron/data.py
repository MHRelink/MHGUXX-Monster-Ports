import os
from source import *
from file_handlers.rsz.rsz_file import RszFile
from file_handlers.rsz.inspection import scalar,type_name
import json
LIST = Path(os.environ["MHGU_TOOLS"]) / "re-engine/REE.PAK.Tool/Projects/MHR_NSW_Release.list"
reg=sb.TypeRegistry(str(sb.REGISTRY))
def parse(path):
    x=RszFile(); x.type_registry=reg;x.game_version='mhrise';x.filepath=str(path)
    x.read(path.read_bytes())
    return {str(i):[type_name(x,i),scalar(dict(v))] for i,v in x.parsed_elements.items() if v}
def read(run):
    keys=['enemy/em133/00/user_data/em133_00_motion_pack.user.2','enemy/em133/00/prefab/em133_00.pfb.17','enemy/em133/00/mod/partsdata/em133_00_partsdata.user.2']
    keys+=['enemy/em133/common/user_data/em133_'+k+'_data.user.2' for k in ['action_param','think_param','unique','runtime_unique_stance','action_option','action_overwrite']]
    keys+=['enemy/em133/00/user_data/em133_00_'+k+'_data.user.2' for k in ['use_think','runtime_step_action','range']]
    paths = LIST.read_text(encoding="utf8").splitlines()
    keys+=[s[12:] for s in paths if 'enemy/em133/00/shell/' in s and '/user_data/' in s and '/effect/' not in s and 'grapple' not in s]
    keys += [s[12:] for s in paths if 'enemy/em133/common/act_tbl_user_data/action/' in s]
    folder=run/'rsz'
    missing=[k for k in keys if not (folder/k).exists()]
    if missing:
        for k,raw in sb.read_dump(sb.DUMP,missing).items():sb.write(folder/k,raw)
    for k in keys:
        path=folder/k
        name=path.name.split('.')[0].replace('em133_00_','').replace('em133_','')
        out=folder/(name+'.json')
        if not out.exists():
            try: rows=parse(path)
            except (struct.error,ValueError) as error:
                print('unsupported',name,error);continue
            out.write_text(json.dumps(rows,ensure_ascii=False,default=str),encoding='utf8')
            print(name,len(rows))
if __name__=='__main__':read(check(sys.argv[1]))
