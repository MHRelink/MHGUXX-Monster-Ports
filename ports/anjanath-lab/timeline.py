"""Read collision, shell, FX and Wwise markers from each individual source clip."""
from sources import *
from iceborne import Model, Motions, Contacts, read_timl_data_bytes, TIMELINE_PARAMETER_LABELS, DATATYPE_HASH_LABELS
from collections import Counter
import re
import math


def tracks(raw, action):
    if not action.header.timl_offset:
        return []
    d = read_timl_data_bytes(raw,data_offset=action.header.timl_offset,entry_id=action.id)
    out=[]
    for block in d.types:
        k=block.timeline_parameter_hash
        ts={}
        for t in block.transforms:
            key=DATATYPE_HASH_LABELS.get(t.datatype_hash,hex(t.datatype_hash))
            ts[key]=[(float(k.frame_timing),k.value) for k in t.keyframes]
        out.append((TIMELINE_PARAMETER_LABELS.get(k,hex(k)),ts))
    return out


def at(ts,name,t,default=0):
    return next((v for f,v in reversed(ts.get(name,[])) if f<=t),default)


def events(raw,a):
    audio=[]
    shell=[]
    fx=[]
    other={}
    for typ,ts in tracks(raw,a):
        if typ=="ShellMultiCreate":
            for f,v in ts.get("mTrigger",[]):
                for bit in range(32):
                    if v&(1<<bit):
                        shell.append((f,at(ts,f"Index {bit:02}",f,-1)))
        elif typ.startswith("nWwiseTimeline::Event"):
            mode="mTrigger" if "mTrigger" in ts else "mFlag"
            old=0
            for f,v in ts.get(mode,[]):
                change=v if mode=="mTrigger" else v^old
                for bit in range(32):
                    if change&(1<<bit):
                        on=bool(v&(1<<bit))
                        code=chr(bit+65)
                        key="ReqNo "+code if mode=="mTrigger" else ("ReqNo(On) " if on else "ReqNo(Off) ")+code
                        req=at(ts,key,f,-1)
                        audio.append((f,req,typ.split("Event")[-1],bit,int(on)))
                old=v
        elif typ.startswith("EffectParameter"):
            for name,values in ts.items():
                if name.startswith("KeyFrame"):
                    for f,v in values:
                        if v:
                            fx.append((f,at(ts,"WorkNo"+name[8:],f,-1)))
        elif typ not in ("CollisionTimelineObject","nWwiseTimeline::GameParameter"):
            other[typ]={k:v for k,v in ts.items() if any(x for _,x in v)}
    return dict(audio=sorted(audio),shell=sorted(shell),fx=sorted(fx),extra=other)


def read_inputs(folder):
    model=Model(folder/"mod/em100_00.mod3")
    return model,Motions(folder,100,model),Contacts(folder/"collision/em100.col",model)


def analyze(folder,run):
    model,mt,c=read_inputs(folder)
    table={}
    for p in sorted((folder/"mot").glob("em100_??/em100_??.lmt")):
        bank=int(p.stem[-2:])
        try:mt.lookup(bank,0)
        except ValueError:pass
        raw,actions=mt.banks[bank]
        for i,a in actions.items():
            k=f"{bank}.{i}"
            try:w=mt.windows(bank,i)
            except ValueError as ex:
                w=dict(error=str(ex))
            table[k]=dict(frames=a.header.frame_count,windows=w,**events(raw,a))
    write(run/"motions.json",json.dumps(table,default=str,ensure_ascii=False).encode())
    return table


if __name__=="__main__":
    run=Path(sys.argv[1])
    motions=analyze(run/"ice"/PREFIX,run)
    print(len(motions),Counter(x.split(".")[0] for x in motions), Counter(k for v in motions.values() for k in v["extra"]).most_common(19))
