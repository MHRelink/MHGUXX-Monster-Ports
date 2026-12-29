"""Compile just the nonmusic Iceborne em100 WWEV events reached by this combat set.
The original 48 kHz mono sources stay local. Runtime pages fit the Relink asset reader.
"""
import os
from sources import *
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from collections import Counter
import xml.etree.ElementTree as ET
import subprocess, struct, wave, math, re
import numpy as np
from acoustics import Spatial

AUDIO = Path(os.environ.get("MHGU_TOOLS", ROOT/".tools")) / "mhw_audio_tools"
VG = AUDIO/"vgmstream-r2168/vgmstream-cli.exe"
WW = AUDIO/"wwiser-master/wwiser.py"
LIMIT = 8*1024*1024
BANKS = ("em100_se","em100_vo","em_cmn")


def banks(run):
    path=run/'ice/sound/wwise/windows'
    for tag,group in [('banks',BANKS[:2]),('common',BANKS[2:])]:
        if (run/f'{tag}.xml').exists():continue
        subprocess.run([sys.executable,'-B',str(WW),*[str(path/(s+'.nbnk')) for s in group],
                        '-d','xml','-dn',str(run/tag)],check=True,cwd=run,stdout=subprocess.DEVNULL)
    nodes={}
    media={}
    for name in BANKS:
        data=(path/(name+'.nbnk')).read_bytes()
        p=0
        chunks={}
        while p<len(data):
            key,n=struct.unpack_from('<4sI',data,p)
            p+=8
            chunks[key]=data[p:p+n]
            p+=n
        if p!=len(data):raise ValueError(name)
        for key,offset,size in struct.iter_unpack('<III',chunks[b'DIDX']):
            payload=chunks[b'DATA'][offset:offset+size]
            if len(payload)!=size or payload[:4]!=b'RIFF':raise ValueError(key)
            if key in media and media[key][1]!=payload:raise ValueError("Media collision")
            media[key]=(name,payload)
    for name in ('banks','common'):
        root=ET.fromstring(b'<banks>'+(run/(name+'.xml')).read_bytes()+b'</banks>')
        for n in root.iter('object'):
            uid=next((int(f.get('value'))for f in n.findall('field')if f.get('name')=='ulID'),None)
            if uid is not None:nodes[uid]=n
    return nodes,media


def event_records(run):
    data=(run/'ice/sound/em/em100.wwev').read_bytes()
    if data[:8]!=b'WWEV\x13\0\0\0':raise ValueError("WWEV version")
    off=16
    for _ in range(4):off=data.index(0,off)+1
    ww={}
    for _ in range(struct.unpack_from('<I',data,8)[0]):
        request,bone,event=struct.unpack_from('<HhI',data,off)
        if event:
            col,spl=struct.unpack_from("<hh",data,off+16)
            ww[request]=(event,bone,col,spl)
        off=data.index(0,off+128)+1
    return ww


def events(run):
    return {r:t[:2] for r,t in event_records(run).items()}


def voice_origin(run,keys):
    table=event_records(run)
    if {table[k][3] for k in keys if table[k][1]==254}!={2000}:
        raise ValueError("Unexpected WWSPL reference")
    d=(run/'ice/sound/em/wwspl/em100.wwspl').read_bytes()
    magic,version,count,_=struct.unpack_from('<4s3I',d)
    if magic!=b'WSPL' or version!=3 or len(d)!=16+96*count:
        raise ValueError("Unexpected WWSPL format")
    row,=[a for a in struct.iter_unpack("<2i22f",d[16:]) if a[0]==2000]
    if row[1]!=2 or row[4] or row[8] or abs(math.hypot(row[9],row[10])-1.)>1e-4:
        raise ValueError("Expected a centered em100 source")
    return "static const float "+",".join(f"voice_{name}={value:.8f}f"
            for name,value in zip(("offset_y","offset_z","axis_y","axis_z"),(row[5],row[6],row[9],row[10])))+";\n"


def fields(n,key):
    return [int(f.get('value'))for f in n.iter("field")if f.get("name")==key]


def field(n,key,default=0):
    return next(iter(fields(n,key)),default)


def props(n):
    values=[0.]*7
    for o in n.iter("object"):
        typ=o.get('name','')
        if not typ.startswith("AkPropBundle<"):continue
        k=None
        for f in o.iter('field'):
            name=f.get('name')
            if name=='pID':k=int(f.get('value'))
            elif k in (0,2,59) and name in ('pValue','min','max'):
                pos={0:0,2:3,59:6}[k]+{'pValue':0,'min':1,'max':2}[name]
                if pos>=len(values):raise ValueError("unexpected property range")
                value=float(f.get('value'))
                if not math.isfinite(value):raise ValueError("invalid sound property")
                values[pos]+=value
    return values


