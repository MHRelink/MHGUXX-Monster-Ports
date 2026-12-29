"""Local combat action bindings. A clip key means (Iceborne motion list, slot).
A + joins the phases of one logical action. Chase loops are bounded by THK args.
"""
from sources import *
from sample import cached, root_yaw, np
from monster_ir import Clip, Rig
from physiology import Table, EMITTER, ENDPOINT, TIP_NODES, RIDING
from scipy.spatial.transform import Rotation
from collections import OrderedDict, defaultdict
import math

# The logical order of these exported IDs is internal. The AI dispatch uses
# source ACTION numbers, which are a different namespace from LMT slots.
SOURCES = {
    "READY":"0.4","DASH":"0.36","WALK":"0.10","WARY":"0.11","DASH_TIRED":"0.40",
    "TIRED":"0.52","TIRED_WALK":"0.53","BACK_L":"0.84","BACK_R":"0.85",
    "TURN_L":"0.86","TURN_R":"0.87","BEHIND_L":"0.88","BEHIND_R":"0.89",
    "STALK_L":"0.11","STALK_R":"0.12","ALERT":"4.4","ANGER":"4.16",
    "SNIFF":"4.64","SEARCH":"4.86","SEARCH_ANGRY":"4.66","GRASS":"4.68",
    "RECOVER":"4.26","LOOK":"4.38","WALK_HURT":"0.55",
    "BITE_L":"2.86","BITE_R":"2.87","STEP_L":"2.182","STEP_R":"2.183",
    "HOOK_L":"2.88","HOOK_R":"2.89","HOOK_SHORT_L":"2.90","HOOK_SHORT_R":"2.91",
    "TURN_BITE_L":"2.123","TURN_BITE_R":"2.126","TURN_BACK_L":"2.124","TURN_BACK_R":"2.127",
    "CLOSE_L":"2.136","CLOSE_R":"2.137","SIDE_BITE_L":"2.142","SIDE_BITE_R":"2.143",
    "RUSH":"2.144+2.146","TAIL":"2.47","LEAP":"2.49+2.50+2.51","LEAP_HEAVY":"2.52+2.53+2.54",
    "KICK_R":"2.177","KICK_L":"2.178","KICK_REAR_R":"2.179","KICK_REAR_L":"2.180",
    "PETIT":"2.199","PETIT_NEAR":"2.200","HOT_BITE":"2.201","HOT_NEAR":"2.202",
    "DISCOVER_L":"2.60","DISCOVER_R":"2.61","SIDE_L":"2.187","SIDE_R":"2.188",
    "SIDE_REAR_L":"2.189","SIDE_REAR_R":"2.190","CHARGE":"2.222","RAM":"2.223",
    "DOUBLE":"2.26+2.27","DOUBLE_COMBO":"2.26+2.28","TRIPLE":"2.29+2.30",
    "DOUBLE_L":"2.31+2.27","DOUBLE_R":"2.33+2.27",
    "CATCH":"5.47+5.53","MISS":"5.54","THROW":"5.55+5.37","CORNER":"2.46",
    "RIDE_HEAD":"5.1","RIDE_BODY":"5.2","TAIL_DOWN":"5.3","RIDE_TAIL":"5.28",
    "RIDE_CRASH_HEAD":"5.4","RIDE_CRASH_BODY":"5.5","RIDE_CRASH_TAIL":"5.6","RIDE_TIRED":"5.32",
    "FIRE_CHARGE":"2.44","FIRE_SIGN":"2.203","NOSE_L":"2.205+2.217","NOSE_R":"2.208+2.218",
    "FLAME_L":"2.191+2.194","FLAME_R":"2.195+2.198",
    "FLAME_SIDE_L":"2.192+2.194","FLAME_SIDE_R":"2.196+2.198",
    "FLAME_BACK_L":"2.193+2.194","FLAME_BACK_R":"2.197+2.198",
    "MR_FIRE_L":"6.270+6.268","MR_FIRE_R":"6.281+6.269",
    "MR_FIRE_SIDE_L":"6.271+6.268","MR_FIRE_SIDE_R":"6.275+6.269",
    "MR_FIRE_BACK_L":"6.276+6.268","MR_FIRE_BACK_R":"6.279+6.269",
    "MR_FIRE_ALT_L":"6.273+6.268","MR_FIRE_ALT_R":"6.280+6.269",
    "FLINCH":"3.1","FLINCH_L":"3.2","FLINCH_R":"3.3","HIT_HIGH":"3.6",
    "DAMAGE_NOSE":"3.108+3.18+3.19","DAMAGE_TAIL":"3.41","DAMAGE_HEAD":"3.20",
    "DOWN_L":"3.14+3.15+3.16","DOWN_R":"3.17+3.18+3.19",
    "STUN":"3.14+3.15+3.16","PARALYSIS":"3.34+3.35","SLEEP":"3.38+4.19+4.20",
    "TRAP":"3.43+3.44+3.46",
    "DEATH":"3.50","PAIN_L":"3.21","PAIN_R":"3.24",
    "NOSE_SIDE_L":"2.206+2.217","NOSE_BACK_L":"2.207+2.217",
    "NOSE_SIDE_R":"2.209+2.218","NOSE_BACK_R":"2.210+2.218",
    "CATCH_L":"5.48+5.53","CATCH_R":"5.49+5.53",
    "THROW_L":"5.55+5.38","THROW_R":"5.55+5.40",
    "THROW_BACK_L":"5.55+5.39","THROW_BACK_R":"5.55+5.41",
    "TRIPLE_L":"2.35+2.30","TRIPLE_R":"2.37+2.30",
    "DOUBLE_BACK_L":"2.32+2.27","DOUBLE_BACK_R":"2.34+2.27",
    "STUN_R":"3.17+3.18+3.19",
    "PREDATION":"2.147",
    # Same end pose and aim, opposite choice of planted foot.
    "NOSE_ALT_L":"2.211+2.217","NOSE_ALT_SIDE_L":"2.212+2.217","NOSE_ALT_BACK_L":"2.213+2.217",
    "NOSE_ALT_R":"2.214+2.218","NOSE_ALT_SIDE_R":"2.215+2.218","NOSE_ALT_BACK_R":"2.216+2.218",
    "MR_FIRE_ALT_SIDE_R":"6.272+6.269","MR_FIRE_ALT_SIDE_L":"6.274+6.268",
    "MR_FIRE_ALT_BACK_R":"6.277+6.269","MR_FIRE_ALT_BACK_L":"6.278+6.268",
    "TRIPLE_BACK_L":"2.36+2.30","TRIPLE_BACK_R":"2.38+2.30",
    "BITE_IN_L":"2.94","BITE_IN_SIDE_L":"2.95","BITE_IN_BACK_L":"2.96",
    "BITE_IN_R":"2.97","BITE_IN_SIDE_R":"2.98","BITE_IN_BACK_R":"2.99",
    "BITE_ALT_R":"2.104","BITE_ALT_SIDE_R":"2.105","BITE_ALT_BACK_R":"2.106",
    "BITE_ALT_L":"2.107","BITE_ALT_SIDE_L":"2.108","BITE_ALT_BACK_L":"2.109",
    "TURN_AHEAD_L":"2.122","TURN_AHEAD_R":"2.125",
    "TURN_ALT_R":"2.128","TURN_ALT_SIDE_R":"2.129","TURN_ALT_BACK_R":"2.130",
    "TURN_ALT_L":"2.131","TURN_ALT_SIDE_L":"2.132","TURN_ALT_BACK_L":"2.133",
    "CLOSE_BACK_R":"2.134","CLOSE_BACK_L":"2.135",
    "CHARGE_IN_L":"2.170","CHARGE_SIDE_L":"2.171","CHARGE_BACK_L":"2.172",
    "CHARGE_IN_R":"2.173","CHARGE_SIDE_R":"2.174","CHARGE_BACK_R":"2.175",
    # 2521 marks falling asleep. 2541 is the terminal cry, also used by
    # the three kills from a prone pose. 3.70 starts in the pitfall loop.
    "CAPTURE_PIT":"3.70","CAPTURE_SHOCK":"3.38+4.19",
    "DEATH_PIT":"3.45","DEATH_L":"3.62","DEATH_R":"3.60",
    "RIDE_DOWN_L":"3.14+3.15+3.16","RIDE_DOWN_R":"3.17+3.18+3.19",
}
# First three slots are reserved for the jet, end of its ray and the stump.
# The remaining anchors cover the jaw and WWEV's authored joint IDs.
# Reserve the first three for the shared jet and the tail stump. The
# remaining slots cover every non-root TIML, EPVSP and WWCOL event origin.
SOUND_BONES=[3,4,2,14,18,80,90,100,120,252,140,143,254]
WATCH=[EMITTER,ENDPOINT,94,9,10,2,80,67,85,72,3,11,122,92,95,33]
# Only enabled, damaging or status-producing collision groups. Node 70 etc.
# are cosmetic, environment-only or small-monster-only triggers.
CONTACTS=[(32,),(33,),(34,93),(35,94),(36,),(37,),(38,),(45,),(39,),(40,),(41,),
          (43,95),(47,),(55,),(58,),(56,98),(57,97),(65,),(68,),(69,),(80,104),(84,105),
          (86,105),(108,),(110,),(114,115),(116,),(126,),(127,),(128,),(129,104),(130,)]
