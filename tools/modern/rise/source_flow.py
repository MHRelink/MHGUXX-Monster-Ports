"""Read only the shared hold and release graph from a local Switch dump."""
import os
from pathlib import Path
import struct, json
from sunbreak import DUMP, ROOT
from mhrs_pak import Pak
from file_handlers.pak.utils import filepath_hash
from file_handlers.motfsm.graph_model import MotfsmGraph
from file_handlers.motfsm.motfsm_file import MotfsmFile
REASY=Path(os.environ.get("MHGU_TOOLS", ROOT/".tools")) / "reasy-8c35b7c"
def extract(dest,paths):
    keys={filepath_hash('natives/nsw/'+p):p for p in paths}
    found={}
    for pak in sorted(DUMP.glob('re_chunk_000.pak*')):
        if pak.suffix!='.pak':continue
        with pak.open('rb') as f:
            magic,ver,n=struct.unpack('<4sII',f.read(12))
            if magic!=b'KPKA' or ver!=4:raise ValueError(pak)
            for i,(k,) in enumerate(struct.iter_unpack('<4xQ36x',f.read(n*48))):
                if k in keys:found[keys[k]]=(pak,i)
    if set(found)!=set(paths):raise ValueError(set(paths)-set(found))
    rows=[]
    for p,(pak,i) in found.items():
        src=Pak(pak)
        try:data=src.data(i)
        finally:src.f.close()
        (dest/Path(p).name).write_bytes(data)
        rows.append(('natives/nsw/'+p,pak.name,i,len(data)))
    return rows

def parse(dest):
    name='longsword.motfsm2.43'
    info=extract(dest,['player/fsm/longsword/'+name])
    print(info)
    if info[0][2:]!=(43,2167548) or not info[0][1].endswith('patch_015.pak'):
        raise ValueError('Review the Long Sword overlay')
    buf=(dest/name).read_bytes()
    doc=MotfsmFile()
    doc.set_rsz_type_info_path(REASY/'source/resources/data/dumps/rszmhrise.json')
    doc.read(buf)
    doc.type_registry.get_type_info(0x320b4a45)['crc']='15902356'
    graph=MotfsmGraph(doc)
    start,at=struct.unpack_from('<QQ',buf,24)
    count,size=struct.unpack_from('<II',buf,48)
    assert at+36*size==len(buf)
    maps=dict(struct.iter_unpack('<Ii',buf[start:start+8*count]))
    def obj(a):
        if not a:return ['',{}]
        kind=a.class_name.split('.')[-1].replace('PlayerFsm2Action','').replace('PlayerFsm2Condition','')
        return [kind,{f.name:([getattr(x,'value',x) for x in f.data.values] if f.is_array else f.value)
                      for f in a.fields if f.name not in ('v1_GUID','v0_ID','v1_ID','v0_Enabled')}]
    rows=[]
    for i,n in enumerate(graph.nodes):
        acts=[]
        for ref in n.actions:
            a=doc.references.action(ref.id_hash,ref.ex_id)
            if a and not any(f.name=='v0_Enabled' and not f.value for f in a.fields):acts.append(obj(a))
        edges=[]
        for e in graph.outgoing[i]:
            if e.error:raise ValueError((i,e))
            if e.kind=='child':continue
            t=None
            if e.kind=='state':
                st=n.states[e.position]
                refs=st.mStates.values
                if st.TransitionMaps in maps:
                    _,flags,end,entry,blend=struct.unpack_from('<IIfff',buf,at+36*maps[st.TransitionMaps])
                    t=[end,entry,blend,flags]
            elif e.kind=='start': refs=n.transitions[e.position].mStartTransitionEvent.values
            else:refs=[]
            events=[obj(doc.references.object_instance('transition_events',x)) for x in refs]
            edges.append([e.target,e.kind,*obj(doc.references.object_instance('conditions',e.condition)),t,events])
        rows.append([graph.path(i),acts,edges])
    print(len(rows),len(graph.edges))
    (dest/'lsgraph.json').write_text(json.dumps(rows,default=str),encoding='utf8')
