"""Switch-specific action variation and motion override inputs for the local converter."""
import json
import math
import struct
from .inputs import inputs

TUNE='enemy/em133/common/user_data/em133_actiontune_data.user.2'
PACK='enemy/em133/00/user_data/em133_00_motion_pack.user.2'
ACTION=1175005235
VARIANT=531757233
ROOT=766032359

def decode(buf):
    """The PC field listing stops at the ID. Switch adds five counted parameter lists."""
    base=buf.index(b'RSZ\0')
    version,objects,count,extern,_,table,start,_=struct.unpack_from('<5I3Q',buf,base+4)
    assert version==16 and objects==1 and extern==0 and 1<count<=4096
    types=[struct.unpack_from('<I',buf,base+table+8*j)[0] for j in range(count)]
    assert types[0]==0 and types[-1]==ROOT and set(types[1:-1])=={ACTION,VARIANT}
    cursor=base+start
    def word(fmt='I'):
        nonlocal cursor
        x=struct.unpack_from('<'+fmt,buf,cursor)[0]
        cursor+=4
        return x
    def refs(kind):
        n=word()
        assert n<count
        ids=[word() for _ in range(n)]
        assert all(0<j<i and types[j]==kind for j in ids)
        return ids
    actions={};variants={};out={}
    for i,kind in enumerate(types[1:],1):
        if kind==ACTION:
            act=word()
            ids=refs(VARIANT)
            actions[i]=(act,dict(variants[x] for x in ids))
            assert len(actions[i][1])==len(ids)
        elif kind==VARIANT:
            variation=word()
            n=word()
            assert n<32
            params={word():word('f') for _ in range(n)}
            assert len(params)==n and all(math.isfinite(x) for x in params.values())
            assert word()==word()==0
            n=word()
            assert n<=4
            for _ in range(n):
                key=word()
                cursor=(cursor+15)&~15
                params[key]=tuple(word('f') for _ in range(4))
            n=word()
            assert n<=4
            for _ in range(n):
                key=word()
                params[key]=word()
            variants[i]=variation,params
        else:
            # No catch or terrain list in this table. IDs after attack skip the catch category.
            for cat in (0,1,2,3,4,6,7,8,9,10):
                for j in refs(ACTION):
                    act,entries=actions[j]
                    assert (cat,act) not in out
                    out[cat,act]=entries
    assert cursor==len(buf) and len(out)==len(actions)
    assert sum(map(len,out.values()))==len(variants)
    return out

def overrides(run,brain):
    from think_data import parse_graph
    packs=parse_graph(inputs(run,[PACK])[PACK])
    packs={v['_hashId']:[(packs[i][1]['_bankId'],packs[i][1]['_motionId']) for i in v['_motionDataInfoList']]
           for k,v in packs.values() if k.endswith('MotionPackInfo')}
    data=brain('action_overwrite_data')
    get=lambda i:data[str(i)][1]
    info={}
    for cat,ref in enumerate(list(data.values())[-1][1]['_actOverWriteCategoryInfoList']):
        for act in get(ref)['_actionInfoList']:
            a=get(act)
            for sid in a['_actSetInfoList']:
                ov=get(sid);ret={}
                for rid in ov['_motionOverWriteInfoList']:
                    motion=get(rid)
                    props={}
                    for param in motion['_motionOverWriteParamList']:props.update(get(param))
                    for ms in packs.get(motion['_motionPackID'],[]):
                        ret[ms]=props
                info[cat,a['_actionUniqueId'],ov['_uniqueId']]=ret
    return info

def load(run,brain):
    local=run/'rsz'/TUNE
    if not local.exists():local=inputs(run,[TUNE])[TUNE]
    tune=decode(local.read_bytes())
    ow=overrides(run,brain)
    st=brain('runtime_unique_stance_data')
    stance={(c['_category'],v['_actionNo']):(v['_startStance'],v['_endStance'])
            for k,c in st.values() if k.endswith('.CategoryData')
            for i in c['_actionList'] for v in [st[str(i)][1]]}
    data=brain('action_param_data')
    cost={(c['_actCategory'],v['_actionNo']):v['_subStaminaPoint']
          for k,c in data.values() if k.endswith('.ActionCategoryInfo')
          for i in c['_actionInfoList'] for v in [data[str(i)][1]]}
    return tune,ow,stance,cost
