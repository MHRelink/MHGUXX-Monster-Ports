"""Build GU animation samples from the user's Switch files, including mixed skeletons."""
from source import *
from rise_hud_inputs import hash_path
import json, numpy as np
from monster_ir import Clip

def channels(mt,bank,slot):
    # Some of the MR-specific clips have no complete descriptor set in their
    # bank. Match curve identifiers, not the incompatible 104/106/108 indices.
    ml=mt.banks[bank]
    entry=ml.motions[slot]
    end=entry['frames']
    assert entry['fps']==60 and end.is_integer() and 0<end<65535
    names=set(mt.model.rig.by_id)|{p['name'] for rig in mt.rigs for p in rig}
    by_key={hash_path(n):n for n in names}
    assert len(by_key)==len(names)
    base=entry['offset']
    table=struct.unpack_from('<Q',ml.data,base+24)[0]
    nb,nc=struct.unpack_from('<HH',ml.data,base+112)
    curves={}
    for ix in range(nc):
        index,flags,key,off=struct.unpack_from('<HHII',ml.data,base+table+ix*12)
        name=by_key[key]
        assert index<nb and (name in mt.model.rig.by_id or name.endswith('_IK2'))
        for kind in range(3):
            if flags&(1<<kind):
                curve=sb.Curve(ml.data,base,off,kind==1)
                assert (name,kind) not in curves
                curves[name,kind]=curve
                off+=20
    return int(end),curves

def sample(c,end):
    values=np.array(c.values,dtype=np.float64)
    if len(values)==1:return np.repeat(values,end+1,axis=0)
    frames=np.arange(end+1)
    times=np.asarray(c.times)
    i=np.clip(np.searchsorted(times,frames,side='right')-1,0,len(times)-2)
    t=np.clip((frames-times[i])/(times[i+1]-times[i]),0,1)[:,None]
    a,z=values[i],values[i+1]
    if not c.rotation:return a*(1-t)+z*t
    dot=(a*z).sum(1,keepdims=True)
    z=np.where(dot<0,-z,z)
    theta=np.arccos(np.clip(abs(dot),0,1))
    den=np.where(theta<1e-5,1,np.sin(theta))
    return np.where(theta<1e-5,a*(1-t)+z*t,(np.sin((1-t)*theta)*a+np.sin(t*theta)*z)/den)

def bake(mt,bank,slot):
    end,curves=channels(mt,bank,slot)
    keys=mt.model.rig.by_id
    tracks={}
    travel=np.zeros((end+1,4))
    for (name,k),c in curves.items():
        if name not in keys:continue
        v=sample(c,end)
        if k==0:v*=mt.model.units
        if name=='Root' and k==0:
            travel[:,:3]=v-v[0]
            # Horizontal movement and rotation are actor motion. Vertical
            # displacement remains on the rig, relative to GU's terrain pass.
            v[:,:]=v[:,1:2]*np.array([0,1,0])
        if name=='Root' and k==1:
            x,y,z,w=v.T
            yaw=np.unwrap(np.arctan2(2*(w*y+x*z),1-2*(y*y+z*z)))
            travel[:,3]=np.degrees(yaw-yaw[0])
            s,co=np.sin((yaw-yaw[0])/2),np.cos((yaw-yaw[0])/2)
            v=np.column_stack([co*x-s*z,co*y-s*w,co*z+s*x,co*w+s*y])
        tracks[keys[name],(1,0,2)[k]]=v.astype('f4')
    return Clip(end,tracks),travel

def combine(seq,cache):
    clips=[cache[x][0] for x in seq]
    keys=set().union(*(c.tracks.keys() for c in clips))
    result={}
    for k in keys:
        parts=[]
        for c in clips:
            if k in c.tracks:arr=c.tracks[k]
            else:
                neutral=next(x.tracks[k][0] for x in clips if k in x.tracks)
                arr=np.repeat(neutral[None,:],c.end+1,axis=0)
            parts.append(arr)
        result[k]=np.concatenate(parts)
    return Clip(sum(c.end+1 for c in clips)-1,result)


