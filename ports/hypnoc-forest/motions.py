"""Bake the three FSKL layers from em078/em082 into a GU 1.4 motion list.

The cache is only used for clips whose complete source layers still match
em074. New or changed slots use the same Hermite and root extraction rules
as mhfz-monster-port. All file pointers in copied LMT clips are relocated.
"""
from bisect import bisect_left
from math import cos, sin, tau, isfinite
from struct import pack, pack_into, unpack_from


def u32(b, p):
    return unpack_from('<I', b, p)[0]


def directory(mot):
    bank = {}
    assert u32(mot, 4) == 56
    for group in range(7):
        count, pos = unpack_from('<II', mot, 8*group)
        assert count <= 100
        for i in range(count):
            start = u32(mot, (pos & ~3)+4*i)
            if start == 0xffffffff:
                continue
            n = u32(mot, start+8)
            assert n >= 20 and start+n <= len(mot) and group < 6
            bank[group*100+i] = mot[start:start+n]
    return bank


def skeleton(raw):
    assert unpack_from('<8I',raw) == (0xc0000000,49,len(raw),0,2,20,0,45)
    joints = []
    for i in range(48):
        header = 32+i*268
        assert unpack_from('<4I',raw,header) == (0x40000001,1,268,i)
        assert u32(raw, header+80) == (0 if i<32 else 1 if i<40 else 2 if i<45 else 3)
        joints.append([unpack_from('<3f',raw,header+offset) for offset in (28,44,60)])
    return joints


def layers(bank, slot):
    # Each channel uses its own idle pose for a missing layer.
    return tuple(bank.get(i+slot,bank[i+1]) for i in (0,200,400))


def curve(data, p):
    kind,count,size = unpack_from('<3I',data,p)
    mask = kind & 511
    assert mask and not mask & (mask-1) and kind >> 31
    axis = mask.bit_length()-1
    fmt = {0x12:'<4h', 0x22:'<4f'}[(kind>>16)&255]
    stride = 8 if fmt=='<4h' else 16
    count &= 65535
    assert count and 12+stride*count == size
    unit = 1 if stride==16 else tau/16384 if 3<=axis<6 else 1/16
    keys = [unpack_from(fmt,data,p+12+i*stride) for i in range(count)]
    times = [key[1] for key in keys]
    assert sorted(times)==times and times[-1]<=65535

    def sample(t):
        if t <= times[0]: return keys[0][0]*unit
        if t >= times[-1]: return keys[-1][0]*unit
        j = bisect_left(times,t)
        v0,t0,_,m0 = keys[j-1]
        v1,t1,m1,_ = keys[j]
        if t==t1: return v1*unit
        dt = t1-t0
        u = (t-t0)/dt
        v = 1-u
        return unit*(v0*(1+2*u)*v*v+v1*(3-2*u)*u*u+dt*(m0*u*v*v-m1*u*u*v))
    return axis, times[-1], sample, size


def quaternion(v):
    x,y,z = [sin(c*.5) for c in v]
    a,b,c = [cos(c*.5) for c in v]
    return (x*b*c-a*y*z, a*y*c+x*b*z, a*b*z-x*y*c, a*b*c+x*y*z)


def bake(joints, sources):
    curves = []
    last = 0
    for layer, data in enumerate(sources):
        assert u32(data,4)==(32,8,5)[layer]
        p = 20
        for _ in range(u32(data,4)):
            track = {}
            k = p+12
            for _ in range(u32(data,p+4)):
                axis,end,sample,size = curve(data,k)
                assert axis not in track
                track[axis] = sample
                last = max(last,end)
                k += size
            p += u32(data,p+8)
            assert p==k
            curves.append(track)
        assert p==len(data)
    assert last==int(last) and 0<last<=1200
    frames = int(last)+1
    tracks = []
    for bone,track in enumerate(curves):
        for group,usage in enumerate((2,0,1)):
            rest = joints[bone][group]
            fns = [track.get(group*3+i) for i in range(3)]
            if not any(fns): continue
            pts = []
            for t in range(frames):
                v = tuple(fn(t) if fn else rest[i] for i,fn in enumerate(fns))
                if usage==0:
                    q = quaternion(v)
                    if pts and sum(a*b for a,b in zip(q,pts[-1]))<0: q = tuple(-k for k in q)
                    pts.append(q)
                else:
                    pts.append((*v,0.))
            if all(pt==pts[0] for pt in pts): pts = pts[:1]
            if bone==1 and usage==1:
                origin = pts[0]
                path = [tuple(a-b for a,b in zip(pt,origin)) for pt in pts]
                tracks.append((255,4,path))
                pts = [(*rest,0.)]
            tracks.append((bone,usage,pts))
    return frames,tracks


