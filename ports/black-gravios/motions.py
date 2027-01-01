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

# Based on the team's Pink Rathian v0.4 repacker (Akumi-xu).
# Keep GU event semantics on the longer 0/103. Keep GU loop policy on 3/26.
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
        timeline=list(events(gu,q))
        if p and (bank,i)==(0,103):
            # Action 1/19 polls for a cycle boundary after its wait timer.
            # Use the complete return-to-neutral cycle, including the recovery.
            if (struct.unpack_from('<II',src,p+8)!=(433,0xffffffff)
                or struct.unpack_from('<II',gu,q+8)!=(261,70)
                or any(keys!=struct.pack('<II',0,261) for _,keys in timeline)):
                raise ValueError("Unexpected 0/103 timing")
            tracks=list(curves(src,p))
            keyed={r[0][1:8]:r for r in tracks}
            if len(tracks)!=len(keyed) or len(tracks)!=len(chosen):
                raise ValueError("Unexpected 0/103 tracks")
            chosen=[keyed[r[0][1:8]] for r in chosen]
            # GU repeats this action. The CTR cycle travels ~228 units;
            # zero world displacement including GU's one-time approach.
            h,r,k,t=next(curves(gu,q))
            if h[:4]!=bytes((4,4,0,255)) or len(k)!=32 or struct.unpack_from('<H',k,22)[0]!=226:
                raise ValueError('Unexpected GU idle displacement')
            still=b''.join(k[:6]+struct.pack('<H',dt) for dt in (4,30,398,0))
            chosen[0]=(h,bytes(16),still,t)
            put(out,dst+8,433)
            put(out,dst+12,0)
            timeline=[(flags,struct.pack('<II',0,433)) for flags,_ in timeline]
            converted+=1
        elif p and (bank,i)==(3,24):
            # Same timeline, different pose. Import complete local tracks
            # (including their own references), retaining GU-only bones.
            tracks=list(curves(src,p))
            keyed={r[0][1:8]:r for r in tracks}
            target={r[0][1:8] for r in chosen}
            if (len(keyed)!=len(tracks) or len(target)!=len(chosen)
                or (len(keyed),len(target),len(keyed.keys() & target))!=(39,42,37)
                or src[p+8:p+16]!=gu[q+8:q+16] or word(src,p+8)!=125
                or src[p+32:p+52]!=gu[q+32:q+52]):
                raise ValueError("Unexpected 3/24 rig or timeline")
            extra=[r for r in tracks if r[0][1:8] not in target]
            # The same GU skeleton animates 130 and 131 in 0/103.
            if [r[0][3] for r in extra]!=[130,131]:
                raise ValueError('Unexpected source-only joints')
            chosen=[keyed.get(r[0][1:8],r) for r in chosen]+extra
            put(out,dst+4,len(chosen))
            converted+=1
        elif p:
            tracks=list(curves(src,p))
            keyed={r[0][1:8]:r for r in tracks}
            header=bytearray(src[p+8:p+52])
            if (bank,i)==(3,26):
                if struct.unpack_from('<II',header)!=(601,0) or word(gu,q+12)!=0xffffffff:
                    raise ValueError("Unexpected loop policy")
                header[4:8]=gu[q+12:q+16]
            if (len(keyed)!=len(tracks) or len(tracks)!=len(chosen) or
                    header!=gu[q+8:q+52]):
                raise ValueError(('Clip header',bank,i))
            selected=[keyed[r[0][1:8]] for r in chosen]
            for a,b in zip(selected,chosen):
                if a[1]==b[1]:continue
                raise ValueError(('rest pose mismatch',bank,i))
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
        for j,(flags,keys) in enumerate(timeline):
            at=event+j*72
            out[at:at+68]=flags
            put(out,at+68,blob(keys,4))
        if list(curves(out,dst))!=chosen or list(events(out,dst))!=timeline:
            raise ValueError(('Relocation',bank,i))
    if converted!={0:24,1:5,2:29,3:39,4:7}[bank]:raise ValueError(('Clips',bank,converted))
    print('4G curves',bank,converted,'GU events retained')
    return bytes(out)
