from sources import *
from collections import defaultdict
from physiology import TARGET_HP, PART_SCALE
import struct
from action_params import actions
from zlib import crc32


# ap2 v2 rows use the game's mNameCrc asset key. The physical slot in
# ActionParam2 is NOT the THK action enum. Read only the classes needed by
# this controller. The names follow the ACTION enum of local em100_00.
CLASSES = {
    7:'WALK',8:'DASH',9:'FOX_WALK',16:'TIRED_WALK',17:'TIRED_DASH',
    18:'BITE',19:'STEP_BITE',20:'ROUND_BITE',21:'ROUND_BITE_SHORT',
    22:'ROUND_TO_BITE_L',23:'ROUND_TO_BITE_R',24:'TURN_BITE_BEHIND',
    25:'TURN_BITE_NEAR',26:'TURN_TO_BITE_L',27:'TURN_TO_BITE_R',28:'DASH_BITE',
    29:'DASH_TO_BITE',30:'SIDE_BITE',31:'RUSH_BITE',33:'TAIL_WIND',
    34:'JUMP_ATTACK',35:'JUMP_ATTACK_2',36:'JUMP_ATTACK_WALL_DOWN',37:'JUMP_ATTACK_HIGH',
    38:'SIDE_KICK',43:'SIDE_TACKLE',44:'MID_RANGE_ATTACK',45:'MID_RANGE_ATTACK2',
    49:'BITE_2REN',50:'BITE_3REN',51:'BITE_2REN_COMBO',52:'NEAR_CATCH_ATTACK',57:'CORNER_BITE',
    74:'RIDE_RAGE_HEAD',75:'RIDE_RAGE_BODY',76:'RIDE_RAGE_TAIL',77:'RIDE_RAGE_TAIL_LV2',
    78:'RIDE_RAGE_CRASH_HEAD',79:'RIDE_RAGE_CRASH_BODY',80:'RIDE_RAGE_CRASH_TAIL',
    81:'RIDE_RAGE_CRASH_TAIL_LV2',92:'BREATH_SHOOT_IN',93:'BREATH_SHOOT_L',94:'BREATH_SHOOT_R',
    148:'DAMAGE_PARALYSE',149:'DAMAGE_SLEEP',151:'DAMAGE_STUN',152:'DAMAGE_NOSE_BREAK',
    153:'DAMAGE_TAIL_BREAK',168:'DAMAGE_DOWN',169:'DAMAGE_DOWN_MAX',170:'DAMAGE_RIDE_DOWN',
    172:'DAMAGE_TRAP_FALL',203:'BREATH_SHOOT_IN_G',204:'BREATH_SHOOT_L_G',205:'BREATH_SHOOT_R_G',
}

def tuning(data):
    by_name={~crc32(('ACTION::'+name).encode('ascii'))&0x7fffffff:key for key,name in CLASSES.items()}
    result=defaultdict(dict)
    for r in actions((data/'em100.actp2').read_bytes())['rows']:
        key=by_name.get(r['name_id']&0x7fffffff)
        if key is None:continue
        if not (r['name'].startswith(('mActStamina','mTurnThreshold','mArrivalDist','mAdjust','mLimitDist',
                                      'mNextTargetVec','mGoalOffset','mCamShakeParam','mPoint2DecideRate',
                                      'mLowBlendRange','mLowBlendRate','mLoopTime','mbTimerStartMot'))):continue
        result[key]['record']=r['slot']
        result[key][r['name']]=r['value']
    for key in (7,8,18,19,33,34,35,92,93,94):
        if key not in result:raise ValueError(f'Missing em100 action parameter {key}')
    return result


def tune_c(params):
    out=['typedef struct {float arrival,turn,adjust,limit,x,z,min_range,max_range,y_offset,z_offset,decision; unsigned shake;} ActionTune;',
         'static const ActionTune act_tune[215]={']
    for key,row in sorted(params.items()):
        g=row.get
        x,_,z,_=g('mNextTargetVec',[0]*4)
        values=(g('mArrivalDist',0),g('mTurnThresholdDeg',0),
                60*g('mAdjustSec',g('mAdjustTransSec',0)),g('mAdjustLimitDist',0),x,z,
                g('mLimitDistMin',0),g('mLimitDistMax',0),g('mGoalOffsetY',0),g('mGoalOffsetZ',0),
                g('mPoint2DecideRate',0))
        out.append(f'[{key}]={{'+','.join(f'{x:.6f}f' for x in values)+f',{int(g("mCamShakeParam",0))}}},')
    out.append('};')
    return '\n'.join(out)+'\n'


def injury_rules(data,params):
    # Iceborne em_dmg v18. The damage kind is distinct from the ACTION
    # enum, the GU reaction slot and the motion list index.
    raw=(data/"em100.em_dmg").read_bytes()
    if len(raw)!=7620 or struct.unpack_from("<2I",raw,4)!=(18,190):
        raise ValueError("Unsupported normal Anjanath reaction schema")
    rows={i:a for i,a,*_ in struct.iter_unpack("<10i",raw[20:])}
    selected={k:rows[k] for k in (1,2,17,65,66,67,84,85,87,92,96,111,112,113,114,116,121,122)}
    if tuple(selected.values())!=(146,145,169,153,152,168,197,200,199,172,178,195,196,148,149,151,179,170):
        raise ValueError("Wrong monster action set for damage reactions")
    # Authored unassisted knockdowns get a separate hold after the fall.
    # Ailments have quest-level timers and must not reuse these defaults.
    times={k:round(60*params[rows[k]]["mLoopTime"]) for k in (17,67,122)}
    if not all(0<n<=3600 for n in times.values()):
        raise ValueError("Unexpected ground interval")
    return dict(action_by_damage=selected,hold_frames=times)


def emit(folder,run):
    data=folder/"data"
    rage=struct.unpack_from("<I15f",(data/'em100.dtt_agr').read_bytes(),80)
    stamina=struct.unpack_from("<f5If",(data/'em100.dtt_sta').read_bytes(),80)
    params=tuning(data)
    write(run/'action-tuning.json',json.dumps(params,indent=1).encode())
    rules=injury_rules(data,params)
    write(run/'damage-rules.json',json.dumps(rules,indent=1).encode())
    costs=[0]*215
    for action,values in params.items():
        costs[action]=values.get("mActStamina",0)
    if not (rage[0]==370 and rage[1]==150 and stamina[0]==50 and stamina[1]==500):
        raise ValueError("Unexpected MR tuning table")
    fields=dict(RAGE_LIMIT=rage[0],RAGE_TIME=60*rage[1],RAGE_SPEED=rage[2],EXHAUST_TIME=60*stamina[0],
               STAMINA_MAX=stamina[1],EXHAUST_SPEED=stamina[-1],JAW_LIMIT=150*PART_SCALE)
    text=''.join(f'#define {key} {value:.5f}f\n'for key,value in fields.items())
    text+=f'#define SOLO_HP {TARGET_HP}u\n'
    text+='static const uint8_t stamina_cost[] = {'+','.join(map(str,costs))+'};\n'
    text+=tune_c(params)
    write(run/'gen/values.inc',text.encode())
    return rules


if __name__=="__main__":
    run=Path(sys.argv[1])
    emit(run/"ice"/PREFIX,run)