def pose_track(clip,keys,cache,root,terminal):
    """Separate LMT planar track. Only terminal animations bake their yaw."""
    from sequence import trajectory
    samples=np.concatenate([trajectory(cache[key][1]) for key in keys])
    assert len(samples)==clip.end+1
    x,z,yaw=samples.T
    if terminal:
        # Terminal callbacks do not turn GU actors. Keep the complete roll
        # and its final orientation through the subsequent landing pose.
        heading=np.radians(np.cumsum(yaw))
        prev=heading-np.radians(yaw)
        x,z=x*np.cos(prev)+z*np.sin(prev),z*np.cos(prev)-x*np.sin(prev)
        if np.max(abs(heading))>1.e-4:
            c,s=np.cos(heading/2),np.sin(heading/2)
            rx,ry,rz,rw=clip.tracks[root,0].copy().T
            clip.tracks[root,0]=np.column_stack((c*rx+s*rz,c*ry+s*rw,c*rz-s*rx,c*rw-s*ry)).astype('f4')
    path=np.stack((x,np.zeros_like(x),z),axis=1)
    assert np.linalg.norm(path,axis=1).max()<96
    if np.max(np.abs(path))<.005:return False
    clip.tracks[255,4]=np.cumsum(path,axis=0).astype('f4')
    return True

def mirror_flags(ml):
    offset=struct.unpack_from('<Q',ml.data,24)[0]
    count=struct.unpack_from('<I',ml.data,48)[0]
    return {struct.unpack_from('<H',ml.data,offset+72*i+8)[0] for i in range(count)
            if ml.data[offset+72*i+21]&1}

def adapt(model,clip,travel,flip,bank,slot):
    # MOTLIST528 row byte +21 selects the reflected copy even when the MOT
    # data and the display name are shared between two independent event lists.
    # A MOT can start at a nonzero root heading. The next phase inherits
    # actor facing, so both its curve and the visible rig must be relative
    # to that first heading. The dash and drift clips use -40, +50 or 180.
    root=clip.tracks.get((model.rig.by_id['Root'],0))
    if root is not None:
        x,y,z,w=root[0]
        angle=np.arctan2(2*(w*y+x*z),1-2*(y*y+z*z))
        if abs(angle)>1e-6:
            co,si=np.cos(angle),np.sin(angle)
            a,h=travel[:,0].copy(),travel[:,2].copy()
            travel[:,0]=a*co-h*si;travel[:,2]=h*co+a*si
            co,si=np.cos(angle/2),np.sin(angle/2)
            x,y,z,w=root.copy().T
            root[:]=np.column_stack((co*x-si*z,co*y-si*w,co*z+si*x,co*w+si*y))
    if flip:
        names=model.rig.by_id
        pairs={i:names[{'R_':'L_','L_':'R_'}.get(n[:2],n[:2])+n[2:]] for n,i in names.items()}
        remapped={}
        for (bone,k),arr in clip.tracks.items():
            if k==0:arr[:,1:3]*=-1
            if k==1:arr[:,0]*=-1
            remapped[pairs[bone],k]=arr
        clip=Clip(clip.end,remapped)
        travel[:,[0,3]]*=-1
    if bank==2 and slot in (583,584,603,604,790,798):
        # Fall loops are clipped by a floor test in the source FSM. GU already
        # grounds the actor, so stop the downward displacement at the floor.
        y=clip.tracks[model.rig.by_id['Root'],1][:,1]
        if slot in (790,798):y[:]=np.maximum(y,136)
        else:y[:]=np.maximum(y,0)
    return clip,travel

def preload(run,mt,keys):
    cache=run/'clips'
    cache.mkdir(exist_ok=True)
    out={}
    flips={bank:mirror_flags(ml) for bank,ml in mt.banks.items()}
    for bank,slot in keys:
        path=cache/f'{bank}-{slot}.npz'
        if not path.exists():
            clip,xyz=bake(mt,bank,slot)
            np.savez(path,travel=xyz,**{f'{a}_{k}':v for (a,k),v in clip.tracks.items()})
        with np.load(path,allow_pickle=False) as data:
            xyz=data['travel']
            out[bank,slot]=adapt(mt.model,Clip(len(xyz)-1,{tuple(map(int,k.split('_'))):data[k] for k in data if k!='travel'}),xyz,slot in flips[bank],bank,slot)
    return out
