"""Transfer MH4G em004 geometry to the species-local GU MOD 212 containers."""
from collections import Counter,defaultdict
import struct
import numpy as np
from source import u

# Destination batch -> source draws. The two 4G wing palettes are in
# reverse material order. 4 and 20 split one GU draw across CTR palettes.
BODY={1:(23,),3:(5,),12:(7,),13:(6,),14:(21,),15:(17,),16:(25,),
      17:(16,),18:(2,),19:(8,),21:(22,),22:(10,),23:(3,),24:(15,),
      25:(9,),28:(27,),29:(4,20),30:(18,),31:(13,)}
TAIL={0:(0,),1:(1,)}

def batch(mod,i):
    ctr=mod[4]==230
    groups,verts,indices=struct.unpack_from('<III',mod,52 if ctr else 48)
    assert i<mod[8]
    p=groups+48*i
    n=struct.unpack_from('<H',mod,p+2)[0]
    stride=mod[p+10]
    first,base=struct.unpack_from('<II',mod,p+12)
    start=verts+base+first*stride
    data=mod[start:start+stride*n]
    at,length=struct.unpack_from('<II',mod,p+24)
    idx=np.frombuffer(mod,'<u2',length,indices+at*2).astype(np.int32)
    idx[idx==65535]=-1
    idx[idx>=0]-=first
    assert len(data)==stride*n and idx.min()>=-1 and idx.max()<n
    return p,stride,data,idx