# Shell creation keys are authored. GU's continuous-contact end is a conversion
# setting. The mouth and tip have independent channel and terrain contacts.
LIFETIMES={6:9,7:32,8:28,9:10,10:10,11:38,17:14}
HOLD={"READY":36,"DASH":60,"WALK":82,"WARY":75,"TIRED_WALK":114,"DASH_TIRED":76,
      "STALK_L":105,"STALK_R":105,"TIRED":130,"WALK_HURT":125}
INTERRUPT={"READY":1,"DASH":12,"WALK":22,"WARY":22,"DASH_TIRED":18,"TIRED_WALK":26}
# Use stock root-rotation deltas. Aim rates are active only with a live target.
TURN={"READY":2.6,"DASH":1.8,"WALK":1.0,"WARY":.5,"DASH_TIRED":1.3,
      "TIRED_WALK":.8,"STALK_L":.35,"STALK_R":.35,"WALK_HURT":.3}
ENDED={"DEATH","DEATH_L","DEATH_R","DEATH_PIT","CAPTURE_PIT","CAPTURE_SHOCK","RECOVER"}
MOTIONLESS=ENDED-{"RECOVER"}|{"READY","ALERT","ANGER","FIRE_CHARGE","FLINCH","FLINCH_L","FLINCH_R",
            "STUN","STUN_R","PARALYSIS","SLEEP","TRAP","DAMAGE_TAIL","DAMAGE_NOSE","DOWN_L","DOWN_R","HIT_HIGH",
            "PAIN_L","PAIN_R","DAMAGE_HEAD","RIDE_DOWN_L","RIDE_DOWN_R"}


