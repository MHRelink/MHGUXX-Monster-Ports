"""Audit damage branches, animated sidedness and timers against the MR tables."""
import json
from think_compile import readgraph,states


def damage_tables(run,tune,motions):
    src=readgraph(run)
    lines=['condition\tpart_or_index\tdamage_script']
    # Only dispatch actual part thresholds as flinches. The grouped meter
    # has its own category and is not a synonym for either rear limb.
    for k,index,script in [('stand_parts',range(8),1),('stand_parts_break',[0,2,3,5],2),
                           ('fly_parts',range(8),4),('fly_parts_break',[0,2,3,5],4),
                           ('stand_multi_parts',[1,3],[3,16]),('fly_multi_parts',[1],4)]:
        nodes=list(states(src(k+'_damage')))
        lookup={n:sub for n,_,_,sub in nodes}
        routes={r['_CheckNo']:lookup[to] for event,r,to in nodes[0][2] if '_CheckNo' in r}
        for i,part in enumerate(index):
            number=script if isinstance(script,int) else script[i]
            assert routes[part]==f'damage_{number:03}',routes
            lines.append(f'{k}\t{part}\t{routes[part]}')
    durations={}
    for n in [1,2,3,4,7,16]:
        for key,values in src(f'damage_{n:03}').values():
            if not key.endswith('SetDamage'):continue
            a=values['_ActionNo']
            var=values['_ActionTuneVariationDataID']
            phases=[r for r in motions if r['category']=='Damage' and r['action']==a and r['reachable'] is not False]
            if n in (1,2):
                slots={c['branch']:c['slot'] for r in phases for c in r['clips']}
                base=(0 if a in (8,1) else 100)+(1 if n==1 else 6)
                assert [slots[k] for k in ('Front','Left','Right','BackLeft','BackRight')]==[
                    base+i+int(n==2 and i>0) for i in range(5)]
            tag={9:'DOWN_L',10:'DOWN_R',5004:'DOWN_L_UP',5005:'DOWN_R_UP',
                 5014:'SHATTER',5015:'SHATTER_UP',15:'FALL'}.get(a)
            if tag:
                param,={e['fields']['_CheckTime'] for r in phases for e in r['exit']
                        if e['condition']=='EnemyMotionFsmTimerCheck'}
                durations[tag]=round(tune[9,a][var][param]*60)
    assert len(durations)==7 and durations['SHATTER']==durations['SHATTER_UP']
    (run/'responses.tsv').write_text('\n'.join(lines)+'\n',encoding='utf8')
    (run/'hold.json').write_text(json.dumps(durations),encoding='utf8')
    return durations


# List the actual script links, including the actions used after the status
# expires. Duplicated 3/31 and 3/16 clips do not imply a shared action ID.
def reaction_routes():
    out={}
    for suffix,low,high,down_l,down_r,stun,sleep,paralysis,trap,refresh,break_ice in [
        ('',8,1,9,10,5002,11,13,5009,7,5014),
        ('_UP',21,22,5004,5005,5006,5001,5000,5010,20,5015)]:
        for prefix,action in [('FLINCH',low),('HEAVY',high)]:
            for side in ('','_L','_R','_BL','_BR'):
                out[prefix+side+suffix]=[action]
        out['DOWN_L'+suffix]=[down_l]
        out['DOWN_R'+suffix]=[down_r]
        for side in ('','_L'):
            out['STUN'+side+suffix]=[stun,5003]
        out['SLEEP'+suffix]=[sleep,12]
        for foot in ('','_ALT'):
            out['SHOCK'+suffix+foot]=[paralysis,trap,('Normal',refresh)]
        for tag in ('SHATTER','CRACK'):
            out[tag+suffix]=[break_ice]
    out.update(PIT=[2,7],PIT_SLEEP=[3,7],PIT_SHOCK=[4,7],PIT_STUN=[5,7],
        FALL=[14,15,16],FALL_STUN=[14,5013,5003],FALL_FLASH=[14,16],
        FALL_SLEEP=[19,20,12],FALL_SHOCK=[17,18,('Normal',7)],
        FALL_SHOCK_ALT=[17,18,('Normal',7)],TIRED_DOWN=[5016],
        FALL_TO_SLEEP=[19],FALL_TO_SHOCK=[17],FALL_TO_STUN=[14],STUN_LANDED=[5013,5003])
    for name,ids in [('DEATH',[1]),('AIR_DEATH',[2,3]),('DEAD_L',[5000]),('DEAD_R',[5001]),
                     ('PIT_DEATH',[5002]),('CAPTURE_PIT',[5003]),('CAPTURE_SHOCK',[5004])]:
        out[name]=[('Die',i) for i in ids]
    return {name:[i if isinstance(i,tuple) else ('Damage',i) for i in ids] for name,ids in out.items()}


def recovery_states(run,recipe,catalog):
    from collections import defaultdict
    st=readgraph(run)('runtime_unique_stance_data')
    end={(c['_category'],v['_actionNo']):v['_endStance']
         for k,c in st.values() if k.endswith('.CategoryData')
         for i in c['_actionList'] for v in [st[str(i)][1]]}
    media=defaultdict(set)
    for r in catalog:
        if r['reachable'] is not False:
            media[r['category'],r['action']].update((x['bank'],x['slot']) for x in r['clips'])
    routes=reaction_routes()
    rows=['move\taction_links\texit_stance']
    values=[]
    assert {m.name for m in recipe if m.keys[0][0]==3}==set(routes)
    for m in recipe:
        result=0
        if m.name in routes:
            keys=routes[m.name]
            assert set(m.keys)<=set().union(*(media[key] for key in keys)),m
            assert all(media[key].intersection(m.keys) for key in keys),m
            kind,num=keys[-1]
            if kind!='Die':
                result=end[{'Normal':0,'Damage':9}[kind],num]+1
                assert result in (1,2)
            rows.append(f'{m.name}\t{keys}\t{result-1 if result else ""}')
        values.append(str(result))
    (run/'recovery.tsv').write_text('\n'.join(rows)+'\n',encoding='utf8')
    return 'static const unsigned char recovery_stance[N_MOVES]={'+','.join(values)+'};'