def points(raw,w,ctr,tail):
    # Round the multiplication as f32 before truncating to signed normalized.
    dtype='<f4' if ctr or tail else '<i2'
    vertex=np.ndarray((len(raw)//w,3),dtype,raw,0,(w,np.dtype(dtype).itemsize))
    if ctr and not tail:vertex=(vertex*np.float32(32767.)).astype('<i2')
    return [xyz.tobytes() for xyz in vertex]

def triangles(xyz,idx):
    # Canonical rotation preserves winding. Validate split indices and every
    # non-degenerate triangle, including strip restart and break-state draws.
    result=Counter()
    flip=False
    for a,b,c in zip(idx,idx[1:],idx[2:]):
        if min(a,b,c)<0:
            flip=False
            continue
        if flip:a,b=b,a
        flip=not flip
        if a==b or b==c or c==a:continue
        t=(xyz[a],xyz[b],xyz[c])
        result[min(t,t[1:]+t[:1],t[2:]+t[:2])]+=1
    return result

def skeleton(src,gu):
    assert src[6]==gu[6]==40 and u(src,44)==6604 and u(src,36)==5
    ids=src[128:1088:24]
    ordinals=gu[132:1092:24]
    assert set(ids)==set(ordinals) and len(set(ids))==40
    target=[ordinals.index(k) for k in ids]
    for i,j in enumerate(target):
        parent=src[129+i*24]
        assert gu[133+j*24]==(target[parent] if parent<40 else parent)
    return target

def bind(row,vertex,table,palette,w,cap,used):
    # CTR packs two index/weight pairs on each side of the tangent.
    local=row[24:26]+row[32:34]
    values=row[26:28]+row[34:36]
    assert max(local)<24 and sum(values)==255 and not any(values[cap:])
    ids=bytes(table[palette[k]] for k in local)
    used.update(k for k,a in zip(ids,values) if a)
    if w in (20,32):
        assert cap==1
        struct.pack_into('<H',vertex,6,ids[0])
    else:
        struct.pack_into('<H',vertex,6,values[0]*32767//255)
        if w==36:
            assert cap==2
            struct.pack_into('<2e',vertex,16,*ids[:2])
        else:
            assert w==40 and cap in (3,4)
            vertex[16:20]=ids
            struct.pack_into('<2e',vertex,24,values[1]/255,values[2]/255)

def transfer(src,gu,tail,j,draws,table):
    q,w,native,old=batch(gu,j)
    targets=points(native,w,False,tail)
    dest=defaultdict(list)
    uv_at=16 if w in (20,32) else 20
    for k,tag in enumerate(targets):
        point=native[k*w:k*w+w]
        uv=struct.unpack_from('<2e',point,uv_at)
        dest[tag].append((uv,point))
    vertices=bytearray()
    strips=[]
    used=set()
    for i in draws:
        p,s,raw,strip=batch(src,i)
        assert s==(32 if tail else 36) and src[p+4]==gu[q+4]
        xyz=points(raw,s,True,tail)
        order=np.unique(strip[strip>=0])
        remap=np.full(len(xyz)+1,-1,dtype=np.int32)
        if not tail:
            palette_at=6464+28*src[p+37]
            assert palette_at<6604
            palette=src[palette_at+4:palette_at+28]
            narrow=(src[p+5]>>4) in (0,1,2)
        for k in order:
            row=raw[k*s:k*s+s]
            a,b=struct.unpack_from('<2f',row,16)
            uv=((a/3 if not tail and narrow else (1+a*2)/3),1-b)
            if tail and not i:uv=(1/3,1)
            options=dest[xyz[k]]
            assert options,(j,i,k,'bind vertex')
            # Duplicated positions can belong to different sides of a UV seam.
            # Preserve native atlas insets and material metadata at that seam.
            match,template=min(options,key=lambda pair:abs(pair[0][0]-uv[0])+abs(pair[0][1]-uv[1]))
            delta=max(abs(match[axis]-uv[axis]) for axis in (0,1))
            assert delta<.006 or (j==19 and k in (85,86) and delta<.018)
            vertex=bytearray(template)
            vertex[:len(xyz[k])]=xyz[k]
            if not tail:
                bind(row,vertex,table,palette,w,gu[q+8]>>3,used)
            # GU unskinned normal.w is a material marker (FF), while the
            # skinned format and CTR normals use signed positive one (7F).
            normal=12 if tail else 8
            vertex[normal:normal+3]=row[12:15]
            vertex[normal+4:normal+8]=row[28:32]
            assert len(vertex)==w and (tail or vertex[normal+3]==row[15])
            remap[k]=len(vertices)//w
            vertices+=vertex
        if strips:strips.append(np.array([-1]))
        strips.append(remap[strip])
    if not tail:assert len(used)==gu[q+37],(j,used,gu[q+37])
    idx=np.concatenate(strips)
    expected=triangles(targets,old)
    assert triangles(points(vertices,w,False,tail),idx)==expected,(j,'triangles')
    return vertices,idx,sum(expected.values())

def convert(src,gu,tail):
    assert src[:6]==b'MOD\x00\xe6\x00' and gu[:6]==b'MOD\x00\xd4\x00'
    assert src[68:112]==gu[68:112] and u(gu,60)==len(gu)-4 and not u(gu,len(gu)-4)
    assert (src[8],gu[8])==((2,2) if tail else (28,32))
    mapping=TAIL if tail else BODY
    table=None if tail else skeleton(src,gu)
    header=bytearray(gu[:u(gu,52)])
    vertices=bytearray()
    indices=bytearray()
    prev=None
    count=imported=0
    for j in range(gu[8]):
        q,w,buf,ix=batch(gu,j)
        if j in mapping:
            buf,ix,num=transfer(src,gu,tail,j,mapping[j],table)
            imported+=num
        group=(w,u(gu,q+16))
        if group!=prev:
            base=len(vertices)
            prev=group
        first=(len(vertices)-base)//w
        n=len(buf)//w
        assert first+n<65535 and n*w==len(buf) and len(vertices)==base+first*w
        struct.pack_into('<H',header,q+2,n)
        struct.pack_into('<II',header,q+12,first,base)
        struct.pack_into('<II',header,q+24,len(indices)//2,len(ix))
        struct.pack_into('<HH',header,q+40,first,first+n-1)
        count+=n
        vertices+=buf
        indices+=np.where(ix<0,65535,ix+first).astype('<u2').tobytes()+b'\xff\xff'
    indices+=bytes(-len(indices)%4)
    struct.pack_into('<II',header,12,count,len(indices)//2)
    struct.pack_into('<I',header,24,len(vertices))
    pos=len(header)+len(vertices)
    struct.pack_into('<II',header,56,pos,pos+len(indices))
    result=bytes(header+vertices+indices+bytes(4))
    assert imported==(412 if tail else 4928)
    for j in range(gu[8]):
        _,w,buf,ix=batch(result,j)
        _,oldw,oldbuf,oldix=batch(gu,j)
        if j not in mapping:assert buf==oldbuf and np.array_equal(ix,oldix)
        else:assert triangles(points(buf,w,False,tail),ix)==triangles(points(oldbuf,oldw,False,tail),oldix)
    print('MH4G mesh','tail' if tail else 'body',len(mapping),'draws',imported,'faces',count,'vertices total')
    return result
