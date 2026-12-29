"""Private 4G curves with GU track order, timing and event channels (LMT 67)."""
import struct
from source import u

def table(data):
    assert data[:6]==b'LMT\0C\0'
    return struct.unpack_from('<%dI'%struct.unpack_from('<H',data,6)[0],data,8)

def tracks(v,h):
    lo=u(v,h)
    for p in range(lo,lo+36*u(v,h+4),36):
        yield p

def key(v,p):
    return (v[p+1],v[p+3])

def source_rows(src,h,gu,k,clip):
    """Index by transform type AND bone. Bone 0 has distinct rotation and translation."""
    by_key={key(src,p):p for p in tracks(src,h)}
    assert len(by_key)==u(src,h+4)
    if clip==525:
        # 4G has an unused static identity on 0 and a moving rotation on 14.
        # The latter is GU's root rotation. Neither body has bone 14.
        null=by_key[0,0]
        rot=by_key.pop((0,14))
        root,=[p for p in tracks(gu,k) if key(gu,p)==(0,0)]
        assert (u(src,h+4),u(gu,k+4))==(43,42)
        assert not u(src,null+8) and struct.unpack_from('<4f',src,null+16)==(0,0,0,1)
        assert u(src,rot+8)==296 and src[rot+16:rot+32]==gu[root+16:root+32]
        by_key[0,0]=rot
    rows=[]
    for p in tracks(gu,k):
        q=by_key.pop(key(gu,p))
        row=bytearray(src[q:q+36])
        row[3]=gu[p+3]
        rows.append(bytes(row))
    assert not by_key
    return rows

def graft(original,stock,bank):
    # The 4G curve and range payloads retain their own native offsets.
    # Even where the header array ends immediately before the first track,
    # no fixed header length is assumed. All pointers are read from the file.
    src,dst=table(original),table(stock)
    assert bank in range(4) and len(src)==len(dst) and list(map(bool,src))==list(map(bool,dst))
    data=bytearray(original)
    count=0
    for i,(h,k) in enumerate(zip(src,dst)):
        if not h:continue
        clip=bank*256+i
        assert original[h+8:h+52]==stock[k+8:k+52] and not u(original,h+56) and not u(stock,k+56)
        rows=source_rows(original,h,stock,k,clip)
        begin,end=u(original,h),u(original,h+52)
        payload=begin+36*u(original,h+4)
        assert begin<payload<=end<=len(original)-288
        struct.pack_into('<I',data,h+4,len(rows))
        data[begin:payload]=b''.join(rows).ljust(payload-begin,b'\0')
        assert [key(data,p) for p in tracks(data,h)]==[key(stock,p) for p in tracks(stock,k)]
        for p in tracks(data,h):
            for at,size in ((u(data,p+12),u(data,p+8)),(u(data,p+32),32)):
                if at:
                    assert payload<=at and at+size<=end
                    assert data[at:at+size]==original[at:at+size]
        # Preserve GU event meanings. MH4G's third channel refers to MEF,
        # while GU uses the separate PSL. All GU lists fit the original spans.
        for ch in range(4):
            a=end+72*ch
            b=u(stock,k+52)+72*ch
            cap,off=struct.unpack_from('<II',original,a+64)
            n,ptr=struct.unpack_from('<II',stock,b+64)
            assert 0<n<=cap and end+288<=off<=len(data)-8*cap
            assert 0<ptr<=len(stock)-8*n
            data[a:a+68]=stock[b:b+68]
            data[off:off+cap*8]=stock[ptr:ptr+n*8].ljust(cap*8,b'\0')
            assert sum(u(data,off+8*j+4) for j in range(n))==u(stock,k+8)
        count+=1
    assert len(data)==len(original)
    print('private curves',bank,count)
    return bytes(data)
