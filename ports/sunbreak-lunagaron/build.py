"""Build the Lunagaron controller and assets for the Relink Hub stage."""
from source import *
from bake import preload,combine,pose_track
from action_bind import bind
from sequence import Sequences,tree_inputs,select
from think_compile import compile_graph
from monster_ir import Clip
from contacts import setup,windows
from params import profile
from loot import build as build_loot
import portrait
from monster_ir import emit_ir
from species_pack import SpeciesAssets
from quest import write,emit_quest,arc,member_list,GMD,EXT
from PIL import Image
import numpy as np, json, subprocess, math
SPECIES,QUEST,MOD=181,12000133,'sunbreak-lunagaron'
ASSETS=SpeciesAssets(SPECIES,('body','eye','ice','alpha','damage','sp'))
WATCH='Head_00 EM_Laser L_Arm_02 R_Arm_02 L_Leg_02 R_Leg_02 Spine_02 Tail_06 Tongue_01 Chin_00 Cog Root R_Finger_03 R_Finger_00 Neck_00 Spine_00'.split()
# Merge submeshes only when PartsData always switches them together.
DRAW=[[0],[1],[2],[3],[4,7,11,13],[5],[6],[8],[9],[10],[12,14],[15],[90],[100],[102],[104],[106],
      [107],[108],[109],[110],[111],[112],[200],[201,203],[202],[204],[206],[207,209],[208,210],[211],[212]]
def art(folder,model):
    def tex(s):return sb.texture(folder/f'mod/{STEM}_{s}.tex.28')
    skin,eye,ice,damage=[tex(s) for s in ['albd','eye_albd','ice_albd','damage_albd']]
    for im in [skin,eye,ice]:im.putalpha(255)
    alpha=ice.copy()
    alpha.putalpha(tex('ice_alp').getchannel('R'))
    damage.putalpha(tex('damage_alp').getchannel('R'))
    textures=dict(zip(ASSETS.textures,[skin,eye,ice,alpha,damage,Image.new('RGBA',(8,8),(32,32,32,255))]))
    mats=[('Body',0,False),('Eye',1,False),('Ice',2,False),('Frost',3,True),('Scar',4,True)]
    idx={g:j for j,row in enumerate(DRAW) for g in row}
    def pick(g,n):
        if g==205:return None
        return ['em133_body','em133_eye','em133_ice','em133_ice_alpha','damage'].index(n),idx[g]
    return model.parts(pick),textures,mats

def quest(rom,lots):
    q=emit_quest(rom,SPECIES,QUEST,'Lunagaron','冰狼龙',arena=True,main_reward=lots['main_reward'])
    path=rom/f'loc/arc/quest/q{QUEST}.arc'
    rows=[]
    for name,kind,body in member_list(path):
        if name.endswith('rem_891180'):body=lots['common_reward']
        # Private arena reward tables must not collide with the earlier hunt.
        for old in ['791180','891180','991180']:
            new=old[:-1]+'1'
            name=name.replace('rem_'+old,'rem_'+new)
            body=body.replace(('rem_'+old).encode(),('rem_'+new).encode())
        if kind==EXT:
            body=body[:49]+struct.pack('<9I',0,0,23400,0,2340,0,0,1180,0)+body[85:]
            write(rom/(name.replace('\\','/')+'.ext'),body)
        if kind==GMD:
            lang=name.split('\\')[0]
            zh=lang in ['chS','chT']
            title='冰狼龙' if lang=='chS' else '冰狼龍' if zh else 'Lunagaron'
            brief=('头部结冰后更易受伤。\r\n击碎冰甲，趁倒地进攻。\r\n可以捕获或讨伐。' if zh else
                   'Break the ice armor and strike\r\nwhile the beast is down.\r\nSlay it or capture it.')
            if lang=='chT':brief='頭部結冰後更易受傷。\r\n擊碎冰甲，趁倒地進攻。\r\n可以捕獲或討伐。'
            text=[title,'Elgado',brief,'',('狩獵一頭' if lang=='chT' else '狩猎一头' if zh else 'Hunt a ')+title,
                  '時間耗盡或力盡3次' if lang=='chT' else '时间耗尽或力尽3次' if zh else 'Time up or faint 3 times','']
            buf=('\0'.join(text)+'\0').encode()
            body=body[:32]+struct.pack('<II',len(buf),len(f'questData_{QUEST}'))+f'questData_{QUEST}\0'.encode()+buf
            write(rom/(name.replace('\\','/')+'.gmd'),body)
        if kind==0x00e0bb1c:write(rom/(name.replace('\\','/')+'.qdl'),body)
        rows.append((name,kind,body))
    write(path,arc(rows))
    return q