def add_joints(rig):
    if len(rig.parents)!=EMITTER:
        raise ValueError("Unexpected em100 skeleton")
    local=np.zeros((2,4,4),dtype='<f4')
    local[:]=np.eye(4)
    local[0,:3,3]=[0,-55,165]
    local[1,2,3]=3000.
    return Rig(list(rig.parents)+[9,EMITTER],np.concatenate([rig.local,local]),
               {**rig.by_id, 400:EMITTER,401:ENDPOINT})


def matrix(rig, tracks, j, size, world):
    if j in world:return world[j]
    local=np.broadcast_to(rig.local[j],(size,4,4)).copy()
    if (j,0) in tracks:
        local[:,:3,:3]=Rotation.from_quat(tracks[j,0]).as_matrix()
    if (j,1) in tracks:local[:,:3,3]=tracks[j,1]
    if (j,2) in tracks:local[:,:3,:3]*=tracks[j,2][:,None,:]
    parent=rig.parents[j]
    if parent!=255:local=matrix(rig,tracks,parent,size,world)@local
    world[j]=local
    return local


def emitter(clip, rig):
    # The emitter lives on the upper jaw. Use the actual mouth origin and
    # head sweep. Limit pitch to the arena floor instead of clipping below it.
    n=clip.end+1
    head=matrix(rig,clip.tracks,9,n,{})
    pos=(head@np.array([0.,-55.,165.,1.]))[:,:3]
    front=head[:,:3,2]
    yaw=np.arctan2(front[:,0],front[:,2])
    pitch=np.arcsin(np.clip((pos[:,1]-55.)/3000.,-.08,.36))
    rot=Rotation.from_euler('YX',np.column_stack([yaw,pitch])).as_matrix()
    relative=head[:,:3,:3].transpose(0,2,1)@rot
    clip.tracks[EMITTER,0]=Rotation.from_matrix(relative).as_quat().astype('f4')
    clip.tracks[EMITTER,1]=np.broadcast_to(np.array([0,-55,165],'f4'),(n,3))


