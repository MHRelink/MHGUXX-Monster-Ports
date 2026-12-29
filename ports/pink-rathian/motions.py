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
            # Identical initial pose, logical joint IDs, root displacement and loop.
            def signature(rows):return [(a[1:8],b) for a,b,_,_ in rows]
            if src[p+4:p+52]==gu[q+4:q+52] and signature(chosen)==signature(tracks):
                chosen=tracks
                converted+=1
            elif (bank,i)!=(2,13):
                raise ValueError(('Unmatched rig',bank,i))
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
    if converted!={2:17,4:34}[bank]:raise ValueError(('Clips',bank,converted))
    print('4G curves',bank,converted,'GU events retained')
    return bytes(out)