class Graph:
    def __init__(self,nodes,media,surface=None):
        self.surface=surface or {}
        self.nodes=nodes
        self.media=media
        self.indices={}
        self.objects=[]
        self.edges=[]
        self.sounds=[]
        self.stack=[]
        self.switches={}
        self.spatial=Spatial(nodes)

    def add(self,uid):
        if uid in self.stack:raise ValueError(f"cycle {uid}")
        if uid in self.indices:return self.indices[uid]
        self.stack.append(uid)
        n=self.nodes[uid]
        name=n.get("name")
        gain=props(n)
        children=[]
        weights=[]
        sample=profile=0
        mode=0
        avoid=0
        if name=='CAkSound':
            key=field(n,'sourceID')
            if key not in self.media:raise ValueError(f"not a local bank sample {uid} {key}")
            if key not in self.sounds:self.sounds.append(key)
            sample=self.sounds.index(key)
            profile=self.spatial.for_sound(uid)
        elif name=='CAkEvent':
            children=fields(n,'ulActionID')
        elif name=='CAkActionPlay':
            children=[field(n,'idExt')]
            # The ancestors before the directly addressed object contribute gain,
            # never additional sibling voices.
            parent=field(self.nodes[children[0]],'DirectParentID')
            seen=set()
            while parent and parent in self.nodes:
                if parent in seen:raise ValueError("cycle in mixer parent list")
                seen.add(parent)
                gain=[a+b for a,b in zip(gain,props(self.nodes[parent]))]
                parent=field(self.nodes[parent],'DirectParentID')
        elif name=='CAkSwitchCntr':
            default=field(n,'ulDefaultSwitch')
            packages={field(o,'ulSwitchID'):fields(o,'NodeID')for o in n.iter('object')if o.get('name')=='CAkSwitchPackage'}
            branch=self.surface.get(field(n,'ulGroupID'))
            if branch in packages:default=branch
            children=packages[default]
            self.switches[uid]=(field(n,'ulGroupID'),default)
        elif name=='CAkLayerCntr':
            children=fields(n,'ulChildID')
        elif name=='CAkRanSeqCntr':
            mode=2 if field(n,'eMode') else 1
            avoid=field(n,'wAvoidRepeatCount')
            if avoid>1 or field(n,'eRandomMode'):raise ValueError('Unsupported playlist history')
            children=fields(n,'ulPlayID') or fields(n,'ulChildID')
            if field(n,'_bIsUsingWeight') or field(n,'bIsUsingWeight'):weights=fields(n,'weight')
            if field(n,'bIsContinuous'):raise ValueError(f"continuous container {uid} requires a stop")
        else:
            raise ValueError(f"unhandled action {name}")
        if name!='CAkSound' and not children:raise ValueError(f"empty event {uid}")
        sub=[self.add(i)for i in children]
        first=len(self.edges)
        if weights and len(weights)!=len(sub):raise ValueError("bad Wwise playlist")
        self.edges.extend(zip(sub,weights or [1]*len(sub)))
        index=len(self.objects)
        self.objects.append((first,len(sub),sample,mode,avoid,profile,*gain))
        self.indices[uid]=index
        self.stack.pop()
        return index


def decode(work,uid,media):
    path=work/(str(uid)+'.wav')
    if not path.exists():
        source=path.with_suffix('.wem')
        write(source,media[uid][1])
        subprocess.run([str(VG),'-o',str(path),str(source)],check=True,stdout=subprocess.DEVNULL,
                       cwd=work,creationflags=subprocess.CREATE_NO_WINDOW)
    with wave.open(str(path),'rb')as h:
        if (h.getsampwidth(),h.getframerate(),h.getnchannels())!=(2,48000,1):raise ValueError(uid)
        data=h.readframes(h.getnframes())
    if len(data)>LIMIT or not len(data):raise ValueError("pcm bounds")
    return data