def pose(run,rig,name,key):
    c=cached(run,key)
    if (0,1) not in c.tracks:raise ValueError(f"not a body clip {key}")
    yaw=root_yaw(c)
    c.tracks.pop((255,3),None)
    n=c.end+1
    # Root translation in LMT is authored in the clip's initial axes. GU's
    # motion step applies current yaw, so unrotate each step before encoding.
    pos=c.tracks.pop((255,4),np.zeros((n,3),dtype='f4'))
    delta=np.diff(pos,axis=0,prepend=pos[:1])
    delta=Rotation.from_euler('y',-yaw[:,None],degrees=True).apply(delta).astype('f4')
    # Use the original 6:21 opening layer. Mesh visibility keeps the default
    # nose intact outside the state. Preserve authored MR breath articulation.
    if key not in ('6.268','6.269'):
        layer=cached(run,'6.22' if name in ENDED else '6.21')
        frames=np.arange(n)
        if name=='ANGER':frames-=20
        elif name=='FIRE_CHARGE':frames-=33
        elif name not in ENDED:frames[:]=layer.end
        for k,values in layer.tracks.items():
            if k[0]!=13:
                c.tracks[k]=values[frames.clip(0,layer.end)]
    emitter(c,rig)
    return c,delta,yaw


def sail_timing(motion,keys,name):
    # The crest is a separate ModelPartsCtrl layer. These are the paired fin
    # channels of Em001Motion. The MR fire clip has no fin-off event, so mirror
    # the normal fire recovery's distance from its end.
    offset=0
    start=stop=-1
    for k in keys:
        m=motion[k]
        for t,value in m['extra'].get('Em001Motion',{}).get('ヒレ状態',[]):
            if value==0:start=int(t)+offset
            if value==2 and stop<0:stop=int(t)+offset
        offset+=m['frames']
    if name.startswith("MR_FIRE_"):
        normal=motion['2.194']
        end=normal['extra']['Em001Motion']['ヒレ状態'][-1][0]
        stop=int(offset-(normal['frames']-end))
    if name in ENDED:stop=0
    return start,stop


def fin_layer(run,tracks,n,name,times):
    # The full-body roar itself animates the crest and fins. All other moves
    # ship their fin joints in the folded base pose. Overlay the original
    # independent tracks; every influenced vertex belongs to fin group 2.
    if name=='ANGER':return
    up,loop,down=[cached(run,k) for k in ('6.1','6.2','6.3')]
    start,stop=times
    if set(up.tracks)!=set(loop.tracks) or set(up.tracks)!=set(down.tracks):raise ValueError('fin channels')
    for k,values in loop.tracks.items():
        frame=np.arange(n)
        if start>=0:
            t=frame-start
            v=up.tracks[k][t.clip(0,up.end)]
            mask=t>up.end
            v[mask]=values[(t[mask]-up.end)%loop.end]
        else:
            v=values[frame%loop.end]
        if stop>=0:
            mask=frame>=stop
            v[mask]=down.tracks[k][(frame[mask]-stop).clip(0,down.end)]
        tracks[k]=v


