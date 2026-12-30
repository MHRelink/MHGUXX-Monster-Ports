"""Compile ordered ThinkState, nested references, lot exclusions and authored motion parameters."""
import functools
import json
from collections import Counter
from params import tuning

ENTRY={'MAIN':'attack_stance_same_main_master','HIGH':'attack_stance_same_main_up_floor',
       'LOW':'attack_stance_same_main_down_floor','BLIND':'flash_routine','ANGRY':'cancel_angerbegin_routine',
       'TIRED':'cancel_tiredbegin_routine','RESTED':'cancel_tiredend_routine','SIGHT':'cancel_flashend_routine',
       'SPOT':'act_069','REACQUIRE':'act_053','CATCH':'combo_001','SEARCH':'attack_stance_no_target_routine'}
CATEGORIES={'Normal':0,'Move':1,'Attack':4,'Damage':9}
def name(k):
    return k.split('.')[-1].replace('Em133_00','').replace('Em133','').removeprefix('Enemy').lstrip('_')
def rootname(path):
    return path.lower().rsplit('/',1)[-1].split('.')[0].removeprefix('em133_').removeprefix('00_')
def readgraph(run):
    @functools.cache
    def graph(f):
        return json.loads((run/'brain'/(f+'.json')).read_bytes())
    return graph

def states(data):
    get=lambda i:data[str(i)]
    for k,r in data.values():
        if not k.endswith('.ThinkState'):continue
        dep=r['_ReferenceThinkData']
        called=rootname(get(dep)[1]['path']) if dep else None
        actions=[get(j) for j in r['_ActionList'] if get(j)[1].get('v0_Enabled',True)]
        edges=[]
        for i in r['_ConditionList']:
            transition=get(i)[1]
            assert transition['_IsUnderLayerEnd']==bool(called) and not transition['_IsActionEnd']
            c,v=get(transition['_Condition'])
            edges.append((name(c),v,transition['_NextStateID']))
        yield r['_ID'],actions,edges,called

def closure(graph,*roots):
    q=list(roots);out={}
    while q:
        f=q.pop()
        if f in out:continue
        # This reference is only reachable through CheckSubType(2), never on em133_00.
        if f=='attack_stance_flash_sub2':continue
        block=out[f]=list(states(graph(f)))
        assert block[0][0]==0 and len(set(r[0] for r in block))==len(block)
        q.extend(dep for i,ops,e,dep in block if dep)
    return dict(sorted(out.items()))

COND={
    'AiFsmCondition':('YES',None),'ActionEnd':('END',None),'BTCFeelingCheck':('MOOD','check_type'),
    'TargetDistanceCheck':('NEAR','_checkDistance'),'TargetLRCheck':('SIDE','lrCheck'),
    'TargetLRAngleCheck':('ANGLE','VisionRange'),'CheckTargetType':('TARGET','_CheckTargetType'),
    'CheckThinkTimer':('READY','_TimerUniqueId'),'CheckTargetDamageStatus':('HURT','_checkDamageStatus'),
    'FsmCheckUniqueStance':('STANCE','_checkStance'),'CheckUniqueStatus':('FORM','_checkStatus'),
    'CheckFormChangeRequest':('REQUEST','_checkState'),'CheckMadness':('MAD',None),
    'CheckThinkCounter':('COUNT','_CounterUniqueId'),'CheckIceWearingTimer':('COLD','type'),
    'ExistPreCatchTarget':('HELD',None),'RandomIntCase':('ROLL','PercentValue'),
    'CheckSubType':('SUBTYPE','_CheckSubType'),'RoutineLotCase':('LOT','_TransitionValue'),
    'BTCTargetRange':('RANGE','rangeType')
}
OP={
    'NoDamageReactionSet':('ARMOR',None),'NoDamageReactionReset':('VULNERABLE',None),
    'ThinkCounterAdd':('ADD','_CounterUniqueId'),'ThinkTimerReset':('TIMER','_TimerUniqueId'),
    'ThinkCounterClear':('CLEAR','_CounterUniqueId'),'NoCancelSet':('LOCK',None),
    'NoCancelReset':('UNLOCK',None),'WwiseSituationVoiceEvent':('WARNING','_SituationType'),
    'ClearActionRequest':('ACCEPT',None),'SetIsActiveIceWearingAddTimer':('CHARGE','_setting'),
    'SetTargetCatchThrowPos':('THROW','_CatchId'),'SetTargetPrevTarget':('RESTORE',None),
    'SetTargetOffset':('OFFSET',None),'RandomIntSet':('RANDOM','RandomValueSum'),
    'UpdateTarget':('TRACK','_UpdateType')
}
def seq(values):return ','.join(map(str,values))
def literal(v):return '{'+seq(v)+'}'
def array(typ,key,rows):
    return 'static const '+typ+' '+key+'[]={\n'+''.join(literal(r)+',\n' for r in rows)+'};'
