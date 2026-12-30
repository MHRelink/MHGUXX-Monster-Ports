"""em003 MOD230 strips to em001_01 MOD212, retaining GU rig and break groups."""
import struct
import numpy as np

# GU draw -> 4G draw. Only transfer draws with a verified bind-space match.
BODY = {2:11,3:12,4:13,6:14,14:23,15:22,16:24,17:4,18:7,19:19,
        20:8,21:25,22:9,26:10,28:15,35:28,36:5,37:0,38:16,39:1,40:6,41:17}
TAIL = {0:0,1:1}

def require(ok,what):
    if not ok:
        raise ValueError(what)

def uint(data,at):
    return struct.unpack_from('<I',data,at)[0]

def draw(data,i):
    ctr=data[4]==230
    table,verts,indices=struct.unpack_from('<3I',data,52 if ctr else 48)
    require(i<data[8],'draw number')
    p=table+48*i
    n=struct.unpack_from('<H',data,p+2)[0]
    stride=data[p+10]
    first,base=struct.unpack_from('<II',data,p+12)
    start=verts+base+first*stride
    points=data[start:start+n*stride]
    ix=np.frombuffer(data,'<u2',uint(data,p+28),indices+2*uint(data,p+24)).astype(np.int32)
    ix[ix==65535]=-1
    ix[ix>=0]-=first
    require(ix.min()>=-1 and ix.max()==n-1,'index range')
    return p,n,stride,points,ix

def faces(ix):
    a,b,c=ix[:-2],ix[1:-1],ix[2:]
    return int(np.sum((a>=0)&(b>=0)&(c>=0)&(a!=b)&(b!=c)&(a!=c)))

def joint_map(src,gu):
    # The CTR draw indexes a local 24-bone palette. Resolve its physical
    # ordinal via the logical joint ID before writing GU global ordinals.
    require(src[6]==gu[6]==43 and uint(src,44)==7004,'palettes')
    logical=src[128:128+24*43:24]
    target=gu[132:132+24*43:24]
    require(set(logical)==set(target) and len(set(target))==43,'bone IDs')
    mapping=[target.index(k) for k in logical]
    for a,b in enumerate(mapping):
        parent=src[129+24*a]
        require(gu[133+24*b]==(mapping[parent] if parent<43 else parent),'bone parent')
    return mapping

