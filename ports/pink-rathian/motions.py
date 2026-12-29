"""Repack matched 4G LMT v67 curves with the event channels used by GU."""
import struct

def word(data,offset):
    return struct.unpack_from('<I',data,offset)[0]

def put(data,offset,value):
    struct.pack_into('<I',data,offset,value)

def entries(data):
    if data[:6]!=b'LMT\0C\0':raise ValueError('Expected LMT 67')
    return struct.unpack_from('<%dI'%struct.unpack_from('<H',data,6)[0],data,8)

def curves(data,base):
    t=word(data,base)
    for i in range(word(data,base+4)):
        at=t+36*i
        length=word(data,at+8)
        buf=word(data,at+12)
        lim=word(data,at+32)
        if (not buf)!= (not length) or buf+length>len(data) or lim+32>len(data):
            raise ValueError('Bad track references')
        yield data[at:at+12],data[at+16:at+32],data[buf:buf+length],data[lim:lim+32] if lim else b''

def events(data,base):
    start=word(data,base+52)
    if not start or any(data[base+56:base+60]):raise ValueError('Unknown clip extension')
    for at in range(start,start+288,72):
        n=word(data,at+64)
        ptr=word(data,at+68)
        if not n or ptr+8*n>len(data):raise ValueError('Bad event references')
        yield data[at:at+68],data[ptr:ptr+n*8]

def rebase_525(tracks):
    """Move MH4G's virtual rotation 14 to the root of the GU rig."""
    import numpy as np

    def unit(q):
        return q/np.linalg.norm(q,axis=-1,keepdims=True)

    def relative(a,b):
        # local = inverse(parent) * global, quaternion order xyzw.
        v,w=-a[:,:3],a[:,3:]
        t,s=b[:,:3],b[:,3:]
        return unit(np.column_stack((w*t+s*v+np.cross(v,t),w*s-(v*t).sum(axis=1,keepdims=True))))

    def sample(track):
        h,rest,buf,limits=track
        if h[0]!=6 or limits or len(buf)!=296:raise ValueError('525 rotation format')
        ticks=[]; keys=[]; frame=0
        for (packed,) in struct.iter_unpack('<Q',buf):
            ticks.append(frame)
            q=[((packed>>shift&0x3fff)^0x2000)-0x2000 for shift in (42,28,14,0)]
            if keys and np.dot(keys[-1],q)<0:q=[-v for v in q]
            keys.append(q)
            frame+=packed>>56
        if ticks[-1]!=frame or frame!=146 or min(np.diff(ticks))<=0:
            raise ValueError('525 rotation timing')
        values=np.column_stack([np.interp(np.arange(147),ticks,v) for v in zip(*keys)])
        return unit(np.vstack((struct.unpack('<4f',rest),values)))

    rotations={r[0][3]:r for r in tracks if not r[0][1]}
    root,child,pivot=(rotations[i] for i in (0,1,14))
    if (root[0][0]!=2 or root[1]!=struct.pack('<4f',0,0,0,1) or root[2] or
            child[0][:3]!=pivot[0][:3] or child[0][4:]!=pivot[0][4:]):
        raise ValueError('525 virtual joint')
    local=relative(sample(pivot),sample(child))
    packed=bytearray()
    for t,q in enumerate(local[1:]):
        bits=sum((round(4096*x)&0x3fff)<<shift for x,shift in zip(q,(42,28,14,0)))
        packed+=struct.pack('<Q',bits|((t<146)<<56))
    h,ref,buf,limits=pivot
    rotations[0]=(h[:3]+bytes(1)+h[4:],ref,buf,limits)
    rotations[1]=(child[0][:8]+struct.pack('<I',len(packed)),struct.pack('<4f',*local[0]),bytes(packed),b'')
    return [rotations[r[0][3]] if not r[0][1] else r for r in tracks if r[0][3]!=14]

def rebuild(src,gu,bank):
    src_index,gu_index=entries(src),entries(gu)
    converted=0
    out=bytearray(gu[:min(p for p in gu_index if p)])
    def reserve(size,align=4):
        out.extend(bytes(-len(out)%align))
        pos=len(out)
        out.extend(bytes(size))
        return pos
    def blob(item,align):
        if not item:return 0
        at=reserve(len(item),align)
        out[at:at+len(item)]=item
        return at
    heads=[reserve(64,16) if p else 0 for p in gu_index]
    for i,q in enumerate(gu_index):
        if not q:continue
        p=src_index[i] if i<len(src_index) else 0
        dst=heads[i]
        put(out,8+i*4,dst)
        out[dst:dst+60]=gu[q:q+60]
        chosen=list(curves(gu,q))
        if p:
            tracks=list(curves(src,p))
            # Use logical IDs. In 525, virtual rotation 14 is the root
            # rotation and joint 1 stores its absolute orientation.
            if (bank,i)==(2,13):
                if word(src,p+4)!=43 or word(src,p+8)!=147:raise ValueError('525 header')
                tracks=rebase_525(tracks)
            keyed={r[0][1:8]:r for r in tracks}
            if (len(keyed)!=len(tracks) or len(tracks)!=len(chosen) or
                    src[p+8:p+52]!=gu[q+8:q+52]):
                raise ValueError(('Clip header',bank,i))
            selected=[keyed[r[0][1:8]] for r in chosen]
            for a,b in zip(selected,chosen):
                if a[1]==b[1]:continue
                if (bank,i) not in ((0,16),(2,13),(3,21),(3,26)):
                    raise ValueError(('Reference pose',bank,i))
                x,y=(struct.unpack('<4f',r[1]) for r in (a,b))
                tol=1e-10 if (bank,i)==(2,13) else .0001
                if min(sum((j-sign*k)**2 for j,k in zip(x,y)) for sign in (-1,1))>tol:
                    raise ValueError(('Reference difference',bank,i))
            chosen=selected
            converted+=1
        table=reserve(36*len(chosen),16)
        put(out,dst,table)
        for j,(head,ref,keys,limits) in enumerate(chosen):
            at=table+36*j
            out[at:at+12]=head
            out[at+16:at+32]=ref
            put(out,at+32,blob(limits,16))
        for j,(_,_,keys,_) in enumerate(chosen):
            put(out,table+36*j+12,blob(keys,8))
        event=reserve(288)
        put(out,dst+52,event)
        for j,(flags,keys) in enumerate(events(gu,q)):
            at=event+j*72
            out[at:at+68]=flags
            put(out,at+68,blob(keys,4))
        if list(curves(out,dst))!=chosen or list(events(out,dst))!=list(events(gu,q)):
            raise ValueError(('Relocation',bank,i))
    if converted!={0:30,1:45,2:18,3:28,4:34}[bank]:raise ValueError(('Clips',bank,converted))
    print('4G curves',bank,converted,'GU events retained')
    return bytes(out)