def quill_layer(run,tracks,n,name):
    # 6:23 and 6:24 are authored for the transitional cards (group 101).
    # Preserve all parent/tail transforms used by severing and contact.
    if name not in ('ANGER','FIRE_CHARGE') and name not in ENDED:
        return
    layer=cached(run,'6.24' if name in ENDED else '6.23')
    if layer.end!=8 or set(layer.tracks)!={(i,0)for i in (*range(96,104),*range(107,115))}:
        raise ValueError("Unexpected Anjanath quill joints")
    at={'ANGER':20,'FIRE_CHARGE':33}.get(name,0)
    for key,a in layer.tracks.items():
        # Emit only the transition. The raised cards have their own rig.
        if key not in tracks:
            raise ValueError((name,key,"missing quill channel"))
        tracks[key]=tracks[key].copy()
        tracks[key][at:at+8]=a[:8]


def join(run,rig,name,keys,times):
    parts=[pose(run,rig,name,key)for key in keys]
    tracks={}
    total=sum(c.end+1 for c,_,_ in parts)
    for j,u in sorted(set().union(*(set(c.tracks)for c,_,_ in parts))):
        values=[]
        for c,_,_ in parts:
            value=c.tracks.get((j,u))
            if value is None:
                bind=rig.local[j]
                default=(Rotation.from_matrix(bind[:3,:3]).as_quat() if u==0 else
                         bind[:3,3] if u==1 else np.ones(3))
                value=np.broadcast_to(default,(c.end+1,len(default)))
            values.append(value)
        tracks[j,u]=np.concatenate(values).astype('f4')
    fin_layer(run,tracks,total,name,times)
    quill_layer(run,tracks,total,name)
    if name in ('LEAP','LEAP_HEAVY'):
        # The airborne loop has no vertical master track. The source game
        # supplies its translation from the jump class, outside the LMT.
        # Keep GU on its collision floor, lift the skeleton and its hitboxes.
        start=parts[0][0].end+1
        span=parts[1][0].end+1
        u=np.linspace(0,1,span,dtype='f4')
        height=float(json.loads((run/'action-tuning.json').read_bytes())[
            '34' if name=='LEAP' else '35']['mGoalOffsetY'])
        tracks[0,1][start:start+span,1]+=4*height*u*(1-u)
    if name not in MOTIONLESS:
        tracks[255,4]=np.cumsum(np.concatenate([d for _,d,_ in parts]),axis=0)
    yaw=np.cumsum(np.concatenate([np.diff(y,prepend=y[:1])for _,_,y in parts]))
    import mane
    mane.bake(run/'ice'/PREFIX/'mod',rig,tracks,yaw,parts,matrix,WATCH)
    return Clip(total-1,tracks),yaw


def add_hit(move,row,start,stop,prefer=0):
    stop=min(stop,move.get("end",65535))
    if start>=stop: return
    hits=move.setdefault('hits',[])
    for chan in [prefer,1-prefer]:
        if not any(h.get("channel",0)==chan and h['start']<stop and h['stop']>start for h in hits):
            hit=dict(row=row,start=start,stop=stop)
            if chan:hit['channel']=chan
            hits.append(hit)
            return
    raise ValueError(f"third simultaneous hit {move['id']} {start} {stop}")


def stateful_hits(node,table):
    # Keep the original attack's torso/leg/tail-root contacts after a cut.
    # The two alternatives are mutually exclusive on the same GU channel.
    # 0x08 suppresses the short elemental leak when the throat has no fire.
    # GU resolves a simultaneous damaging overlap on channel 1 ahead of
    # channel 0. With wind pressure on 1, a direct tail hit flinches for
    # zero damage. Keep the attack on 1 throughout the entire movement,
    # including take-off, flight and landing before the tremor begins.
    hits=node.get('hits',[])
    if any(table.metadata[h['row']]['response'] in (36,40) for h in hits):
        for h in hits:
            row=table.metadata[h['row']]
            if row['response'] in (36,40):
                if row['power']:raise ValueError("Unexpected damaging wind or tremor")
                h.pop("channel",None)
            else:h['channel']=1
        for i,h in enumerate(hits):
            if any(g.get("channel",0)==h.get("channel",0) and g['start']<h['stop']
                   and h['start']<g['stop'] for g in hits[:i]):
                raise ValueError("Reassess simultaneous Anjanath contact channels")
    variants=[]
    for h in hits:
        meta=table.metadata[h['row']]
        if meta['shell']==6:h['exclude_mask']=8
        nodes=meta['nodes']
        if not TIP_NODES.intersection(nodes):continue
        intact=[i for i in nodes if i not in TIP_NODES]
        if intact:variants.append(dict(h,row=table.row(intact),require_mask=1))
        h['exclude_mask']=1
    node['hits']+=variants