def skin(row,palette,mapping,width,capacity,used):
    ids=row[24:26]+row[32:34]
    weights=row[26:28]+row[34:36]
    require(max(ids)<24 and sum(weights)==255 and not any(weights[capacity:]),'joint palette')
    joints=bytes(mapping[palette[x]] for x in ids)
    used.update(j for j,w in zip(joints,weights) if w)
    # GU's signed-normalized position and first weight use truncation.
    # Other influences use half precision, the last weight is implicit.
    pos=struct.unpack_from('<3f',row)
    point=struct.pack('<3h',*(int(x*32767) for x in pos))
    if width in (20,32):
        require(capacity==1,'rigid format')
        return point+struct.pack('<H',joints[0]),b'',b''
    w0=struct.pack('<H',weights[0]*32767//255)
    if width==36:
        require(capacity==2,'pair format')
        return point+w0,struct.pack('<2e',*joints[:2]),b''
    require(width in (28,40) and capacity in (3,4),'blend format')
    return point+w0,joints,struct.pack('<2e',weights[1]/255,weights[2]/255)

def transfer(src,gu,i,j,tail,mapping):
    p,n,s,raw,ix=draw(src,i)
    q,m,w,native,old=draw(gu,j)
    require(src[p+4]==gu[q+4] and faces(ix)==faces(old),(i,j,'break group or topology'))
    require(s==(32 if tail else 36) and w in (20,28,32,36,40),'vertex layout')
    pos=np.ndarray((n,3),'<f',raw,0,(s,4))
    dst=np.ndarray((m,3),'<f' if tail else '<h',native,0,(w,4 if tail else 2))
    uv=np.ndarray((n,2),'<f',raw,16,(s,4)).copy()
    target=np.ndarray((m,2),'<e',native,16 if w in (20,32) else 20,(w,2)).astype(float)
    if (tail and not i) or (not tail and w==28):
        require(np.all(target==target[0]),'constant atlas coordinate')
        uv[:]=target[0]
    else:
        narrow=not tail and i in (11,12,13,14,22,23,24,25,28)
        uv[:,0]=uv[:,0]/3 if narrow else (1+uv[:,0]*2)/3
        uv[:,1]=1-uv[:,1]
    if not tail:
        table=6920+src[p+37]*28
        palette=src[table+4:table+28]
    out=bytearray()
    used=set()
    for k,xyz in enumerate(pos if tail else pos*32767):
        d=np.linalg.norm(xyz-dst,axis=1)
        delta=np.linalg.norm(uv[k]-target,axis=1)
        match=int(np.argmin(d+30*delta))
        require(d[match]<(0.001 if tail else 1.75) and delta[match]<.006,(i,k,'seam'))
        # Keep the exact GU atlas inset and material-specific extension.
        # The position, skin, splits and shading basis come from the CTR.
        v=bytearray(native[match*w:(match+1)*w])
        row=raw[k*s:k*s+s]
        if tail:
            v[:12]=row[:12]
        else:
            point,joints,weights=skin(row,palette,mapping,w,gu[q+8]>>3,used)
            v[:8]=point
            if joints:v[16:20]=joints
            if weights:v[24:28]=weights
        normal=12 if tail else 8
        v[normal:normal+4]=row[12:16]
        v[normal+4:normal+8]=row[28:32]
        out+=v
    if not tail:require(len(used)==gu[q+37],('cull bones',j,used,gu[q+37]))
    return out,ix

def skinned(src,gu,j,draws,mapping):
    q,_,_,_,_=draw(gu,j)
    points=bytearray()
    strips=[]
    used=set()
    for i in draws:
        p,n,stride,raw,ix=draw(src,i)
        require(stride==36 and src[p+4]==gu[q+4],'4G draw')
        table=6920+src[p+37]*28
        palette=src[table+4:table+28]
        if strips:strips.append(np.array([-1]))
        strips.append(ix+len(points)//40)
        for k in range(n):
            row=raw[36*k:36*k+36]
            point,joints,weights=skin(row,palette,mapping,40,3,used)
            u,v=struct.unpack_from('<2f',row,16)
            # The wing and head material occupies the narrow tile. Keep
            # a two-pixel inset to match GU's atlas near its shared border.
            u=(.003+u*.328) if i==21 else (.332+u*(2/3))
            uv=struct.pack('<2e',u,1-v)
            points+=point+row[12:16]+row[28:32]+joints+uv+weights+bytes(8)+uv
    require(len(used)==gu[q+37],('cull bones',j,used,gu[q+37]))
    return points,np.concatenate(strips)

SKIN={23:(2,),24:(3,21),25:(20,),27:(18,)}

def convert(src,gu,tail):
    require(src[:6]==b'MOD\0\xe6\0' and gu[:6]==b'MOD\0\xd4\0','MOD version')
    require(src[6]==gu[6]==(0 if tail else 43) and src[68:112]==gu[68:112],'rig bounds')
    require(uint(gu,60)==len(gu)-4 and not uint(gu,len(gu)-4),'MOD extension')
    mapping=TAIL if tail else BODY
    bones=None if tail else joint_map(src,gu)
    out=bytearray(gu[:uint(gu,52)])
    verts,indices=bytearray(),bytearray()
    prev=None
    count=tris=converted=0
    for j in range(gu[8]):
        q,n,w,points,ix=draw(gu,j)
        if not tail and j in SKIN:
            points,ix=skinned(src,gu,j,SKIN[j],bones)
            w=40
            n=len(points)//w
            out[q+8:q+12]=bytes((25,0,40,68))
            struct.pack_into('<I',out,q+20,0x64593025)
            converted+=faces(ix)
        elif j in mapping:
            points,ix=transfer(src,gu,mapping[j],j,tail,bones)
            n=len(points)//w
            converted+=faces(ix)
        key=uint(gu,q+16),w
        if key!=prev:
            base=len(verts)
            prev=key
        first=(len(verts)-base)//w
        require(first+n<65535 and len(points)==w*n,'batch size')
        struct.pack_into('<H',out,q+2,n)
        struct.pack_into('<II',out,q+12,first,base)
        struct.pack_into('<II',out,q+24,len(indices)//2,len(ix))
        struct.pack_into('<HH',out,q+40,first,first+n-1)
        verts+=points
        indices+=np.where(ix<0,65535,ix+first).astype('<u2').tobytes()+b'\xff\xff'
        count+=n
        tris+=faces(ix)
    original=sum(faces(draw(gu,j)[-1]) for j in range(gu[8]))
    require(original-tris==(0 if tail else 162),('face count',original,tris))
    struct.pack_into('<I',out,20,uint(gu,20)+tris-original)
    indices+=bytes(-len(indices)%4)
    struct.pack_into('<II',out,12,count,len(indices)//2)
    struct.pack_into('<I',out,24,len(verts))
    struct.pack_into('<II',out,56,len(out)+len(verts),len(out)+len(verts)+len(indices))
    out+=verts+indices+bytes(4)
    for j,i in mapping.items():
        require(np.array_equal(draw(src,i)[-1],draw(out,j)[-1]),'strip relocation')
    print('4G mesh','tail' if tail else 'body',len(mapping)+(0 if tail else len(SKIN)),'draws',converted,'of',tris,'triangles')
    return bytes(out)
