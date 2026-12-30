"""Read the user's ordinary em133_00 think tables. Keep path identity and ordered edges."""
from source import check,sb,sys
from data import LIST,RszFile,reg,type_name,scalar
def parse_graph(path):
    x=RszFile()
    x.type_registry=reg
    x.game_version='mhrise'
    x.filepath=str(path)
    x.read(path.read_bytes())
    graph={i:[type_name(x,i),scalar(dict(v))] for i,v in x.parsed_elements.items() if v}
    for i,ref in x._rsz_userdata_dict.items():
        graph[i]=['@reference',dict(path=x._rsz_userdata_str_map[ref].lower())]
    return graph

import json
PREFIX='enemy/em133/'
PERSONAL=('acttblgroup','catch','combat_monster','move_motion','range','use_think_category','use_think',
          'restraint','joint_const','hit_joint_offset','runtime_step_action')
def selection(k):
    if not k.startswith(PREFIX) or not k.endswith('.user.2'):return False
    if '/marionette/' in k or k.endswith('em133_actiontune_data.user.2'):return False
    if '/00/ai_fsm_user_data/' in k or '/common/act_tbl_user_data/' in k or '/common/user_data/' in k:return True
    return any(k.endswith(f'/00/user_data/em133_00_{name}_data.user.2') for name in PERSONAL)
def normalize(k):
    return k.split('/')[-1].split('.')[0].removeprefix('em133_').removeprefix('00_')
def sources(run):
    base=run/'rsz'
    keys=[k.removeprefix('natives/nsw/') for k in LIST.read_text(encoding="utf8").splitlines() if selection(k.removeprefix('natives/nsw/'))]
    assert len(keys)==len(set(keys))
    missing=[p for p in keys if not (base/p).exists()]
    if missing:
        for k,raw in sb.read_dump(sb.DUMP,missing).items():sb.write(base/k,raw)
    path=run/'brain'
    path.mkdir(exist_ok=True)
    names={}
    for k in keys:
        tag=normalize(k)
        if tag in names:raise ValueError((tag,names[tag],k))
        names[tag]=k
        cache=path/(tag+'.json')
        if not cache.exists():
            rows=parse_graph(base/k)
            cache.write_text(json.dumps(rows,ensure_ascii=False,default=str),encoding='utf8')
    (path/'_sources.json').write_text(json.dumps(names,indent=2),encoding='utf8')
    return names
if __name__=='__main__':
    run=check(sys.argv[1])
    print('RSZ',len(sources(run)))
