"""Select MOTLIST528 sequence tracks by authored per-motion filter index.

The filter hash in an action is *not* the bit number. Each embedded MOT owns
one or more motion_append.EnemyMotSeqFilterData tables. Mirror aliases can
share the MOT and still select different bit numbers.
"""
from collections import defaultdict
import json
import struct
import numpy as np
from params.inputs import tables
from source import BANKS

def lookup(ml,bank,slot):
    raw=ml.data
    base=ml.motions[slot]['offset']
    start,=struct.unpack_from('<Q',raw,base+80)
    if not start:return {}
    data=memoryview(raw)[base+start:]
    offset,_,count=struct.unpack_from('<QQI',data)
    assert offset==32 and count<64,(bank,slot,offset,count)
    groups={}
    for i in range(count):
        addr,_,_,n,cls,key=struct.unpack_from('<QQIIII',data,offset+i*32)
        if cls!=0x4c8f1d17:continue
        assert n==2
        a,tag1,x=struct.unpack_from('<QII',data,addr)
        b,tag2,y=struct.unpack_from('<QII',data,addr+24)
        assert (tag1,tag2)==(909850620,1811859647) and x==y and 0<=x<=96
        ids=struct.unpack_from(f'<{x}I',data,a)
        names=struct.unpack_from(f'<{y}I',data,b)
        assert len(set(ids))==x and all(i<96 for i in ids)
        groups[key]=dict(zip(names,ids))
    if not groups:return {}
    code=13300000+1000*bank+slot
    if code in groups:return groups[code]
    # An alias can reference a shared payload without its own record.
    first=next(iter(groups.values()))
    assert all(row==first for row in groups.values()),(bank,slot,groups)
    return first

def enabled(t,mask):
    if '@filters' not in t:return True
    a,b,c,x,y,z=t['@filters']
    allow=a|(b<<32)|(c<<64)
    deny=x|(y<<32)|(z<<64)
    return (not allow or bool(allow&mask)) and not (deny&mask)

def select(events,mask):
    return {k:[t for t in ts if enabled(t,mask)] for k,ts in events.items()}

def paired(t,prop):
    keys=t[prop]
    assert len(keys)%2==0,(prop,keys)
    for j in range(0,len(keys),2):
        a,b=keys[j:j+2]
        yield j,int(a[0]),int(b[0])

def trajectory(path):
    step=np.diff(path,axis=0,prepend=path[0:1])
    y=np.radians(np.roll(path[:,3],1))
    x,z=step[:,0],step[:,2]
    return np.array([x*np.cos(y)-z*np.sin(y),z*np.cos(y)+x*np.sin(y),step[:,3]]).T

def resample(path,n):
    u=np.linspace(0,len(path)-1,n)
    return np.stack([np.interp(u,np.arange(len(path)),v) for v in path.T],axis=-1)

def tree_inputs(run,recipe):
    routes=json.loads((run/'pose_routes.json').read_bytes())['trees']
    tables={}
    for r in json.loads((run/'params/motions.json').read_bytes()):
        if r['reachable'] is False:continue
        for ctrl in r['controls']:
            if ctrl['source']=='NextNavi':
                # Arena navigation has a single unobstructed goal.
                ctrl=dict(source='Angle',values=dict(_maxAngL=180.,_maxAngR=180.))
            if ctrl['source'] not in ('Angle','TargetDistance'):continue
            for tree in {c['tree']for c in r['clips']if 'tree'in c}:
                group=list(dict.fromkeys((f['bank'],f['slot']) for f in r['clips'] if f.get('tree')==tree))
                if len(group)<2:continue
                assert len(group)<=3
                tables[r['category'],r['action'],tree]=ctrl,group
    look={}
    kinds={0:'Normal',1:'Move',4:'Attack',9:'Damage'}
    names={v.name:v for v in recipe}
    for v in json.loads((run/'bindings.json').read_bytes()):
        for name in dict.fromkeys(v['bound']):
            for k,tree in zip(names[name].keys,routes[name]):
                ext=tables.get((kinds[v['category']],v['action'],tree))
                if ext is None:continue
                ctrl,group=ext
                assert k in group
                look[name,k]=(ctrl,group)
    return look,{i for _,group in look.values() for i in group}

