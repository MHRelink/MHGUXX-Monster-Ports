"""Bounded secondary motion for the em100 CTC chains bound to fur.

Keep animation keys authoritative. Bake only missing rotations into the
same GU clips, so the solver costs nothing per frame at run time. The tail
skeleton, gameplay attachments, collision, motion root and jaws do not move.
"""
from functools import lru_cache
from pathlib import Path
import struct
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.signal import lfilter
from scipy.ndimage import gaussian_filter1d


@lru_cache(maxsize=2)
def chains(mod):
    out=[]
    wanted={(301,302,303),(311,312,313),(220,221,222)}
    for bank in (0,1):
        data=(mod/f'em100_00_{bank}.ctc').read_bytes()
        magic,version,_,_,count,total,_=struct.unpack_from('<4s6I',data)
        dt=struct.unpack_from('<f',data,28)[0]
        if (magic!=b'CTC\0' or version!=28 or len(data)!=80+count*80+total*112 or
            not np.isclose(dt,1/60,atol=1.e-6) or total!=count*3):
            raise ValueError('Unexpected em100 cloth table')
        for i in range(count):
            at=80+i*80
            if struct.unpack_from('<I',data,at)[0]!=3:raise ValueError('Expected two segments')
            rows=[80+count*80+(i*3+j)*112 for j in range(3)]
            ids=tuple(struct.unpack_from('<I',data,q+72)[0]for q in rows)
            if ids not in wanted:continue
            limits=tuple(struct.unpack_from('<f',data,q+84)[0]for q in rows[:2])
            g=np.array(struct.unpack_from('<3f',data,at+32))
            damp,mass,flex=struct.unpack_from('<3f',data,at+48)
            if not (0<damp<1 and 0<mass<=1 and 0<flex<.1 and all(0<t<1.6 for t in limits)):
                raise ValueError((ids,limits,damp,mass,flex))
            out.append((ids,limits,dt,g,damp,mass,flex))
    if {r[0]for r in out}!=wanted or len(out)!=3:raise ValueError('Missing paired mane/tail chains')
    return tuple(out)


def bake(mod,rig,tracks,yaw,pieces,matrix,watch):
    size=len(yaw)
    if size<6:return
    # Reassemble travel in a common frame only to evaluate acceleration.
    # Do not modify root displacement or the hunter-facing rotation.
    rot=Rotation.from_euler('y',yaw[:,None],degrees=True).as_matrix()
    path=tracks.get((255,4))
    origin=np.zeros((size,3),'f8')
    if path is not None:
        dp=np.diff(path,axis=0,prepend=path[:1])
        origin=np.cumsum((rot@dp[...,None])[...,0],axis=0)
    world={}
    for ids,limits,dt,g,damp,mass,flex in chains(mod):
        joints=[rig.by_id[i]for i in ids]
        if not all(rig.parents[b]==a for a,b in zip(joints,joints[1:])):
            raise ValueError(('Bad CTC attachment',joints))
        if any(j in watch for j in joints):raise ValueError('Do not animate gameplay anchors')
        if any(j not in joints and int(p) in joints for j,p in enumerate(rig.parents)):
            raise ValueError('Expected an isolated CTC branch')
        # An active source transform on any of the three nodes takes
        # precedence for the entire segment. Ramp at the joins as well.
        ramp=np.zeros(size,dtype='f8')
        offset=0
        for c,_,_ in pieces:
            n=c.end+1
            if not any(j in joints for j,u in c.tracks):
                f=np.arange(n)
                ramp[offset:offset+n]=np.sin(np.minimum(1.,np.minimum(f,n-1-f)/9.)*np.pi/2)**2
            offset+=n
        if not ramp.any():continue
        tail=ids[0]==220
        parent_bend=None
        for k,j in enumerate(joints[:2]):
            bind=rig.local[j,:3,:3]
            if not np.allclose(bind,np.eye(3),atol=1.e-5):raise ValueError('Unexpected CTC axes')
            # World-space trajectory of each unconstrained guide tip.
            # The pre-solver pose of the child also supplies its basis.
            frame=matrix(rig,tracks,j,size,world)
            child=matrix(rig,tracks,joints[k+1],size,world)
            axis=rig.local[joints[k+1],:3,3].astype('f8')
            length=np.linalg.norm(axis)
            if not 40.<length<170.:raise ValueError('Unexpected guide length')
            axis/=length
            basis=rot@frame[:,:3,:3]
            tip=(rot@child[:,:3,3,None])[...,0]+origin
            acc=np.zeros_like(tip)
            acc[1:-1]=np.diff(tip,n=2,axis=0)
            # Root snaps at a clip join must not whip either side of the mane.
            acc*=np.minimum(1.,length*.12/np.maximum(.0001,np.linalg.norm(acc,axis=1)))[:,None]
            force=(basis.transpose(0,2,1)@(g*(dt*dt)-acc)[...,None])[...,0]/length
            drive=np.cross(axis,force)
            # Small-angle, damped two-link response. CTC inputs drive the
            # coefficients, with a separate conservative skinning limit where
            # GU has no body-volume collision for the animated fur guides.
            drag=.19+damp+.04*(1.-k)
            spring=.061+flex*(2.8-.6*k)
            drive*=.46+.18*mass+.13*k
            if parent_bend is not None:drive-=parent_bend*.053
            theta=lfilter([1.],[1.,-(2.-drag-spring),1.-drag],drive*ramp[:,None],axis=0)
            cap=min(limits[k],np.deg2rad((4.5,7.)[k] if tail else (10.,15.)[k]))
            size_angle=np.maximum(1.e-12,np.linalg.norm(theta,axis=1))
            theta*=(cap*np.tanh(size_angle/cap)/size_angle)[:,None]
            # Limit high-frequency swings from a baked jump or swept tail.
            # Smooth only the additive motion, then pin each clip boundary.
            theta=gaussian_filter1d(theta,1.85 if tail else 1.48,axis=0,mode='nearest')*ramp[:,None]
            parent_bend=theta
            if not np.isfinite(theta).all():raise ValueError(('Unstable guide',ids))
            if float(np.max(np.abs(theta)))<1.e-5:continue
            q=Rotation.from_rotvec(theta).as_quat().astype('<f4')
            if (j,0) in tracks:
                # Never replace explicit LMT rotations in a composed action.
                q[ramp==0]=tracks[j,0][ramp==0]
            tracks[j,0]=q
