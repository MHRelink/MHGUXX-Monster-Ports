"""Bake matching left/right skeletal tracks from local MOD3 pair IDs, including root yaw."""
from timeline import *
from iceborne import compile_pose_evaluation
from monster_ir import Clip
import numpy as np
import struct


def mirror_map(m):
    p = struct.unpack_from('<Q',m.data,48)[0]
    n = len(m.rig.parents)
    pairs = [m.data[p+i*24+3] for i in range(n)]
    pairs = [i if v==255 else v for i,v in enumerate(pairs)]
    if any(v>=n or pairs[v]!=i for i,v in enumerate(pairs)):
        raise ValueError("Non-reciprocal joint mirror map")
    reflection = np.diag([-1.,1.,1.,1.])
    if not np.allclose(reflection @ m.rig.local @ reflection,m.rig.local[pairs],atol=.3):
        raise ValueError("Asymmetric bind pose needs explicit correction")
    return pairs


def bake(m,mt,bank,i,pairs):
    raw,a=mt.lookup(bank,i)
    pose=compile_pose_evaluation(a,m.functions)
    mirror=bool(a.header.flags2 & 0x10)
    unknown=[d.message for d in pose.diagnostics if d.level=='ERROR' and not
             (mirror and d.message=="Mirroring requires native joint-remapping context")]
    if unknown:
        raise ValueError((bank,i,unknown))
    n=a.header.frame_count
    tracks={}
    for b in pose.bindings:
        j=int(b.target) if b.target is not None else 255
        u=b.usage
        if (j==255 and u not in (3,4)) or (j!=255 and u not in (0,1,2)):
            raise ValueError((i,j,u))
        if mirror and j<255:
            j=pairs[j]
        if (j,u) in tracks:
            raise ValueError("duplicate animation channel")
        x=np.array([b.curve.sample(float(f))for f in range(n)],dtype='<f4')
        if u in (0,3):
            x=x[:,[1,2,3,0]]
            if mirror:
                x[:,1:3]*=-1
        elif u in (1,4):
            x*=m.scale
            if mirror:
                x[:,0]*=-1
            if u==4:
                x-=x[0].copy()
        if not np.isfinite(x).all():
            raise ValueError("non-finite sample")
        tracks[j,u]=x
    return Clip(n-1,tracks)


def root_yaw(c):
    q=c.tracks.get((255,3))
    if q is None:
        return np.zeros(c.end+1,dtype='f4')
    x,y,z,w=q.T
    rad=np.unwrap(np.arctan2(2*(w*y+x*z),1-2*(y*y+x*x)))
    return np.rad2deg(rad-rad[0])


def save_cache(path,clip):
    buf=bytearray(struct.pack("<2I",clip.end+1,len(clip.tracks)))
    for (j,u),arr in sorted(clip.tracks.items()):
        buf.extend(struct.pack('<BB',j,u))
        buf.extend(arr.astype('<f4').tobytes())
    write(path,buf)


def cached(run, key):
    b=(run/'baked'/key).read_bytes()
    n,count=struct.unpack_from('<II',b)
    o=8
    tracks={}
    for _ in range(count):
        j,u=struct.unpack_from('<2B',b,o)
        d=4 if u in (0,3) else 3
        a=np.frombuffer(b,'<f4',n*d,o+2).reshape(n,d)
        o+=2+a.nbytes
        tracks[j,u]=a
    if o!=len(b):
        raise ValueError("Bad sample file")
    return Clip(n-1,tracks)


def prepare(run, keys):
    m,mt,_=read_inputs(run/"ice"/PREFIX)
    pairs=mirror_map(m)
    target=run/"baked"
    target.mkdir(exist_ok=True)
    for k in keys:
        bank,i=map(int,k.split("."))
        if (target/k).is_file():
            continue
        c=bake(m,mt,bank,i,pairs)
        save_cache(target/k,c)
        pos=c.tracks.get((255,4),np.zeros((1,3)))
        print(k,c.end+1,len(c.tracks),*[round(float(x))for x in pos[-1]],round(float(root_yaw(c)[-1])),flush=True)


if __name__=="__main__":
    run=Path(sys.argv[1])
    motions=json.loads((run/"motions.json").read_bytes())
    # Combat motions and directly linked movement, roar, damage, death and facial layers.
    selection={0:set(range(96)),
               2:set(range(233)),3:set(range(109)),4:{1,2,3,4,5,16,20,23,25,26,28,32,35,36,38,42,64,66,67,68,69,71,86,87,88,89,90,91,92,93,94,100,101,102,103,118,119,120,121,122,123,124,125,126,127,129},
               6:{21,22,23,24,268,269,270,271,272,273,274,275,276,277,278,279,280,281}}
    keys=sys.argv[2:] or [f"{b}.{i}"for b in [6,2,0,3,4]for i in sorted(selection[b])if f"{b}.{i}"in motions]
    prepare(run,keys)
