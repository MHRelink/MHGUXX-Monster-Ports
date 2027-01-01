"""Private MOD230 draw streams, with GU MOD212 material, skeleton and culling metadata."""
import struct
import numpy as np

# Draw order differs. Keep GU-only break/culling groups; CTR group 50 is hidden.
DRAWS={3:None,4:21,5:2,6:19,7:22,8:7,9:20,10:0,11:1,12:15,13:14,
       14:None,15:23,16:25,17:17,18:5,19:18,20:24,21:6,22:4,23:8,26:12,
       27:26,28:10,29:11,30:28,31:27,32:29,35:31,36:30}


def batch(data, i):
    mesh, vb, ib = struct.unpack_from('<3I',data,52 if data[4]==230 else 48)
    at=mesh+48*i
    n=struct.unpack_from('<H',data,at+2)[0]
    stride=data[at+10]
    first,base,_,start,count=struct.unpack_from('<5I',data,at+12)
    pos=vb+base+first*stride
    ix=np.frombuffer(data,'<u2',count,ib+2*start).astype(np.int32)
    ix[ix==65535]=-1
    ix[ix>=0]-=first
    if ix.min() < -1 or ix.max() >= n:
        raise ValueError('draw index out of bounds')
    return at,stride,data[pos:pos+stride*n],ix


def faces(ix):
    a,b,c=ix[:-2],ix[1:-1],ix[2:]
    return int(np.sum((a>=0)&(b>=0)&(c>=0)&(a!=b)&(b!=c)&(a!=c)))


def convert(src,gu,tail):
    if src[4]!=230 or gu[4]!=212 or src[68:112]!=gu[68:112]:
        raise ValueError('unexpected Gravios geometry')
    if not tail:
        if (src[6],gu[6],src[8],gu[8])!=(37,37,32,37):
            raise ValueError('unexpected Gravios rig')
        for i in range(37):
            if src[128+i*24:130+i*24]!=gu[132+i*24:134+i*24]:
                raise ValueError('joint or parent mismatch')
    base=struct.unpack_from('<I',gu,52)[0]
    out=bytearray(gu[:base])
    vertices,indices=bytearray(),bytearray()
    delta=total=transferred=0
    mapping={0:0,1:1} if tail else DRAWS
    for j in range(gu[8]):
        q,w,data,ix=batch(gu,j)
        prev=faces(ix)
        i=mapping.get(j)
        if i is not None:
            p,s,raw,ix=batch(src,i)
            if (src[p+4:p+6]!=gu[q+4:q+6] and j!=23) or s!=(32 if tail else 36):
                raise ValueError(('unmatched group',j))
            data=bytearray()
            if not tail:
                off=6012+src[p+37]*28
                palette=src[off:off+24]
                w=40
                out[q+8:q+12]=bytes((25,0,40,68))
                struct.pack_into('<I',out,q+20,0x64593025)
                if j==23:
                    out[q+4]=0
            for k in range(0,len(raw),s):
                row=raw[k:k+s]
                u,v=struct.unpack_from('<2f',row,16)
                uv=struct.pack('<2e',u,1-v)
                if tail:
                    data.extend(row[:15]+b'\xff'+row[28:32]+uv)
                    continue
                ids=row[24:26]+row[32:34]
                weights=row[26:28]+row[34:36]
                if max(ids)>=24 or sum(weights)!=255:
                    raise ValueError(('skin weights',i,k,ids.hex(),weights.hex(),sum(weights)))
                joints=bytes(palette[n] for n in ids)
                if max(joints)>=37:
                    raise ValueError('skin joint')
                xyz=(np.frombuffer(row,'<f4',3)*np.float32(32767.)).astype('<i2').tobytes()
                data.extend(xyz+struct.pack('<H',weights[0]*32767//255)+row[12:16]+row[28:32]+
                            joints+uv+struct.pack('<2e',weights[1]/255,weights[2]/255)+bytes(8)+uv)
            transferred+=faces(ix)
        delta+=faces(ix)-prev
        count=len(data)//w
        struct.pack_into('<H',out,q+2,count)
        struct.pack_into('<II',out,q+12,0,len(vertices))
        struct.pack_into('<II',out,q+24,len(indices)//2,len(ix))
        struct.pack_into('<HH',out,q+40,0,count-1)
        vertices.extend(data)
        indices.extend(ix.astype('<u2').tobytes()+b'\xff\xff')
        total+=count
    indices.extend(bytes(-len(indices)%4))
    struct.pack_into('<II',out,12,total,len(indices)//2)
    struct.pack_into('<II',out,20,struct.unpack_from('<I',gu,20)[0]+delta,len(vertices))
    struct.pack_into('<II',out,56,base+len(vertices),base+len(vertices)+len(indices))
    out+=vertices+indices+bytes(4)
    for j,i in mapping.items():
        if i is not None and not np.array_equal(batch(out,j)[3],batch(src,i)[3]):
            raise ValueError('triangle strip relocation')
    print('Black Gravios transferred',transferred,'faces', 'tail' if tail else 'body')
    return bytes(out)
