"""Compile em100's active positioning controls from its own source banks.

init.nbnk is only routing metadata. Never export a bank, game bus audio, or
an unrelated event. The private mixer owns the output of just one actor.
"""
from pathlib import Path
from collections import Counter
import sys, struct, math, json, subprocess
import xml.etree.ElementTree as ET
from acoustics import get


def objects(n,name):
    return [u for u in n.iter('object') if u.get('name')==name]


def integer(n,key,fallback=0):
    return int(get(n,key,fallback))


def props(n,key):
    result=0.
    for o in n.iter('object'):
        if not o.get('name','').startswith('AkPropBundle<'):continue
        prop=None
        for f in o.iter('field'):
            if f.get('name')=='pID':prop=int(f.get('value'))
            elif prop==key:
                if f.get('name') in ('min','max'):raise ValueError('Unexpected random filter/volume')
                if f.get('name')=='pValue':result+=float(f.get('value'))
    if not math.isfinite(result):raise ValueError('Invalid mixer property')
    return result


def chain(table,start,field):
    seen=set()
    while start:
        if start in seen or start not in table:raise ValueError(('Bad mixer link',start))
        seen.add(start)
        node=table[start]
        yield start,node
        start=integer(node,field)


def curve(node,gp,param,scale):
    match,=[n for n in objects(node,'RTPC') if integer(n,'RTPCID')==gp and integer(n,'ParamID')==param]
    pts=[(get(p,'From'),get(p,'To'),integer(p,'Interp'))for p in objects(match,'AkRTPCGraphPoint')]
    if (len(pts)!=integer(match,'ulSize') or integer(match,'eScaling')!=scale or not pts or
        any(not (math.isfinite(x) and math.isfinite(y) and i in (4,9))for x,y,i in pts) or
        any(a[0]>=b[0]for a,b in zip(pts,pts[1:]))):
        raise ValueError(('Unsupported control',gp,param))
    return pts


def static_value(points,x):
    prev=points[0]
    for nxt in points[1:]:
        if x<nxt[0]:
            if x<=prev[0] or prev[2]==9:return prev[1]
            return prev[1]+(nxt[1]-prev[1])*(x-prev[0])/(nxt[0]-prev[0])
        prev=nxt
    return prev[1]


def routing(run,ww):
    raw=run/'ice/sound/wwise/windows/init.nbnk'
    buf=raw.read_bytes()
    off=0
    while off<len(buf):
        name,size=struct.unpack_from('<4sI',buf,off)
        if name in (b'DATA',b'DIDX'):raise ValueError('Expected routing metadata only')
        off+=size+8
    if off!=len(buf):raise ValueError('Truncated init bank')
    path=run/'routing.xml'
    if not path.exists() or path.stat().st_mtime_ns<raw.stat().st_mtime_ns:
        subprocess.run([sys.executable,'-B',str(ww),str(raw),'-d','xml','-dn',str(run/'routing')],
                       check=True,cwd=run,stdout=subprocess.DEVNULL)
    src=ET.fromstring(b'<routing>'+path.read_bytes()+b'</routing>')
    bus={}
    for obj in src.iter('object'):
        for f in obj.findall('field'):
            if f.get('name')=='ulID':bus[int(f.get('value'))]=obj
    defaults={integer(n,'RTPC_ID'):(get(n,'fValue'),integer(n,'eBindToBuiltInParam'))
              for n in objects(src,'RTPCRamping')}
    return bus,defaults


def linear(db):
    return 10.**(.05*db)


def cfloat(v):
    if not math.isfinite(v):raise ValueError('Non-finite audio input')
    return f'{v:.9f}f'


def effect(buses,bus,slot,kind):
    src=buses[bus]
    flags=integer(src,'bitsFXBypass')
    slots=[int(f.get('value'))for f in src.iter('field') if f.get('name')=='uFXIndex']
    effects=[int(f.get('value'))for f in src.iter('field') if f.get('name')=='fxID']
    fx=buses[dict(zip(slots,effects,strict=True))[slot]]
    if flags&(1<<slot) or flags&16 or integer(fx,'fxID')!=kind:
        raise ValueError(('Unexpected or bypassed insert',bus,slot))
    return fx