def arm_hammer(cache,keys,root,spline):
    # The airborne MOTs have a stationary root. The FSM owns their path
    # and keeps looping the descent until its 70-frame spline meets ground.
    duration,peak,height=spline
    launch,fall=keys[1:3]
    assert launch in [(2,423),(2,424)] and fall in [(2,425),(2,426)]
    size=cache[launch][0].end+1
    assert 0<size<duration and 0<peak<1
    cache=cache.copy()
    for key,start,n in [(launch,0,size),(fall,size,duration-size)]:
        clip,path=cache[key]
        index=np.arange(n)%((clip.end+1) if key==launch else clip.end)
        tracks={k:a[index] for k,a in clip.tracks.items()}
        t=(np.arange(n)+start)/(duration-1)
        ratio=np.where(t<=peak,t/peak,(1-t)/(1-peak))
        tracks[root,1][:,1]+=height*88*ratio*(2-ratio)
        cache[key]=(Clip(n-1,tracks),path[index])
    return cache

def output(run,recipe,over,links_after,model,mt,add,stats):
    events={i:json.loads((run/f'bank{i}.json').read_bytes()) for i in BANKS}
    trees,extra=tree_inputs(run,recipe)
    originals=preload(run,mt,sorted({k for m in recipe for k in m.keys}|extra))
    timeline=Sequences(run,mt,trees,originals)
    ids={m.name:i for i,m in enumerate(recipe)}
    gen=['enum Move { '+','.join('M_'+n for n in ids)+', N_MOVES };']
    assert len(ids)==len(recipe)<=1024
    for k in ['TARGET_HP','HEAD_SECOND','RAGE_LIMIT','RAGE_FRAMES','STAMINA_MAX','TIRED_FRAMES','EXHAUST_PENALTY']:
        gen.append(f'#define LUNA_{k} {getattr(profile,k)}')
    assert stats['tired_bonus']['pitfall']==stats['tired_bonus']['shock']==300
    gen.append('#define LUNA_TRAP_BONUS 300')
    rates = stats['rage_compensation']
    assert len(rates)==10 and all(0<r<=10 for r in rates)
    gen.append('static const float anger_rates[]={'+','.join(f'{r:.6f}f' for r in rates)+'};')
    gen.append(f"#define LUNA_RAGE_SPEED {stats['rage_speed']:.6f}f")
    gen.append(f"#define LUNA_TIRED_SPEED {stats['tired_speed']:.6f}f")
    gen.append('static const int ice_limits[]={'+','.join(map(str,profile.ICE_LIMITS))+'};')
    gen.append('enum Shell { '+','.join(f'SH_{j}={add("shell",[j])}' for j in (0,1,2,3,4,7,8,9,10,11,12,13,14))+' };')
    catch=events[5]['60']
    info=next(v for k,v in json.loads((run/'brain/catch_data.json').read_bytes()).values()
              if k.endswith('.CatchInfo') and v['_UniqueId']==1)
    tick='_NormalTrackBaseParam._LoopExecute'
    release=int(catch['EnemyCatchReleaseTrack'][0][tick][0][0])
    attach=catch['EnemyCatchConstBeginTrack'][0]
    source_joint=attach['_JointPosInfo.JointName'][0][1]
    assert source_joint==WATCH[13]
    # The guide consumes a point. A non-skinned child preserves the animated
    # local-space offset without moving any existing joint or forcing GU's pose.
    anchor=np.eye(4,dtype='f4')
    anchor[:3,3]=[88*attach['_JointPosInfo._Offset.'+c][0][1] for c in 'xyz']
    watch=[model.rig.by_id[n] for n in WATCH]
    watch[13]=len(model.rig.parents)
    model.rig.parents.append(model.rig.by_id[source_joint])
    model.rig.local=np.concatenate([model.rig.local,anchor[None,:,:]])
    model.rig.validate()
    gen.append(f'#define LUNA_RELEASE {release}')
    gen.append(f'#define LUNA_BIND {int(attach[tick][0][0])}')
    catalog=json.loads((run/'params/motions.json').read_bytes())
    wait=next(edge['fields']['_CheckTime'] for r in catalog
              if r['category']=='Attack' and r['action']==37 and r['reachable']
              for edge in r['exit'] if edge['condition']=='EnemyCatchWaitTimerCheck')
    hammer=[v['params'] for v in json.loads((run/'intents.json').read_bytes())
            if v['category']==4 and v['action']==43]
    assert all(v['2492249892']==.5 and not any(v['2746837270']) for v in hammer)
    spline,={(round(v['2686265566']),v['595758559'],v['26393511']) for v in hammer}
    from ground import Flight
    flight=Flight(run,events,model.rig.by_id['Root'])
    from response import damage_tables,recovery_states
    gen.append(recovery_states(run,recipe,catalog))
    durations=damage_tables(run,flight.tune,catalog)
    die_route=[p['slot'] for r in catalog if r['category']=='Die' and r['action'] in (2,3) for p in r['clips']]
    assert die_route==[74,76,77,78]
    metadata=[];chunks=[];clips={};nodes=[];proof=[]
    jump_slain=None
    for i,m in enumerate(recipe):
        # A combo can leave the middle as well as the last phase early.
        # Preserve the untouched samples for other actions using the same MOT.
        cache=originals
        rules=over.get(m.name,[])
        first_frame=0
        blend=int(timeline.extra[m.keys[0]]['_interpolationFrame'])
        if rules:
            cache=originals.copy()
            for j,(key,rule) in enumerate(zip(m.keys,rules)):
                if not rule:continue
                part,path=originals[key]
                if '_startFrame' in rule:
                    assert j==0
                    first_frame=int(rule['_startFrame'])
                if '_interpolationFrame' in rule and not j:
                    blend=int(rule['_interpolationFrame'])
                if '_exitFrame' in rule:
                    assert rule['_fsmEndType']==1
                    cut=int(rule['_exitFrame'])
                    assert 0<cut<=part.end,(m.name,key,part.end,cut)
                    cache[key]=(Clip(cut,{k:a[:cut+1] for k,a in part.tracks.items()}),path[:cut+1])
        if m.name.startswith('HAMMER') and len(m.keys)>2:
            cache=arm_hammer(cache,m.keys,model.rig.by_id['Root'],spline)
        if m.action==33:
            assert m.keys[-1]==(5,56)
        if m.name=='POSITION':
            assert m.keys[0]==(5,56)
            cache=cache.copy()
            part,path=cache[5,56]
            length=round(wait*60)
            cache[5,56]=(Clip(length-1,{k:a[:length] for k,a in part.tracks.items()}),path[:length])
        if m.name in ('TIRED_DOWN','COMET_SOLO_END','CRACK','CRACK_UP'):
            # Both stationary cycles have a timer in the motion FSM. Loop
            # only until the authored limit, followed by the recovery pose.
            timed=(2,147) if m.name=='COMET_SOLO_END' else (3,16)
            action_no=5016 if timed[0]==3 else 14
            cat=9 if timed[0]==3 else 4
            if m.name.startswith('CRACK'):
                duration=durations['SHATTER']
            else:
                duration,={round(x['params']['639851111']*60) for x in json.loads((run/'intents.json').read_bytes())
                           if x['action']==action_no and x['category']==cat}
            cache=cache.copy()
            part,path=cache[timed]
            cycle=np.arange(duration)%int(part.end)
            cache[timed]=(Clip(duration-1,{k:a[cycle] for k,a in part.tracks.items()}),path[cycle])
        airborne={}
        if links_after.get(m.name,(0,None))[0]==4:
            cache,airborne=flight.lift(m,cache)
        clip=combine(m.keys,cache)
        bank_id,slot_id=divmod(i,254)
        clips.setdefault(bank_id,{})[slot_id+1]=clip
        node=dict(id=i,clip=bank_id*256+slot_id+1,next=0,blend=blend)
        if m.kind in ('hold','reaction','end') and not m.name.startswith(('CAPTURE','PIT')):
            if pose_track(clip,m.keys,cache,model.rig.by_id['Root'],m.kind=='end'):
                node['pose_track']=True
        if first_frame:node["first"]=first_frame
        if m.kind not in ('hold','end','reaction','recovery'):node['interrupt']=first_frame
        if m.kind=='end':node['next']=i
        hits=[];bounds=[];offset=0;down=[]
        first=len(chunks)
        for bank,slot in m.keys:
            part,path=cache[bank,slot]
            end=part.end
            raw=events[bank][str(slot)]
            ev=select(raw,0)
            bounds.append(offset)
            for track in ev.get('EnemyDieDamageDownTypeSetTrack',[]):
                keys=track['_SetProgParam.downType']
                for (start,side,_),(stop,_,_) in zip(keys[::2],keys[1::2]):
                    # Timer-expanded loops repeat the full original mark.
                    tail=originals[bank,slot][0].end
                    until=end+1 if stop>=tail else min(end+1,int(stop))
                    if int(start)<until:down.append((offset+int(start),offset+until,side))
            if m.kind in ('attack','move'):
                basic=list(windows(add,bank,slot,ev,offset))
                for _,mask,alt in timeline.bind(bank,slot,raw,m.name):
                    if mask:assert basic==list(windows(add,bank,slot,alt,offset)),(bank,slot,m.name,mask)
                for h in basic:
                    # A few shared tree leaves retain an exit later than the selected clip.
                    h['start']=max(h['start'],first_frame)
                    h['stop']=min(h['stop'],offset+end+1)
                    if m.name.startswith('HAMMER') and (bank,slot) in ((2,425),(2,426)) and h.get('channel')==1:
                        # Repeated air-contact spans are a single stroke.
                        h['stop']=offset+end
                    if h['start']>=h['stop']:continue
                    same=next((v for v in hits if v['row']==h['row'] and v['stop']>=h['start'] and v.get('channel')==h.get('channel')
                               and v.get('strike')==h.get('strike')),None)
                    if same:same['stop']=max(same['stop'],h['stop'])
                    else:hits.append(h)
            if m.name=='PIN':
                # Keep the four contact samples in the source timeline. The
                # grip-only cues replace (never duplicate) normal body contacts.
                assert hits and all(add.mapping[15] in add.data[h['row']]['requests'] for h in hits)
                node['grip_hits']=[[h['start'],add.data[h['row']]['power']] for h in hits]
                assert info['_ThrowType']==2
                node['grip_slam']=dict(at=release,distance=round(88*info['_ThrowOutPosDistance']),
                    frames=round(60*info['_ThrowOutTime']),loss=info['_SlammedDamage'],
                    gravity=round(info['_ThrowOutGravity']*88/3600,7))
                node['end']=int(ev['EnemyMotEndTrack'][0][tick][0][0])
                hits.clear()
            flight.append(airborne.get((bank,slot)))
            chunks.append(timeline.phase(m.name,bank,slot,path,raw,offset))
            offset+=end+1
        if m.kind=='hold':
            node['sustain']=bounds[-2:]
            if m.name in durations:node['hold_frames']=durations[m.name]
        if m.name.startswith('FALL'):
            assert tuple(m.keys[1])==(3,76) and m.keys[2][1] in (77,79,80)
            node['impact']=bounds[2]
            node['impact_from']=bounds[1]
        if m.name=='AIR_DEATH':
            assert [q for _,q in m.keys]==die_route
            node['impact_from']=bounds[1]
            jump_slain={'move':i,'impact':bounds[2],'gravity':9.8*88/3600,'speed':20*88/60}
        if m.kind=='hold' and m.name.startswith('PIT'):
            node['on_slain']=[0,offset,ids['PIT_DEATH']]
        elif down and m.kind!='end':
            # MOT uses DownR even for several left-hand down loops. A sleep
            # transition uses DownL. Do not infer these from the move name.
            slain_spans=[]
            for lo,hi,side in sorted(down):
                death=ids[{'DownR':'DEAD_R','DownL':'DEAD_L'}[side]]
                if slain_spans and slain_spans[-1][1]==lo and slain_spans[-1][2]==death:
                    slain_spans[-1][1]=hi
                else:
                    assert not slain_spans or lo>=slain_spans[-1][1]
                    slain_spans.append([lo,hi,death])
            node['on_slain']=slain_spans if len(slain_spans)>1 else slain_spans[0]
        if hits:node['hits']=hits
        nodes.append(node)
        control,follow=links_after.get(m.name,(0,None))
        metadata.append((m.name,first,len(m.keys),control,offset-1,m.action,ids[follow] if follow else 0))
        proof.append(dict(id=i,name=m.name,clip=node['clip'],action=m.action,clips=m.keys,start=bounds,
                          end=node.get('end',clip.end),last_sample=clip.end,first=first_frame,follow=follow,hits=hits,grip=node.get("grip_hits",[]),slam=node.get("grip_slam")))
    gen+=flight.finish(run)
    from motion_pairs import synchronize
    gen+=synchronize(run,clips,nodes,proof,timeline,chunks,metadata)
    from hunter_pose import compile_hold
    compile_hold(run,timeline,attach,source_joint)
    # WEL attachment names come from this rig, including both hands. Reserve
    # the V2 watch list for hit/grab logic and share the offset observations.
    points={name:i for i,name in enumerate(WATCH) if i!=13}
    for name in ('Face_00 Neck_01 Tail_04 L_Foot_00 L_Foot_05 R_Foot_00 R_Foot_05 '
                 'L_Arm_03 R_Arm_03 L_Finger_00 R_Finger_00 L_Finger_03 Spine_01').split():
        joint=(name,0,0,0)
        if joint not in timeline.joints:timeline.joints.append(joint)
        points[name]=16+timeline.joints.index(joint)
    assert len(timeline.joints)<=48
    (run/'audio_joints.json').write_text(json.dumps(points),'utf8')
    program,observations=timeline.finish(run,model)
    gen+=['static const Phase phases[]={',*['{%s},'%(','.join(map(str,c))) for c in chunks],'};',
          'static const Motion motion[]={',*['{"%s",%s},'%(v[0],','.join(map(str,v[1:]))) for v in metadata],'};',
          *program]
    (run/'moves.inc').write_text('\n'.join(gen))
    (run/'moves.json').write_text(json.dumps(proof,ensure_ascii=False,indent=1),encoding='utf8')
    assert jump_slain
    from vfx.pose import register
    ctl=dict(initial=0,jump_slain=jump_slain,wide_moves=True,reaction=ids['FLINCH'],slain=ids['DEATH'],captured=[ids['CAPTURE_PIT'],ids['CAPTURE_SHOCK']],
             pose_joints=register(run,model),watch_joints=watch,observations=observations,
             actions=True,combat=True,callback=True,preserve_area=True,grip_frames=600,grip_pose=True,encounter=dict(profile.ENCOUNTER,enraged_attack=round(stats['attack']*stats['rage_attack'],4)),moves=nodes)
    return clips,ctl