def put_track(out, pos, bone, usage, points):
    rotation = usage==0
    kind = (2 if rotation else 1) if len(points)==1 else (6 if rotation else 4)
    pack_into('<4Bf8x4f',out,pos,kind,usage,0,bone,1.,*points[0])
    if len(points)==1: return
    if not rotation:
        lo = [min(a) for a in zip(*points)]
        rng = [max(a)-x for x,a in zip(lo,zip(*points))]
        pack_into('<I',out,pos+32,len(out))
        out.extend(pack('<8f',*rng,*lo))
    pack_into('<II',out,pos+8,8*len(points),len(out))
    for i,pt in enumerate(points):
        step = int(i+1<len(points))
        if rotation:
            value = step<<56
            for k,v in enumerate(pt):
                n = int(abs(v)*4095.75+.5)
                value |= (0x3fff-n if v<0 else n) << (42-14*k)
            out.extend(pack('<Q',value))
        else:
            xyz = [int((pt[k]-lo[k])*65535/rng[k]+.5) if rng[k] else 0 for k in range(3)]
            out.extend(pack('<4H',*xyz,step))


def write_clip(out, slot, frames, tracks):
    out.extend(bytes(-len(out)%16))
    p = len(out)
    pack_into('<I',out,8+slot*4,p)
    out.extend(bytes(64+36*len(tracks)))
    pack_into('<4I',out,p,p+64,len(tracks),frames,0xffffffff)
    pack_into('<fI',out,p+44,1.,0x800000)
    for i,(bone,usage,points) in enumerate(tracks):
        if bone==255:
            pack_into('<3f',out,p+16,*points[-1][:3])
        put_track(out,p+64+36*i,bone,usage,points)
    events = len(out)
    pack_into('<I',out,p+52,events)
    out.extend(bytes(4*72))
    for k in range(4):
        pack_into('<II',out,events+72*k+64,1,len(out))
        out.extend(pack('<II',0,frames))


def reuse(out, cache, slot):
    old = u32(cache,8+slot*4)
    assert old>=808 and u32(cache,old)==old+64
    event = u32(cache,old+52)
    end = event+4*80
    assert end<=len(cache) and u32(cache,event+3*72+68)+8==end
    out.extend(bytes(-len(out)%16))
    pack_into('<I',out,8+slot*4,len(out))
    offset = len(out)-old
    out.extend(cache[old:end])
    def relocate(k):
        value = u32(cache,k)
        if value:
            assert old<=value<end
            pack_into('<I',out,k+offset,value+offset)
    relocate(old)
    relocate(old+52)
    for i in range(u32(cache,old+4)):
        t = old+64+36*i
        relocate(t+12)
        relocate(t+32)
    for i in range(4): relocate(event+72*i+68)


def convert(skl, mot, normal, cache):
    joints = skeleton(skl)
    bank, base = directory(mot), directory(normal)
    assert cache[:8]==b'LMT\0C\0\xc8\0'
    out = bytearray(cache[:8])+bytearray(800)
    rebuilt = {}
    slots = sorted({x%200 for x in bank})
    for slot in slots:
        src = layers(bank,slot)
        if src == layers(base,slot) and u32(cache,8+4*slot):
            reuse(out,cache,slot)
        else:
            frames,tracks = bake(joints,src)
            write_clip(out,slot,frames,tracks)
            rebuilt[slot] = frames
    out.extend(bytes(-len(out)%16))
    return bytes(out),dict(source_slots=len(bank),clips=len(slots),rebuilt=rebuilt)