class Routing:
    def __init__(self,run,graph,ww):
        self.graph=graph
        self.buses,self.defaults=routing(run,ww)
        self.controls={}
        self.points=[]
        self.totals=Counter()
        self.routes={}
        # The V1 spatial mix already applies the source attenuation curve.
        # Every active user send references that exact same curve.
        for uid in set(graph.spatial.sounds.values()):
            data=graph.nodes[uid]
            if integer(data,'curveToUse[2]')!=integer(data,'curveToUse[0]'):
                raise ValueError('Need a different user-send attenuation curve')
        common=graph.nodes[381311975]
        foot=graph.nodes[413497145]
        cry=graph.nodes[240328931]
        self.add('bearing',curve(common,1198277404,0,2))
        self.add('step_gain',curve(foot,3634656847,0,2))
        self.add('step_tune',curve(foot,3634656847,2,0))
        self.add('timeline_volume',curve(common,1993422278,0,2))
        self.add('far_send',curve(cry,201551433,40,2))
        if self.defaults[1198277404][1]!=2 or self.defaults[201551433][1]!=1:
            raise ValueError('Expected azimuth and distance')
        self.step=self.defaults[3634656847][0]
        # Normal-size individual and open arena. Do not infer obstruction,
        # room IDs or a size multiplier from GU's animation playback speed.
        if self.defaults[3174500655]!=(100.,0) or self.defaults[3258308007]!=(0.,6):
            raise ValueError('Unsupported base size or occlusion')
        if self.defaults[1993422278][0]!=0.:raise ValueError('Unexpected volume control default')
        self.ambient=1.+static_value(curve(common,1993422278,0,2),0.)
        self.dry_db=props(self.buses[3565948111],5)
        self.trim=1.
        self.master=effect(self.buses,3803692087,1,0x006e0003)
        self.limits=[get(self.master,k)for k in ('RTPC.fThreshold','RTPC.fRatio','NonRTPC.fLookAhead',
                                                'RTPC.fRelease','RTPC.fOutputLevel')]
        if not integer(self.master,'NonRTPC.bChannelLink'):raise ValueError('Expected linked stereo limiter')
        # The default mix mode bypasses the stock three-band EQ at slot 1.
        # The active proprietary insert in slot 0 has no Relink equivalent.
        bypass=curve(self.buses[663741797],496342031,30,0)
        if static_value(bypass,self.defaults[496342031][0])!=1.:raise ValueError('Unexpected bus EQ state')
        self.room_keys=(3015692424,4211281422)
        self.rooms=[self.room(uid)for uid in self.room_keys]
        self.leaf={}
        for uid in graph.spatial.sounds:
            self.leaf[graph.indices[uid]]=self.route(uid)

    def add(self,name,pts):
        self.controls[name]=(len(self.points),len(pts))
        self.points.extend(pts)

    def room(self,uid):
        n=self.buses[uid]
        if not integer(n,'bitsFXBypass')&1:raise ValueError('Expected RoomVerb bypass')
        fx=effect(self.buses,uid,1,0x00730003)
        bus_db=sum(props(node,5) for _,node in chain(self.buses,uid,'OverrideBusId'))
        rt,hf,pre,wet,dry=[get(fx,k) for k in ('RTPC.fReverbTime','RTPC.fHFRatio',
                  'NonRTPC.fPreDelay','RTPC.fWetLevel','RTPC.fDryLevel')]
        taps=[float(f.get('value'))for f in fx.iter('field')if f.get('name')=='RTPC.fDelayTime']
        exact=bool(integer(fx,'NonRTPC.uDelayLengthsMode'))
        if not exact:
            # The bank requests built-in delays without storing the lengths.
            # Spread prime-valued sample lengths across the same interval.
            taps=[x/48. for x in (757,823,877,941,977,1031,1103,1151,1193,1223,1277,1301)]
        if len(taps)!=12 or integer(fx,'NonRTPC.uNumberOfDelays')!=12:raise ValueError('Delay count')
        return dict(id=uid,rt60=rt,hf=hf,pre=pre,wet_db=wet,dry_db=dry,route_db=bus_db,taps=taps,explicit=exact)

    def route(self,uid):
        path=list(chain(self.graph.nodes,uid,'DirectParentID'))
        if path[-1][0]!=381311975:raise ValueError('Unrecognized combat root')
        out=next(integer(n,'OverrideBusId')for _,n in path if integer(n,'OverrideBusId'))
        if out not in self.routes:
            buses=dict(chain(self.buses,out,'OverrideBusId'))
            if (not {3565948111,663741797,3803692087}<=buses.keys() or
                abs(sum(props(n,5)for n in buses.values())-self.dry_db)>.0001):
                raise ValueError('Unexpected source volume')
            self.routes[out]=list(buses)
        lp,hp=[sum(props(n,k)for _,n in path)for k in (3,4)]
        if not (0<=lp<=100 and 0<=hp<=100):raise ValueError('Invalid inherited tone')
        # An empty, explicit override silences the inherited sends.
        nearest=next((n for _,n in path if integer(n,'bOverrideUserAuxSends')),path[-1][1])
        aux=[int(f.get('value')) for f in nearest.iter('field')if f.get('name')=='auxID']
        if any(aux[2:]) or any(a and a!=b for a,b in zip(aux,self.room_keys)):
            raise ValueError('Unexpected aux routing')
        send=0.
        far=0
        if aux and aux[0]:
            send=1.+static_value(curve(nearest,1394608491,39,2),self.defaults[1394608491][0])
        if len(aux)>1 and aux[1]:
            if curve(nearest,201551433,40,2)!=self.points[self.controls['far_send'][0]:]:
                raise ValueError('Unexpected near/far control')
            far=1
        step=int(any(i==413497145 for i,_ in path))
        self.totals.update(dict(lpf=int(lp>0),hpf=int(hp>0),step=step,near=int(send>0.),far=far))
        return lp,hp,send,far,step

    def emit(self,run):
        def values(seq):return ','.join(cfloat(x)for x in seq)
        cfg='static const RmPcmMixConfigV1 mixer_config={\n'
        cfg+='    .base={.size=sizeof(RmPcmMixConfigV1),.op=RM_PCM_SET_MIX},\n'
        cfg+='    '+values(self.limits)+',.room={\n'
        for r in self.rooms:
            cfg+='      {'+values([r['rt60'],r['hf'],r['pre'],linear(r['wet_db'])])+',{'+values(r['taps'])+'}},\n'
        cfg+='    }};\n'
        (run/'gen/mixer.inc').write_text(cfg,'ascii',newline='\n')
        code='static const AirPoint rtpc_points[]={\n'
        for x,y,j in self.points:code+='    {'+values([x,y])+','+str(j)+'},\n'
        code+='};\n'
        for key,(i,count) in self.controls.items():
            code+=f'static const Control rtpc_{key}={{{i},{count}}};\n'
        code+=f'static const float step_default={cfloat(self.step)},base_gain={cfloat(self.ambient)};\n'
        code+=f'static const float route_gain={cfloat(linear(self.dry_db))},fallback_trim={cfloat(linear(self.limits[-1]))};\n'
        code+='static const float aux_gain[]={'+values(linear(r['route_db'])for r in self.rooms)+'};\n'
        code+='static const float aux_direct[]={'+values(linear(r['dry_db']) if r['dry_db']>-96. else 0. for r in self.rooms)+'};\n'
        return code

    def report(self):
        return dict(leaf=len(self.leaf),controls=self.controls,points=self.points,layers=dict(self.totals),
                    paths=self.routes,rooms=self.rooms,dry_db=self.dry_db,ambient=self.ambient,
                    step_default=self.step,linked_limiter=self.limits,default_eq_bypassed=True)
