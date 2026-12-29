"""Stable attachment order for the Switch instance. Validated again while compiling EPV."""
import json
import unicodedata

NAMES = (['Root','Cog','Spine_00','Spine_01','Spine_02','Neck_00','Neck_01',
          'Head_00','Face_00','Chin_00','EM_Laser','Tongue_00','Tongue_01',
          'Thorn_04','Thorn_07','Thorn_08','Tail_00','Tail_02','Tail_03','Tail_04',
          'Tail_05','Tail_06'] + [
             side+'_'+joint for side in 'LR' for joint in
             ('Arm_02','Arm_02_S','Arm_03','Finger_00','Finger_02','Finger_03',
              'Finger_04','Finger_06','Finger_08','Finger_10','Leg_00','Leg_01',
              'Leg_02','Foot_00','Foot_05')])

def attachment(raw):
    name=unicodedata.normalize('NFKC',raw)
    # 178 misspells the left foot. Two effects use a wide root name or 0.
    name={'root':'Root','0':'Root','L_Foot_0':'L_Foot_00'}.get(name,name)
    if not name:return -1
    return NAMES.index(name)

def register(run,model):
    ids={n:model.rig.by_id[n] for n in NAMES}
    assert len(ids)==len(NAMES)<=64 and max(ids.values())<255
    (run/'pose_joints.json').write_text(json.dumps(ids,indent=1),'utf8')
    return list(ids.values())