def array(kind,name,rows):
    def num(x):
        if isinstance(x,(float,np.floating)):
            assert np.isfinite(x)
            return f'{x:.6f}f'
        return str(int(x)) + ('u' if x>2147483647 else '')
    return f'static const {kind} {name}[]={{\n'+''.join('{'+','.join(map(num,row))+'},\n' for row in rows)+'};'

class Sequences:
    def __init__(self,run,mt,trees,originals):
        self.mt,self.trees,self.originals=mt,trees,originals
        self.keys=defaultdict(set)
        for v in json.loads((run/'bindings.json').read_bytes()):
            for name in [*v['bound'],*v['continuations'].values()]:
                if v['filter']: self.keys[name].add(v['filter'])
        self.extra={}
        files={i:f'enemy/em133/00/mot/additional/em133_00_{i:02d}.user.2' for i in BANKS}
        for bank,(_,data) in tables(run,files):
            for row in data.values():
                if '_motionId' in row:self.extra[bank,row['_motionId']]=row
        self.faces=[(0,)*5]
        self.steps=[];self.mixes=[(0,)*6];self.plans=[];self.cues=[]
        self.guides=[(0,)*9];self.track_log=[];self.seen=set()
        self.joints=[('EM_Laser',0,0,0),('EM_Laser',0,0,1),('EM_Laser',0,1,0)]
    def bind(self,bank,slot,events,name):
        table=lookup(self.mt.banks[bank],bank,slot)
        for key in self.keys[name]:
            if key in table:self.seen.add(key)
        yield 0,0,select(events,0)
        for key in sorted(self.keys[name]):
            if key in table:
                mask=1<<table[key]
                yield key,mask,select(events,mask)
    def observe(self,joint,x,y,z):
        p=(joint,x,y,z)
        if p not in self.joints:self.joints.append(p)
        return self.joints.index(p)
    def shots(self,ev,end):
        first=len(self.cues)
        for name,rows in ev.items():
            if not name.startswith('Em133_00_CreateEmShell') or name.endswith('001Track'):continue
            for t in rows:
                ranged=name.endswith(('RangeTrack','002Track'))
                prefix='_RangeShellTrackBaseParam.' if ranged else '_ShellTrackBaseParam.'
                key='_ShellID' if '_ShellID' in t else '_shellID'
                times=t[key]
                for i,(sample,kind,_) in enumerate(times):
                    if sample>end or (ranged and i%2):continue
                    code={'SpreadingFrostBless_Front':10,'OmniDirectionalFrostBless':11,
                          'Upper_Crack_Reverse':0,'Upper_Crack':16,
                          'ArmHammer_GroundUplift':8,'BlessMoonsault_Bless':1}[kind]
                    stop=int(times[i+1][0]) if ranged else int(sample)+1
                    joint=prefix+'_JointInfo.'
                    bone=t[joint+'JointName'][i][1]
                    pos=[t[joint+'_Offset.'+axis][i][1] for axis in 'xyz']
                    anchor=self.observe(bone,*pos)
                    tired=t[prefix+'_TiredCreateDisable'][i][1]
                    self.cues.append((int(sample),stop,code,int(tired),anchor))
        return first,len(self.cues)
    def blend(self,name,key,path):
        if (name,key) not in self.trees:return 0,0,0,0
        ctrl,group=self.trees[name,key]
        n=len(path);original=len(self.originals[key][1])
        poses=[self.originals[k][1] for k in group]
        if ctrl['source']=='Angle':
            # When two poses are listed in reverse (hunt walk), normalize by
            # their measured facing change. Leave neutral lateral cycles alone.
            poses.sort(key=lambda p:abs(p[-1,3]))
            if abs(poses[-1][-1,3]-poses[0][-1,3])<25:return 0,0,0,0
            mode=1;limit=np.sign(poses[-1][-1,3]-poses[0][-1,3])*max(ctrl['values']['_maxAngL'],ctrl['values']['_maxAngR'])
        else:
            mode=2;limit=0
        roots=[trajectory(resample(p,original)[:n]) for p in poses]
        count=len(roots)
        return mode,count,limit,roots
    def phase(self,name,bank,slot,path,events,offset):
        key=bank,slot
        mode,count,limit,roots=self.blend(name,key,path)
        start=len(self.plans);end=len(path)-1
        for sel,mask,ev in self.bind(bank,slot,events,name):
            rows=[r.copy() for r in roots] if mode else [trajectory(path)]
            speed=np.ones(end+1);turn=np.zeros(end+1);bias=np.zeros(end+1)
            face=np.zeros(end+1,dtype=int);bits=np.zeros(end+1,dtype=int)
            for t in ev.get('EnemyRefreshTargetPosTrack',[]):
                for f,_,_ in t['_NormalTrackBaseParam._LoopExecute']:
                    if int(f)<=end:bits[int(f)]|=1
            for t in ev.get('EnemyCameraProductionTrack_Vibration',[]):
                for i,(f,shake,_) in enumerate(t['_DataIndex']):
                    assert shake in ('Index00','Index01') and not t['_JointName'][i][1]
                    if f<=end:
                        bits[int(f)]|=64 if shake=='Index00' else 128
                        if t['_IsVibrationPlayerFly'][i][1]:bits[int(f)]|=256
            for t in ev.get('EnemyEyeCloseTrack',[]):
                for _,a,z in paired(t,'_RangeTrackBaseParam._AdjustRange'):
                    bits[a:z+int(z>=end)]|=512
            for t in ev.get('EnemyNoDamageReactionTrack',[]):
                prop='_IgnoreNoDamageReactionFlags'
                for i,a,z in paired(t,prop):
                    assert t[prop][i][1]=='MarionetteStart, FallTrap, ShockTrap, Die'
                    bits[a:z]|=2
            for t in ev.get('EnemyMultiPartsVitalBehaviorTrack',[]):
                for i,a,z in paired(t,'_DamageBehavior'):
                    assert t['_MultiPartsDamageId'][i][1]==0 and t['_DamageBehavior'][i][1]=='NoSub'
                    bits[a:z]|=4
            for event_name,flag in [('Em133_AddIceWearingValueTrack',8),('Em133_ChangePartsStateTrack',32)]:
                for t in ev.get(event_name,[]):
                    for f,_,_ in t['_NormalTrackBaseParam._LoopExecute']:
                        if int(f)<=end:bits[int(f)]|=flag
            if bank==4 and slot in (160,161):
                for t in ev['Em133_00_CreateEmShell001Track']:
                    f=t['_NormalTrackBaseParam._LoopExecute'][0][0]
                    bits[int(f)]|=16
            stance=np.zeros(end+1,dtype=int);guide=np.zeros(end+1,dtype=int)
            for typ,prop in [('MotSpeedChg','_speed'),('MotTransScale','_scale'),
                      ('MotTransIndividualScale','_Scale.x'),('TurnTargetRange','_turnAng'),
                      ('TurnTarget','_turnAng'),('AngAdd','_TotalTurnAng')]:
                for t in ev.get('Enemy'+typ+'Track',[]):
                    for i,a,z in paired(t,prop):
                        val=t[prop][i][1]
                        region=slice(a,z);steps=slice(a+1,z+1)
                        if prop=='_speed':speed[region]=max(.1,min(4,val))
                        elif prop=='_turnAng':
                            turn[region]=abs(val);bias[region]=t['_ofsAng'][i][1]
                            pivot=0 if t['_IsNoUseFixBasePos'][i][1] else t['_FixBasePosOfsX'][i][1]
                            assert t['_FixBasePosOfsZ'][i][1]==0
                            follow=t['_passAfterProcType'][i][1]=='ProcContTurn'
                            face[region]=len(self.faces)
                            self.faces.append((a,z,typ=='TurnTargetRange',follow,pivot))
                        elif prop=='_TotalTurnAng':
                            for r in rows:r[steps,2]+=val/max(z-a,1)
                        else:
                            scale=(val,t['_Scale.z'][i][1]) if prop=='_Scale.x' else val
                            for r in rows:r[steps,:2]*=scale
            for t in ev.get('Em133_ChangeUniqueStanceTrack',[]):
                for frame,value,_ in t['Stance']:stance[int(frame):]=2 if value=='TwoFoot' else 1
            for typ in ('DynamicHomingDistPosAdd','MotTransScaleTargetMove'):
                dyn=typ.startswith('Dynamic')
                for t in ev.get('Enemy'+typ+'Track',[]):
                    for i,a,z in paired(t,'_TargetPosOfsZ'):
                        if a>=end:continue
                        def val(k):return t['_'+k][i][1]
                        if dyn:
                            assert val('PosAddType')=='XZ'
                            assert val('isNoAccel') or val('initVelocity')==0
                            mode_id=1 if val('isNoAccel') else 4
                        else:
                            assert val('IsAutoBaseDist')
                            mode_id=2 if val('IsZScaleOnly') else 3
                        lo=val('minDist' if dyn else 'MinDist')
                        hi=val('maxDist' if dyn else 'MaxDist')
                        z=min(z,end);span=slice(a+1,z+1)
                        vx,vz=rows[0][span,:2].sum(axis=0)
                        assert not guide[span].any()
                        guide[span]=len(self.guides)
                        self.guides.append((mode_id,a,z,
                            lo,hi,val('TargetPosOfsX'),val('TargetPosOfsZ'),vx,vz))
            first,last=self.shots(ev,end)
            self.plans.append((sel,len(self.steps),first,last))
            mix=np.zeros(end+1,dtype=int)
            if mode:
                mix[:]=np.arange(len(path))+len(self.mixes)
                self.mixes.extend(np.concatenate((rows[1],rows[count-1]),axis=1))
            self.steps.extend(zip(*rows[0].T,speed,turn,bias,stance,guide,mix,face,bits))
            if sel or last>first or mode or guide.any():
                self.track_log.append([name,bank,slot,sel,mask,mode,count,len(set(guide)-{0}),
                                       ','.join(f'{s[2]}@{s[0]}' for s in self.cues[first:last])])
        low=high=0
        if mode==2:
            fields=self.trees[name,key][0]['values']
            assert fields['_distanceType']==2
            low,high=fields['_distMin'],fields['_distMax']
            assert high>low
        idle=self.extra[key]['_endIdleType']
        return (bank,slot,offset,end,start,len(self.plans),mode,count,limit,low,high,idle)
    def finish(self,run,model):
        needed=set().union(*self.keys.values())
        assert needed==self.seen,needed-self.seen
        assert len(self.joints)<=48
        header=[array('Guide','guides',self.guides),array('Cue','cues',self.cues),
                array('Plan','plans',self.plans),array('Mix','mixes',self.mixes),
                array('Face','faces',self.faces),array('Step','steps',self.steps)]
        (run/'tracks.tsv').write_text('name\tbank\tslot\tkey\tmask\tmode\tposes\tguides\tshots\n'+
            ''.join('\t'.join(map(str,row))+'\n' for row in self.track_log),'utf8')
        obs=dict(joints=[model.rig.by_id[n] for n,*_ in self.joints],
                 offsets=[[round(x*88,4),round(y*88,4),round(z*88,4)]for _,x,y,z in self.joints])
        return header,obs