def convert(run,mod):
    """Compile the controller and GU assets before publishing the Hub manifest."""
    folder,model,mt,body,attack=load(run)
    model.units=88.;model.rig.local[:,:3,3]*=.88
    params=profile.build(run)
    stats=json.loads((run/'params/profile.json').read_bytes())
    tables,add,cam,blob=setup(run,model,attack,body,profile)
    recipe,over,links_after=bind(run,compile_graph(run))
    clips,ctl=output(run,recipe,over,links_after,model,mt,add,stats)
    ctl['attack_rows']=len(tables.rows)
    ctl['elemental_damage']=[[r['row'],r['power'],r['attribute']] for r in tables.metadata
                             if r['element']==4 and 0<r['attribute']<r['power']]
    lots=build_loot(run,ASSETS.stem)
    ctl['rewards']=lots['rewards']
    parts,tex,mats=art(folder,model)
    emit_ir(run/'ir',model.rig,parts,tex,mats,5,clips)
    subprocess.run([run/'writer-build/release/relink-monster-writer.exe',run/'ir',run/'encoded'],check=True)
    monster,payload=ASSETS.encode(run/'encoded',name='Lunagaron',names=['ルナガロン']+[None]*6+['冰狼龍','冰狼龙'],
        controller=ctl,joints=len(model.rig.parents),body=blob,attacks=tables,parameters=params,camera_body=cam,extra=lots['extra'])
    rom=mod/'romfs/nativeNX'
    write(rom/ASSETS.relative,payload)
    task=quest(rom,lots)
    portrait.attach(run,rom,monster,task)
    (run/'rows.json').write_text(json.dumps(tables.metadata,ensure_ascii=False,indent=1),encoding='utf8')
    print(len(payload),'ARC,',len(tables.rows),'rows,',sum(len(n.get('hits',[])) for n in ctl['moves']),'windows')
    return dict(monsters=[monster],quests=[task])