def jet_routes(run,graph):
    """Pair each jet with its authored stop target, fade and emitter distance.

    A play action can start a burst and a sustained layer together. Only the
    branch named by ActionStop is released, not the whole event or actor.
    """
    from sound_markers import JET_STOP
    requests=event_records(run)
    wwspl=(run/'ice/sound/em/wwspl/em100.wwspl').read_bytes()
    origins={row[0]:row for row in struct.iter_unpack('<2i22f',wwspl[16:])}
    for req,stop in sorted(JET_STOP.items()):
        play,_,_,spl=requests[req]
        stop_event,_,_,stop_spl=requests[stop]
        origin=origins[spl]
        if (stop_spl!=spl or spl not in (4501,4505) or origin[1]!=(5 if spl==4501 else 2)
                or origin[4] or origin[5] or not 0.<origin[6]<=3000. or origin[10]!=1.):
            raise ValueError(('Unexpected jet origin',req,spl))
        key,=fields(graph.nodes[stop_event],'ulActionID')
        action=graph.nodes[key]
        target=field(action,'idExt')
        if (action.get('name')!='CAkActionStop' or field(action,'eFadeCurve')!=4
                or fields(action,'pID')!=[16] or not 0<field(action,'pValue')<=3000
                or target not in [field(graph.nodes[k],'idExt') for k in fields(graph.nodes[play],'ulActionID')]):
            raise ValueError(('Unexpected jet release',req,stop,target))
        yield req,stop,graph.indices[target],origin[6],field(action,'pValue')*.001


def make(run,dest='candidate'):
    nodes,media=banks(run)
    requests=events(run)
    payload=json.loads((run/'profile.json').read_bytes())
    from sound_markers import surface
    keys=sorted({r for i,f,r,*_ in payload['audio']}|set(payload['break_audio']))
    graph=Graph(nodes,media,surface(run))
    mapping=[]
    for r in keys:
        event,bone=requests[r]
        mapping.append((r,graph.add(event),bone))
    from sound_routing import Routing
    routing=Routing(run,graph,WW)
    work=run/'pcm'
    work.mkdir(exist_ok=True)
    pages=[bytearray()]
    samples=[]
    stats=[]
    with ThreadPoolExecutor(max_workers=4)as pool:
        for key,pcm in zip(graph.sounds,pool.map(lambda k:decode(work,k,media),graph.sounds)):
            if len(pages[-1])+len(pcm)>LIMIT:pages.append(bytearray())
            samples.append((len(pages)-1,len(pages[-1])//2,len(pcm)//2))
            pages[-1].extend(pcm)
            y=np.frombuffer(pcm,'<i2').astype('f')/32768
            stats.append((key,media[key][0],round(len(y)/48000.,3),round(float(np.sqrt(np.mean(y*y))),5)))
    out=run/dest/'runtime_mods/anjanath-lab/audio'
    for i,b in enumerate(pages):write(out/f'{i:02d}.pcm',b)
    def array(typ,name,rows):
        return 'static const '+typ+' '+name+'[] = {\n'+''.join(
           '{'+','.join(f'{value:.6f}f'if isinstance(value,float)else str(value)for value in row)+'},\n'
           for row in rows)+'};\n'
    rows=[(*row,*routing.leaf.get(i,(0.,0.,0.,0,0)))for i,row in enumerate(graph.objects)]
    routes=list(jet_routes(run,graph))
    code=voice_origin(run,keys)+array('SampleRef','clips_pcm',samples)+array('SoundNode','sound_nodes',rows)
    code+=array('JetRoute','jet_routes',routes)
    code+=routing.emit(run)
    code+=array('AirPoint','air_points',graph.spatial.points)+array('Profile','sound_profiles',graph.spatial.profiles)
    wwev=event_records(run)
    # A ground collision stays at the point of impact as the foot lifts.
    dispatch=[(*row,int(wwev[row[0]][2]>=0)) for row in mapping]
    code+=array('AudioEdge','sound_edges',graph.edges)+array('Request','sound_requests',dispatch)
    code+='static const uint32_t page_sizes[]={'+','.join(str(len(x))for x in pages)+'};\n'
    write(run/'gen/banks.inc',code.encode())
    summary=dict(timeline=len(payload['audio']),requests=len(mapping),samples=len(samples),
                 events=len({requests[k][0]for k in keys}),nodes=len(graph.objects),
                 banks=Counter(item[1]for item in stats),pages=list(map(len,pages)),spatial=graph.spatial.report(),
                 switches=graph.switches,jet_routes=routes)
    print({k:v for k,v in summary.items()if k!='switches'})
    print("Actor routes",dict(routing.totals))
    write(run/'audio-report.json',json.dumps(dict(**summary,routing=routing.report(),
                                              clips=stats,events_by_request=mapping),indent=1).encode())


if __name__=="__main__":
    make(Path(sys.argv[1]),'delivery'if '--release'in sys.argv else 'candidate')