def compile_moves(run,rig,table,bake=False,trace=False,animations=None,rules=None,*,output=None):
    if rules is None:
        import stats
        path=run/'ice'/PREFIX/'data'
        rules=stats.injury_rules(path,stats.tuning(path))
    holds=rules['hold_frames']
    motion=json.loads((run/'motions.json').read_bytes())
    if [rig.by_id[i] for i in SOUND_BONES]!=WATCH[3:]:
        raise ValueError("WWEV joint map does not belong to this skeleton")
    if len(SOURCES)>254:raise ValueError("GU single motion bank slot budget")
    ids={n:i for i,n in enumerate(SOURCES)}
    clips,moves,evidence={},[],[]
    from sound_markers import Markers,source_contact
    from sound_controls import validate_bindings,controls,parameters
    validate_bindings(run/'ice')
    if animations is None:
        from timeline import read_inputs
        _,animations,_=read_inputs(run/'ice'/PREFIX)
    control_tracks={}
    audio_params={}
    markers=Markers(run)
    contacts=[]
    audio,events,timing,turns,forms=[],[],[],[],[]
    audio_offsets={}
    # Verify 6.23 / 6.24 visibility and tag order before using the poses.
    for k,dest in (("6.23",32),("6.24",0)):
        ctrl=motion[k]['extra']['ModelPartsCtrl']
        if (ctrl['mFlag']!=[[0,16],[8,dest]] or ctrl['Tag 4']!=[[0,1]] or ctrl['Tag 5']!=[[0,2]]):
            raise ValueError("Tail display tags changed")
    lids=[]
    defs=[f"    M_{name} = {i}," for name,i in ids.items()]
    for name,i in ids.items():
        keys=SOURCES[name].split("+")
        clipid=i+1
        node=dict(id=i,clip=clipid,next=i if name=="DEATH" else 0,blend=4)
        if name in ("STUN","STUN_R","PARALYSIS","SLEEP","TRAP","DOWN_L","DOWN_R","DAMAGE_NOSE","RIDE_DOWN_L","RIDE_DOWN_R"):
            loop=0 if name=="PARALYSIS" else 1
            before=sum(motion[k]['frames'] for k in keys[:loop])
            _,action=animations.lookup(*map(int,keys[loop].split('.')))
            h=action.header
            if h.loop_frame<0 or h.frame_count!=motion[keys[loop]]['frames']:
                raise ValueError("unexpected reaction loop "+name)
            node["sustain"]=[before+h.loop_frame,before+h.frame_count]
            if name in ("DOWN_L","DOWN_R","DAMAGE_NOSE"):
                node["hold_frames"]=holds[67]
            elif name in ("RIDE_DOWN_L","RIDE_DOWN_R"):
                node["hold_frames"]=holds[122]
        # Select using the pose immediately before GU committed the kill.
        # Exact loop boundaries avoid a standing-up jump after a lethal hit.
        if name in ("DOWN_L","STUN","DOWN_R","STUN_R","DAMAGE_NOSE","TRAP","RIDE_DOWN_L","RIDE_DOWN_R"):
            lo=motion[keys[0]]['frames']
            hi=lo+motion[keys[1]]['frames']
            target="DEATH_PIT" if name=="TRAP" else "DEATH_L" if name in ("DOWN_L","STUN","RIDE_DOWN_L") else "DEATH_R"
            node["on_slain"]=[lo,hi,ids[target]]
        if name in HOLD:node['end']=HOLD[name]
        if name in INTERRUPT:node['interrupt']=INTERRUPT[name]
        if name in ("CATCH","CATCH_L","CATCH_R"):
            node['interrupt']=motion[keys[0]]["frames"]+96
        if name in TURN:node['turn']=TURN[name]
        if name not in MOTIONLESS:node['track']=True
        fins=sail_timing(motion,keys,name)
        forms.append(fins)
        if bake:
            clip,yaw=join(run,rig,name,keys,fins)
            clips[clipid]=clip
        else:
            ys=[root_yaw(cached(run,k))for k in keys]
            yaw=np.cumsum(np.concatenate([np.diff(y,prepend=y[:1])for y in ys]))
        if np.max(np.abs(yaw))>.1 and name not in MOTIONLESS:
            turns.extend((i,j,round(float(y)*100))for j,y in enumerate(yaw))
        offset=0
        channels=[]
        for k in keys:
            m=motion[k]
            w={int(a):t for a,t in m['windows'].items()}
            used=set()
            for group in CONTACTS:
                if group[0] not in w:continue
                nodes=tuple(x for x in group if x in w and w[x]==w[group[0]] and x not in used)
                if not nodes:continue
                used.update(nodes)
                for a,b in w[nodes[0]]:
                    add_hit(node,table.row(nodes),offset+a,offset+b,1 if nodes[0]in (34,45,57,65)else 0)
            excluded=set(w)-used-{50,59,70,74,75,76,85,90,106,119,120}
            if excluded:raise ValueError((name,"unmapped attacks",excluded))
            for at,sh in m['shell']:
                if sh not in LIFETIMES:continue
                start=offset+int(at)
                end=min(offset+m['frames'],start+LIFETIMES[sh])
                if sh!=6 or not name.startswith(('FLAME','FIRE_SIGN')):
                    add_hit(node,table.row(shell=sh),start,end,1 if sh in (6,17)else 0)
                events.append((i,start,sh,end))
            # EPVSP gives an offset in the event bone's local axes. GU
            # supplies world positions only, so rotate the vector through
            # the exact pose at the cue; keep actor yaw for the live step.
            axes={}
            sampled=None
            if k not in control_tracks:
                control_tracks[k]=controls(*animations.lookup(*map(int,k.split('.'))))
            for at,req,end,height,bone,xyz in markers.resolve(m,LIFETIMES):
                if at+offset>=node.get("end",65536):continue
                if height or (any(xyz) and bone>=0):
                    if sampled is None:sampled=pose(run,rig,name,k)[0]
                    joint=matrix(rig,sampled.tracks,rig.by_id[bone],sampled.end+1,axes)
                    if height:
                        contact=source_contact(joint[:,1,3],int(at),int(end),height,req,
                                               wall=name.startswith('RIDE_CRASH_'))
                        contacts.append((i,req,offset+int(at),offset+int(end),offset+contact,bone,height))
                        at=contact
                        bone=markers.origins[req]
                    if any(xyz):xyz=joint[min(int(at),sampled.end),:3,:3]@xyz
                if at+offset>=node.get("end",65536):continue
                cue=(i,int(at)+offset,req,int(end)+offset if end else 0,height,bone)
                shift=tuple(round(float(x))for x in xyz)
                if any(abs(v)>4096 for v in shift) or audio_offsets.setdefault(cue,shift)!=shift:
                    raise ValueError(("Bad acoustic offset",cue,shift))
                params=parameters(control_tracks[k],at)
                if audio_params.setdefault(cue,params)!=params:
                    raise ValueError(('Conflicting sound controls',cue))
                audio.append(cue)
            # In sleep, falls and death use the visual track to time lid
            # closure. Keep the last closing cue through the sleep/corpse loop.
            if name.startswith(('DEATH','CAPTURE_')) or name in ('SLEEP','DOWN_L','DOWN_R','STUN','STUN_R'):
                flags=m['extra'].get('EmMotionVisual',{}).get('mFlag',[])
                # Neither terminal pitfall clip carries a visual track. Anchor
                # closure to its settled pose, using the same common bit found
                # in the normal death, sleep and capture holds (GU adaptation).
                if name in ('CAPTURE_PIT','DEATH_PIT') and not flags:
                    settled=[int(at) for at,bits in m['extra']['EmMotionCommon']['mFlag']
                             if bits & 0x4000]
                    if len(settled)!=1 or not 0<settled[0]<m['frames']:
                        raise ValueError(('Missing terminal pit pose',name,settled))
                    lids.append((i,offset+settled[0],65535))
                on=None
                for at,state in flags:
                    if state & 1:
                        on=int(at)
                    elif on is not None:
                        end=offset+int(at)
                        if (name.startswith('DEATH') or
                            (k=='3.38' and int(at)==427)):
                            end=(motion['3.38']['frames']+motion['4.19']['frames']
                                 if name=='SLEEP' else 65535)
                        # Last-frame track resets at a clip boundary are not
                        # a one-frame blink. Preserve real mid-clip openings.
                        if on==0 and lids and lids[-1][0]==i and lids[-1][2]==offset-1:
                            _,start,_=lids.pop()
                        else:
                            start=on+offset
                        lids.append((i,start,end))
                        on=None
                if on is not None:lids.append((i,on+offset,offset+m['frames']))
            common=m['extra'].get('EmMotionCommon',{})
            for j,field in enumerate(['mMotionSpeed','mTurnSpeed']):
                values=common.get(field,[])
                if not values:continue
                for f,value in values:
                    timing.append((i,offset+int(f),j,round(value*100)))
                timing.append((i,offset+m["frames"],j,100 if j==0 else 0))
            offset+=m['frames']
        # Recovery may have a real contact (3.35 bites on waking). A status
        # loop itself is always non-damaging and may be sought repeatedly.
        if "sustain" in node:
            if any(h["start"]<node["sustain"][1] for h in node.get("hits",[])):
                raise ValueError((name,"contact in status loop"))
        if node.get('hits'):
            stateful_hits(node,table)
            node['hits'].sort(key=lambda r:(r['start'],r.get('channel',0)))
            node['markers']=[dict(at=h['start'],bit=q) for q,h in enumerate(node['hits']) if 'require_mask' not in h]
        if not 0<node.get('end',1)<offset:raise ValueError(name)
        moves.append(node)
        evidence.append(dict(id=i,name=name,source=keys,frames=offset,fins=fins,hits=node.get('hits',[]),sustain=node.get('sustain'),hold_frames=node.get('hold_frames'),on_slain=node.get('on_slain')))
    out=["enum Move {",*defs,f"    MOVE_COUNT = {len(ids)}","};"]
    def array(typ,label,rows):
        out.append(f"static const {typ} {label}[] = {{")
        out.extend("{"+','.join(map(str,r))+"},"for r in rows)
        out.append("};")
    array('FinKey','fin_keys',forms)
    array('LidInterval','lid_intervals',lids)
    counts=defaultdict(int)
    for m,*_ in set(audio):counts[m]+=1
    if max(counts.values())>64:raise ValueError("more than 64 cues on a single action")
    out.append("static const uint16_t break_requests[]={"+','.join(map(str,markers.breakage))+"};")
    anchors=[400,401,142,*SOUND_BONES]
    out.append("static const int16_t sound_anchors[]={"+','.join(map(str,anchors))+"};")
    audible_end=[node.get('end',item['frames']) for node,item in zip(moves,evidence)]
    array('SoundKey','audio_keys',[(*k,*audio_offsets[k],audible_end[k[0]],*audio_params[k])
                                   for k in sorted(set(audio))])
    array('EffectKey','effect_keys',events)
    array('MotionKey','motion_keys',timing)
    array('YawKey','yaw_keys',turns)
    out.append("static const char *const move_names[]={"+','.join(f'"{n}"'for n in ids)+"};")
    write((output or run)/"gen/moves.inc",'\n'.join(out).encode())
    return dict(initial=0,slain=ids["DEATH"],reaction=ids["FLINCH"],native=True,trace=trace,
                # MR2 solo quest. GU's rank roll must not reroll these on each load.
                boarding_frame=34,captured=[ids["CAPTURE_PIT"],ids["CAPTURE_SHOCK"]],
                encounter=dict(attack=7.0,defense=1.0,riding=RIDING,flash=[1200,960,720,480],
                               pitfall=[600,480,360,240,120],shock=[480,360,240,120]),
                moves=moves,attack_rows=len(table.rows),watch_joints=WATCH,detachable_tail=True,preserve_area=True),clips,dict(
                   source=evidence,rows=table.metadata,shells=events,audio=sorted(set(audio)),contacts=contacts,
                   audio_offsets=[[*k,*v] for k,v in audio_offsets.items() if any(v)],break_audio=markers.breakage)
