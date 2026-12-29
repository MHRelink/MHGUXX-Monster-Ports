"""Resolve AI action configurations to playable named nodes and phase overrides."""
from collections import defaultdict
import json
from moves import Recipe,moves

def bind(run,spec):
    # Retire v0.1 recipes whose two source actions are now joined at runtime.
    plan={r.name:r for r in moves() if not r.name.startswith(
        ('LEAP_', 'SLAM_BACK_', 'SLAM_FRONT_', 'STAB_', 'LONG_', 'FINISHER')) and r.name not in
        ('COMET','COMET_LOOP','COMET_END','COMET_UP','COMET_FAIL','COMET_FALL','MOON_DROP','MOON_DROP_R')}
    def add(name,n,bank,*ids):
        assert name not in plan
        plan[name]=Recipe(name,n,[(bank,i) for i in ids],'attack' if bank==2 else 'move')
        return name
    def mirror(tag):return (tag,tag+'_R')
    def pair(tag):return (tag+'_L',tag+'_R')
    # Arrival pose and opener are independent actions. Keep the attack follows
    # separate so the AI can recheck distance between the two halves.
    for label,bite,stab,near,long,leap,jump,hit,land,turn,arm,fin,body,fall,end in (
        ('L',331,805,817,821,593,606,603,604,716,707,830,842,846,848),
        ('R',204,808,818,822,573,586,583,584,730,727,833,843,847,849)):
        tag='_'+label
        add('FRONT'+tag,18,2,bite,343 if label=='L' else 213)
        add('AIM_STAB'+tag,5027,2,stab)
        add('THRUST'+tag,5028,2,near)
        add('THRUST_EXT'+tag,5028,2,near+2)
        add('THRUST_LONG'+tag,5033,2,long)
        add('JUMP_START'+tag,5046,2,leap)
        add('JUMP_WIDE'+tag,5046,2,leap+2)
        add('JUMP_HIT'+tag,42,2,jump,hit,land)
        add('JUMP_FAR'+tag,42,2,jump+1,hit,land)
        add('TURN_SECOND'+tag,5039 if label=='L' else 5043,2,turn)
        add('HIT_SECOND'+tag,5045 if label=='L' else 5044,2,arm)
        add('AIM_CLAW'+tag,5029,2,fin)
        add('AIM_WIDE'+tag,5029,2,fin+2)
        add('RIP'+tag,5030,2,body,fall,end)
        add('RIP_WIDE'+tag,5030,2,body+2,fall,end)
    add('RUN_START_L',21,0,27,71)
    add('RUN_START_R',21,0,30,72)
    add('CHASE_START_L',5007,0,159,71)
    add('CHASE_START_R',5007,0,162,72)
    add('RUN_R',21,0,72)
    for label,n,sl in [('CIRCLE_L',5011,263),('CIRCLE_R',5013,280),
                      ('PROWL_L',5012,271),('PROWL_R',5014,291),
                      ('WHEEL_L',5015,259),('WHEEL_R',5016,282),
                      ('BACK_R',13,324),('STEP_R',8,184),('RETREAT_R',9,204)]:
        add(label,n,0,sl)
    add('ICE_RIGHT',5000,2,675,676,678)
    add('WHEEZE_R',23,2,100,102)
    add('COMET_STUMBLE',5035,2,111,127,155)
    add('TIRED_DOWN',5016,3,16,17)
    add('DUAL_L',5013,2,710,722)
    add('DUAL_R',5014,2,690,702)
    # The same motion can occur under multiple source numbers. Those
    # configurations use their own cost, stance and turn/exit constraints.
    add('SEARCH',6,4,1)
    add('SEARCH_UP',19,4,117)
    normal={4:'TIRED',5:'PANT',6:'SEARCH',19:'SEARCH_UP',7:'REFRESH',10:'BARK',11:'ROAR',12:'GROWL',13:'LOWER',
            14:'TRANSFORM',15:'AWAKEN',20:'RELAX',22:'FRENZY',23:'HOWL',5000:'RISE'}
    for number,key in list(normal.items()):
        src=plan[key]
        normal[number]=(key,add(key+'_ALT',number,src.keys[0][0],src.keys[0][1]+1))
    add('FACE',1,0,85)
    movement={1:'FACE',10:'PIVOT',5004:'TURN',8:mirror('STEP'),9:mirror('RETREAT'),13:mirror('BACK'),21:pair('RUN_START'),
              5007:pair('CHASE_START'),5011:'CIRCLE_L',5013:'CIRCLE_R',5012:'PROWL_L',5014:'PROWL_R',
              5015:'WHEEL_L',5016:'WHEEL_R'}
    attack={1:mirror('MOON_RISE'),7:mirror('MOON'),8:mirror('MOON_UP'),9:mirror('TWIST'),
            10:mirror('TWIST_UP'),14:'COMET_SOLO',18:pair('FRONT'),19:pair('SIDE'),20:pair('SIDE_RISE'),
            23:mirror('WHEEZE'),24:pair('KICK'),29:pair('SCRATCH'),30:'SHOULDER_UP',31:pair('HEAD'),
            33:mirror('GRAB'),34:'PIN',35:'MISS',37:'POSITION',38:pair('TURN_BITE'),39:pair('UPPER'),
            42:pair('JUMP_HIT')+pair('JUMP_FAR'),43:mirror('HAMMER'),
            5000:('FREEZE','ICE_RIGHT'),5001:'COMET_RISE',5002:pair('FLURRY'),
            5003:'SWING_L',5011:'SWING_R',5013:'DUAL_L',5014:'DUAL_R',
            5005:'DRIFT_L',5015:'DRIFT_R',5007:'DRIFT_LR',5016:'DRIFT_RL',5008:'DRIFT_END_L',5017:'DRIFT_END_R',
            5010:'SLAM_L',5012:'SLAM_R',5019:'SHOULDER',5021:mirror('BREATH_UP'),
            5022:'BITE_R',5023:'BITE_L',5025:mirror('POUNCE'),5026:mirror('POUNCE_UP'),
            5027:pair('AIM_STAB'),5028:pair('THRUST')+pair('THRUST_EXT'),
            5029:pair('AIM_CLAW')+pair('AIM_WIDE'),5030:pair('RIP')+pair('RIP_WIDE'),
            5031:mirror('DOUBLE'),5032:pair('DIAGONAL'),5033:pair('THRUST_LONG'),5035:'COMET_STUMBLE',
            5036:mirror('BREATH_DOWN'),5039:'TURN_SECOND_L',5043:'TURN_SECOND_R',
            5044:'HIT_SECOND_R',5045:'HIT_SECOND_L',5046:pair('JUMP_START')+pair('JUMP_WIDE')}
    targets={0:normal,1:movement,4:attack,9:{5016:'TIRED_DOWN'}}
    from params.motions import TREE,inputs,MHR_MOTION_FORMAT_CODEC
    raw=inputs(run,[TREE])[TREE]
    trees=MHR_MOTION_FORMAT_CODEC.parse(raw.read_bytes(),label=raw.name)
    inherited=defaultdict(set)
    for entry in trees.slots:
        if entry.payload:
            for leaf in entry.payload.value.motion_references:
                inherited[leaf.bank_id,leaf.motion_id].add(entry.motion_id)
    phases=defaultdict(set)
    kinds={0:'Normal',1:'Move',4:'Attack',9:'Damage'}
    for r in json.loads((run/'params/motions.json').read_bytes()):
        if r['reachable'] is False:continue
        for c in r['clips']:
            phases[r['category'],r['action'],c['bank'],c['slot']].add(c.get('tree'))
    links=[];over={}
    for variant in spec:
        cat,act,ow=variant['category'],variant['action'],variant['ow']
        names=targets[cat][act]
        if isinstance(names,str):names=(names,)*2
        if len(names)==2:names*=2
        bound=[]
        for tag in names:
            base=plan[tag]
            assert all((kinds[cat],act,*key) in phases for key in base.keys),(cat,act,tag)
            if ow:
                tag+=f'_O{ow}'
                rules=[]
                for bank,slot in base.keys:
                    tree=phases[kinds[cat],act,bank,slot]
                    if tree=={None}:tree=inherited[bank,slot]
                    props=variant['clips']
                    matches=[props[key] for key in [f'{bank}:{slot}',*[f'50:{t}' for t in tree if t]] if key in props]
                    if len(matches)>1:assert all(p==matches[0] for p in matches)
                    rules.append(matches[0] if matches else {})
                assert any(rules),(act,tag,rules)
                if tag in over:assert rules==over[tag]
                over[tag]=rules
                plan[tag]=base._replace(name=tag,action=act)
            bound.append(tag)
        links.append(bound)
        variant['bound']=bound
    from pose_variants import expand
    selectors=expand(run,plan,spec,over,kinds,inherited)
    links=[x['bound'] for x in spec]
    # The same attack script continues after these early exits. In GU a
    # subclip must have its own move ID to permit a live, conditional exit.
    links_after={}
    suffixes={}
    from ground import checks
    ground,_=checks(run)
    for m in list(plan.values()):
        if m.name.startswith('DRIFT_'):control=1   # EnemyMotionFsmTimerCheck
        elif m.name.startswith('COMET_'):control=2 # EnemyMoveDistanceCheck
        elif m.name.startswith('SHOULDER'):control=3  # Em133TargetPositionCheck
        elif len(m.keys)>=3 and (m.action,*m.keys[-2]) in ground:control=4
        else:continue
        at=len(m.keys)-1 if control==4 else 2
        if control!=4:assert m.keys[1][1] in (127,128,483,780,781)
        rest=m.keys[at:];rules=over.get(m.name,[{}]*len(m.keys))
        after=rules[at:]
        key=(tuple(rest),str(after))
        if key not in suffixes:
            tag=m.name+'_END'
            suffixes[key]=tag
            plan[tag]=m._replace(name=tag,keys=rest)
            if any(after):over[tag]=after
        plan[m.name]=m._replace(keys=m.keys[:at])
        if m.name in over:over[m.name]=rules[:at]
        links_after[m.name]=[control,suffixes[key]]
    # Motion 135/136 is a separate end pose, not part of the chase start.
    add('CHASE_LOWER_L',5007,0,135);add('CHASE_LOWER_R',5007,0,136)
    # damage_005 and damage_009/act_055 return through Normal 7/20.
    # Preserve the monster's idle foot at the instant the reaction began.
    for base,end in [('SHOCK',20),('SHOCK_UP',120),('FALL_SHOCK',20)]:
        tag=base+'_ALT'
        assert plan[base].keys[-1]==(4,end-1)
        plan[tag]=plan[base]._replace(name=tag,keys=plan[base].keys[:-1]+[(4,end)])
    # damage_502 goes straight from 14 to 16 without a down loop.
    plan['FALL_FLASH']=Recipe('FALL_FLASH',0,[(3,i) for i in [74,76,77,17]],'reaction')
    # GU queues some ailments until the airborne reaction ends. For these
    # entries play exactly the source impact, then let GU start the status.
    for tag,impact in [('SLEEP',80),('SHOCK',79),('STUN',77)]:
        name='FALL_TO_'+tag
        plan[name]=Recipe(name,0,[(3,i) for i in [74,76,impact]],'reaction')
    plan['STUN_LANDED']=Recipe('STUN_LANDED',0,[(3,16),(3,17)],'hold')
    for v in spec:
        v['continuations']={n:links_after[n][1] for n in v['bound'] if n in links_after}
    assert len(plan)<=1024,len(plan)
    (run/'bindings.json').write_text(json.dumps(spec,ensure_ascii=False,indent=1),'utf8')
    (run/'links.inc').write_text('static const unsigned char direction[]={'+','.join(map(str,selectors))+'};\n'+
        'static const unsigned short resolved[][12]={\n'+
        ''.join('{'+','.join('M_'+x for x in names)+'},\n' for names in links)+'};\n','utf8')
    return list(plan.values()),over,links_after
