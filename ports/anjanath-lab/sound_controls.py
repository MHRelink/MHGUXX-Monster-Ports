"""em100 Wwise TIML controls at the actual source frame of each sound.

Keep controls in clip time. In particular a joined clip must not inherit
the preceding foot's strength or the preceding motion's volume envelope.
"""
from timeline import read_timl_data_bytes, TIMELINE_PARAMETER_LABELS
from struct import unpack_from
from math import isfinite


# The two IDs in each row are the TIML transform and soundbank RTPC,
# respectively, read from +20 and +24 of the local Iceborne WWGP v3.
# WWCT array indices (0 and 3) are NOT TIML channel letters (A and G).
BINDINGS={
    "em_fs_variation_move": (0x54acfe4b,3634656847),
    "em_timline_vol": (0xbdcf5b7e,1993422278),
}


def validate_bindings(ice):
    data=(ice/'em/em100/00/sound/em100_00.wwct').read_bytes()
    if data[:8]!=b'WWCT\x06\0\0\0':raise ValueError('Expected em100 WWCT v6')
    for name,ids in BINDINGS.items():
        if b'sound\\em\\wwgp\\'+name.encode()+b'\0' not in data:
            raise ValueError('Missing WWCT motion control '+name)
        # Earlier, incremental bakes have the actor WWCT and banks but did
        # not retain the two common WWGP files.
        source=ice/'sound/em/wwgp'/(name+'.wwgp')
        if source.exists():
            row=source.read_bytes()
            if row[:8]!=b'WWGP\x03\0\0\0' or unpack_from('<II',row,20)!=ids:
                raise ValueError('Changed TIML binding '+name)


def controls(raw,action):
    result={}
    if not action.header.timl_offset:return result
    data=read_timl_data_bytes(raw,data_offset=action.header.timl_offset,entry_id=action.id)
    for block in data.types:
        if TIMELINE_PARAMETER_LABELS.get(block.timeline_parameter_hash)!='nWwiseTimeline::GameParameter':
            continue
        for transform in block.transforms:
            key=transform.datatype_hash
            if key not in {v[0]for v in BINDINGS.values()} or key in result:
                raise ValueError(('Unexpected Wwise timeline channel',action.id,key))
            values=transform.keyframes
            if not values or values[0].frame_timing!=0 or any(
                not isfinite(x.value) or x.interpolation not in (0,1,2) or x.easing!=2
                or (i and x.frame_timing<=values[i-1].frame_timing) for i,x in enumerate(values)):
                raise ValueError(('Unsupported TIML control curve',action.id,key))
            result[key]=values
    return result


def sample(keys,frame,default):
    if not keys:return default
    for a,b in zip(keys,keys[1:]):
        if frame>=b.frame_timing:continue
        t=max(0.,(frame-a.frame_timing)/(b.frame_timing-a.frame_timing))
        if a.interpolation==0:return a.value
        if a.interpolation==2: # TIML quadratic ease-in/out
            t=2*t*t if t<.5 else 1-2*(1-t)**2
        return a.value+(b.value-a.value)*t
    return keys[-1].value


def parameters(tracks,frame):
    step=sample(tracks.get(BINDINGS['em_fs_variation_move'][0]),frame,-1.)
    level=sample(tracks.get(BINDINGS['em_timline_vol'][0]),frame,0.)
    if not (step==-1 or 0<=step<=10) or not -9<=level<=3:
        raise ValueError(('Invalid Wwise source parameters',frame,step,level))
    return round(1000*step),round(1000*level)
