"""MH4G em040_202 body in the GU shell 13 renderer.

The shell still owns position, lifetime, contact effects and collision.
The private shell root uses a private PEL and one private effect parameter.
Keep the original shell root, parameters, PEL and EFL for template consumers.
Do not install any files into em005_00.arc.
"""
import struct
import ray,texwrite
from model import batch,faces
FX=r'effect\em\em005\em005_01_803'
FX_ALT=r'effect\em\em005\em005_01_806'
MESH=r'effect\base\em005_01_804'
BM=r'effect\base\em005_01_805_NOMIP'


def mesh(src,gu):
    """Use group 6 as the sole draw in a compatible GU effect material."""

    p,s,raw,ix=batch(src,4)
    assert src[p+4]==6 and len(raw)==84*28 and s==28 and len(ix)==153
    q,w,_,_=batch(gu,0)
    assert q==292 and w==24 and ray.u(gu,52)==484
    out=bytearray(gu[:484])
    for i in range(0,len(raw),28):
        # The 620-unit CTR +Z axis maps to a GU +Y draw of about 80 units.
        x,y,z=struct.unpack_from('<3f',raw,i)
        uv=struct.pack('<2e',*struct.unpack_from('<2f',raw,i+16))
        out+=struct.pack('<3f',x/8,z/8,-y/8)+raw[i+12:i+16]+uv+raw[i+24:i+28]
    idx=ix.astype('<u2').tobytes()+b'\xff\xff'
    struct.pack_into('<4I',out,12,84,154,faces(ix),84*24)
    struct.pack_into('<2I',out,56,len(out),len(out)+len(idx))
    struct.pack_into('<H',out,q+2,84)
    struct.pack_into('<I',out,q+28,153)
    struct.pack_into('<H',out,q+42,83)
    result=bytes(out)+idx+bytes(4)
    if not (batch(result,0)[3]==ix).all():
        raise ValueError('Beam strip changed')
    return result


# Shell 13 references the template PEL by name, independently of actor slot 17.
# The two actors may share cached resources. Only retarget a separate XFS.
SHELL=r'shell\em\em005_00_shell13\em005_00_13'
PRIVATE_SHELL=r'shell\em\em005_01_shell13\em005_01_13'
SHELL_KIND=0x4aa69872
PARAM_KIND=0x1eb12c38
ALT_PARAM=PRIVATE_SHELL+'_ef002'
PUBLIC=br'effect\pel\em\em005_00u'
PRIVATE=br'effect\pel\em\em005_01u'

def redirect(xfs):
    if (xfs[:8]!=b'XFS\0\x10\0\x01\0' or xfs.count(PUBLIC+b'\0')!=1 or
            PRIVATE in xfs or ALT_PARAM.encode() in xfs):
        raise ValueError('Expected one shell 13 effect list')
    refs=[(SHELL+f'_ef{i:03}').encode()+b'\0' for i in range(3)]
    if (any(xfs.count(ref)!=1 for ref in refs) or
            not xfs.index(refs[0])<xfs.index(refs[1])<xfs.index(refs[2])):
        raise ValueError('Unexpected shell 13 effect parameter order')
    return xfs.replace(PUBLIC+b'\0',PRIVATE+b'\0').replace(refs[2],ALT_PARAM.encode()+b'\0')


def private_shell(stock):
    roots=[v for n,k,v in stock if n==SHELL and k==SHELL_KIND]
    if len(roots)!=1:
        raise ValueError('Missing or duplicated shell 13')
    # Keep the final same-name FUP reference on the template path.
    return PRIVATE_SHELL,SHELL_KIND,redirect(roots[0])


def alternate_parameter(stock):
    # Parameter 0 owns the shared sound. Only the second body needs a new ID.
    for i,expected in enumerate(((999,1,0xffffffff),(0,1,150),(0,1,150))):
        params=[v for n,k,v in stock if n==SHELL+f'_ef{i:03}' and k==PARAM_KIND]
        if (len(params)!=1 or len(params[0])!=417 or params[0][:8]!=b'XFS\0\x10\0\x01\0' or
                struct.unpack_from('<3I',params[0],-12)!=expected):
            raise ValueError(f'Unexpected shell 13 ef{i:03}')
    return params[0][:-4]+struct.pack('<I',151)


def effect(src,gu,mask):
    if (len(src)!=5888 or src[:8]!=b'EFL\0\x04\x11\x11\x30' or ray.u(src,8)!=len(src)-48 or
            struct.unpack_from('<H',src,16)[0]!=9 or len(gu)!=8272 or
            gu[:8]!=b'EFL\0\x06\x03\x12\x20' or ray.u(gu,8)!=len(gu)-48 or
            struct.unpack_from('<H',gu,16)[0]!=12):
        raise ValueError('Unexpected Gravios beam EFL')
    # GU selects parameter 1 or 2 after the initial sound. The corresponding
    # 4G layers are 46 (mask 2) and 47 (mask 4). Keep the GU emitter gates.
    first={2:3,4:7}[mask]
    v=bytearray(gu)
    for i,j,size in ((4,first,480),(9,first+1,384)):
        a,b=struct.unpack_from('<II',src,48+j*16)
        q=48+(b>>8)
        dest=ray.u(v,52+i*16)
        off=48+(dest>>8)
        if (b&255!=5 or dest&255!=5 or 48+(a>>8)+4>len(src) or
            q+448>len(src) or off+size>len(gu) or ray.u(src,48+(a>>8))!=mask or
            ray.u(src,q+256)!=0x6064 or
            src[q+80:q+144].rstrip(b'\0')!=br'effect\base\em\em040\ef_em040' or
            v[off+80:off+144].rstrip(b'\0')!=br'effect\base\em024_00_001' or
            ray.u(v,off+256)!=(0x5063 if i==4 else 0x4063)):
            raise ValueError('Beam material or draw group changed')
        v[off+80:off+144]=MESH.encode().ljust(64,b'\0')
        v[off+257]=0
        v[off+72:off+80]=src[q+72:q+80]
        v[off+size-64:off+size]=src[q+384:q+448]
    return bytes(v)

def assets(ctr,stock):
    def get(end,tag):
        v,=(v for n,v in ctr if n.endswith(end) and v[:3]==tag)
        return v
    def donor(end,tag):
        row,=((k,v) for n,k,v in stock if n.endswith(end) and v[:3]==tag)
        return row
    if any(n.casefold() in (PRIVATE_SHELL,ALT_PARAM,FX,FX_ALT,PRIVATE.decode()) for n,k,v in stock):
        raise ValueError('Private Gravios beam path already in use')
    yield ALT_PARAM,PARAM_KIND,alternate_parameter(stock)
    tex=get('em040_000_BM_NOMIP',b'TEX')
    yield BM,ray.TEX,texwrite.encode_tex(ray.decode(tex),fmt=7,mip_count=1)
    k,mrl=donor('cm120_008',b'MRL')
    old=br'effect\base\cm120_006_HQ_NOMIP'
    if mrl.count(old)!=1 or len(old)!=len(BM):
        raise ValueError('Beam material texture changed')
    yield MESH,k,mrl.replace(old,BM.encode())
    k,gu=donor('cm120_008',b'MOD')
    yield MESH,k,mesh(get('ef_em040',b'MOD'),gu)
    k,gu=donor('em005_00_000',b'EFL')
    src=get('em040_202',b'EFL')
    yield FX,k,effect(src,gu,2)
    yield FX_ALT,k,effect(src,gu,4)