def table(r):
    if r['_Category']==4:return 0
    assert r['_Category'] in (0,1) and 0<r['_TableNo']<1000
    return r['_Category']*1000+r['_TableNo']

def compile_graph(run):
    graph=readgraph(run)
    # Encounter entry and return-to-combat are distinct cancel branches.
    # Preserve the source order when multiple solo events share a frame.
    cancel=list(states(graph('cancel')))
    targets={state:dep for state,_,_,dep in cancel}
    edges={state:checks for state,_,checks,_ in cancel}
    priority=[]
    for name0,fields,state in edges[0]:
        flag=fields['checkCancelFlag']
        if flag not in (1,2,8,32,64,512):continue
        if flag in (1,8):
            assert len(edges[state])==1
            state=edges[state][0][2]
        tag={1:'SPOT',2:'REACQUIRE',8:'ANGRY',32:'TIRED',64:'RESTED',512:'SIGHT'}[flag]
        assert ENTRY[tag]==targets[state]
        priority.append(tag)
    assert len(priority)==6
    tables=closure(graph,*ENTRY.values())
    main=closure(graph,ENTRY['MAIN'])
    index={(f,i):j for j,(f,i) in enumerate(((f,i) for f in tables for i,*_ in tables[f]),1)}
    actions=[];slots={};ops=[];edges=[];rolls=[];nodes=[(0,0,0,0,0,0,0)]
    report=[];cases=[];binding={}
    ids={f:i for i,f in enumerate(tables)}
    for f,block in tables.items():
        data=graph(f)
        get=lambda n:data[str(n)][1]
        for i,commands,conditions,dep in block:
            first=len(ops);branch=len(edges);row=[]
            if dep:assert not commands
            for k,v in commands:
                tag=name(k)
                if tag.startswith('ActionSet'):
                    cat=CATEGORIES[tag.removeprefix('ActionSet')]
                    a=v['_ActionNo']
                    choice=(cat,a,v['_ActionOverWriteUniqueId'],v['_ActionTuneVariationDataID'],v['_motSeqFilterHashKey'])
                    assert all(get(v['_MotSeqUniqueFilter0'+str(t)])['_hash']==139421919 for t in range(3))
                    if choice not in slots:
                        slots[choice]=len(actions)
                        actions.append(choice)
                    op='PLAY';x=slots[choice];y=0
                    binding.setdefault(choice,[]).append(f'{f}:{i}')
                    row.append(f'{tag[9:]}{a} ow={choice[2]} tune={choice[3]} seq={choice[4]}')
                elif tag=='RoutineLotSet':
                    refs=v['_ConditionInfoList']
                    assert [r['_TransitionValue'] for k,r,t in conditions]==list(range(len(refs)))
                    op='LOT';x=len(rolls);y=len(refs)
                    for j,n in enumerate(refs):
                        item=get(n)
                        key=table(get(item['_TransitionActTbl']))
                        skips=[table(get(r)) for r in item['_CheckPrevTableInfoList']]
                        assert len(skips)<=4
                        weight=item['_TransitionRate']
                        assert 0<=weight<65536
                        rolls.append((key,weight,literal(skips+[0]*(4-len(skips)))))
                        dest=next(d for z,a,e,d in block if z==conditions[j][2])
                        cases.append((f,i,j,dest,key,weight,seq(skips)))
                    row.append(f'lot({x},{y})')
                elif tag=='BTAActionTableSet':
                    reg=get(v['_ActionTableInfo'])
                    assert reg['_Regist']
                    x=table(reg);y=v['set_type']
                    if not x:continue
                    op='TABLE';row.append(f'table({x})')
                else:
                    op,field=OP[tag];x=int(v[field]) if field else 0
                    y=v.get('_AddValue',0)
                    if op=='OFFSET':
                        assert v['_Offset']['x']==v['_Offset']['y']==0
                        x=round(100*v['_Offset']['z'])
                    if op in ('ADD','CLEAR'):assert 0<x<12
                    if op=='TIMER':assert 0<x<14
                    row.append(f'{op}({x},{y})')
                ops.append(('OP_'+op,x,y))
            summary=[]
            for k,v,t in conditions:
                code,fld=COND[k]
                n=v[fld] if fld else 0
                if code=='NEAR':
                    assert v['_DistanceType']==0
                    n=round(100*n)
                if code=='COUNT':assert v['_CheckType']==0 and 0<n<12
                if code=='RANGE':assert n in (0,1,2,3,5)
                if code=='STANCE':assert n==v['_stance']
                val=int(n);assert val==n
                inv=int(not v['v2_Condition'])
                cmp=v.get('_CheckValue',0)
                edges.append(('IF_'+code,inv,index[f,t],val,cmp))
                summary.append(('!' if inv else '')+f'{code}({val},{cmp})->{t}')
            child=index.get((dep,0),0)
            if dep and not child:assert (f,dep)==('flash_routine','attack_stance_flash_sub2')
            nodes.append((first,len(ops),branch,len(edges),child,ids[f],i))
            report.append((f,i,dep or '',','.join(row),' '.join(summary)))
    assert len(nodes)<65536 and max(len(edges),len(ops),len(rolls))<65536
    assert len({c[0] for c in cases if c[0] in main})==60
    tune,overrides,stance,cost=tuning.load(run,graph)
    moves=[];spec=[]
    for ix,choice in enumerate(actions):
        cat,act,ow,var,filterkey=choice
        param=tune[cat,act].get(var,{})
        if var: assert var in tune[cat,act],choice
        clips=overrides.get((cat,act,ow),{})
        if ow:assert clips,choice
        start,end=stance[cat,act]
        assert start in (0,1) and end in (0,1)
        # Parameter keys are read from EnemyCalcBlendRatioFromAngle,
        # EnemyNaviMove / EnemyTargetDistanceCheck and the source move nodes.
        moves.append((*choice,start,end,cost[cat,act],*[round(param.get(k,0.),5) for k in
                   (3543163172,639851111,3597933304,3104157193,2922935755,2542299633,3867740702,3204345220,3551450604,2597524151,1075190672,3395023280,4149501321,2686265566)]))
        spec.append(dict(id=ix,category=cat,action=act,ow=ow,variant=var,filter=filterkey,stance=[start,end],
                         cost=cost[cat,act],params=param,clips={f'{i}:{n}':v for (i,n),v in clips.items()},calls=binding[choice]))
    times=[0]*14
    for k,v in graph('think_param_data').values():
        if k.endswith('TimerData'):times[v['_UniqueId']]=round(v['_Timer']*60)
    ranges=[v['_RangeDistance'] for k,v in graph('range_data').values() if k.endswith('.RangeInfo')][:2]
    cold=[0]*3
    for k,v in graph('unique_data').values():
        if k.endswith('.TimerData'):cold[v['_Type']]=round(v['_CheckTime']*60)
        if k.endswith('.IceWearingChargeRate'):rate=v
        if k.endswith('.ColdData') and v['_actNo']==5000:add=v['_coldValue']
        if k.endswith('.Em133UniqueData'):caps=v
    header=['// Generated from the local em133_00 think tables.',
            'enum Condition {'+seq('IF_'+v[0] for v in COND.values())+'};',
            'enum Instruction {'+seq('OP_'+v[0] for v in OP.values())+',OP_PLAY,OP_TABLE,OP_LOT};',
            'enum Root {'+seq(f'ROOT_{tag}={index[f,0]}' for tag,f in ENTRY.items())+'};',
            'enum CancelFlag {'+seq(f'CANCEL_{tag}={1<<i}' for i,tag in enumerate(priority))+'};',
            'static const unsigned short cancels[]={'+seq('ROOT_'+tag for tag in priority)+'};',
            'enum AISettings {COLD_ADD=%d,COLD_MAX=%d,COLD_HP=%d,COLD_RATE=%d,MAD_HP=%d};'%(
                add,caps['_IceWearingValue'],rate['_HpVital'],rate['_IceWearingRate'],caps['_MadnessHpVitalPercentage']),
            'static const unsigned short cooldowns[14]='+literal(times)+';',
            'static const unsigned short ice_time[3]='+literal(cold)+';',
            'static const float distances[2][4]='+literal([literal(r) for r in ranges])+';',
            array('ActionSpec','intent',moves),array('Instruction','instructions',ops),
            array('Condition','conditions',edges),array('Option','options',rolls),array('Node','program',nodes)]
    (run/'program.inc').write_text('\n'.join(header)+'\n','utf8')
    (run/'intents.json').write_text(json.dumps(spec,ensure_ascii=False,indent=1),'utf8')
    entries={f:index[f,0] for f in tables}
    (run/'scripts.json').write_text(json.dumps(entries,indent=1),'utf8')
    for path,fields,body in [('decisions','file id reference operations tests',report),('choices','file id slot reference key weight exclude',cases)]:
        (run/(path+'.tsv')).write_text('\n'.join(['\t'.join(fields.split()),*['\t'.join(map(str,r)) for r in body]])+'\n','utf-8-sig')
    print('program',len(tables),'graphs',len(nodes)-1,'states',len(edges),'edges',len(rolls),'choices',len(spec),'action configurations')
    print('master',len(main),'graphs',sum(len(s) for s in main.values()),'states',sum(c[0] in main for c in cases),'choices')
    return spec
