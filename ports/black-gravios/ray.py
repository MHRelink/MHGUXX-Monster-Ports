"""Black Gravios private 4G emitters. EFL relocation and atlas decoding
adapted from this repository's molten-tigrex/blast.py and skin.py."""
import struct
import texwrite
EFL, EAN, TEX = 0x6D5AE854, 0x4E397417, 0x241F5DEB
PATH = r'effect\em\em005\em005_01_802'
ATLAS = {
    'cm000': ('core_common', r'effect\base\em005_01_800', '_GSM_HQ_NOMIP'),
    'qe001': ('core_quest', r'effect\base\em005_01_801', '_BM_NOMIP'),
}
import numpy as np
from PIL import Image

def decode(tex):
 import texture2ddecoder as td
 val=int.from_bytes(tex[8:12],'little')
 w,h=(val>>6)&8191,val>>19
 stride={12:16,11:8}[tex[13]]
 blocks=np.frombuffer(tex,dtype=np.uint8,offset=16+4*(val&63),count=w*h//16*stride).reshape(h//8,w//8,2,2,stride).transpose(0,2,1,3,4).reshape(-1,stride)
 raw=td.decode_etc1(blocks[:,-8:][:,::-1].tobytes(),w,h)
 img=Image.frombytes('RGBA',(w,h),raw,'raw','BGRA')
 if stride==16:
  a=blocks[:,:8]
  alpha=np.stack((a&15,a>>4),axis=2).reshape(h//4,w//4,4,4).transpose(0,3,1,2).reshape(h,w)*17
  img.putalpha(Image.fromarray(alpha))
 return img

def u(data, offset):
    return struct.unpack_from('<I', data, offset)[0]


def la8(tex):
    import numpy as np
    from PIL import Image
    # CTR LA8, Morton order inside 8x8 tiles. The byte order is alpha/luma.
    w, h = (u(tex, 8) >> 6) & 8191, u(tex, 8) >> 19
    assert (w, h, tex[13], u(tex, 8) & 63) == (512, 256, 7, 1)
    pixels = np.frombuffer(tex, dtype=np.uint8, offset=20)
    tiles = pixels.reshape(h//8, w//8, 2, 2, 2, 2, 2, 2, 2)
    a, l = tiles.transpose(0, 2, 4, 6, 1, 3, 5, 7, 8).reshape(h, w, 2).transpose(2, 0, 1)
    return Image.fromarray(np.stack((l, l, l, a), axis=2))


def convert(src, mask, template):
    assert src[:8] == b'EFL\0\x04\x11\x11\x30' and len(src) == 48+u(src, 8)
    assert template[:8] == b'EFL\0\x06\x03\x12\x20'

    end = u(src, 44)
    assert not end and len(src)==10640
    count, joints = struct.unpack_from('<HH', src, 16)
    joint_at = [48+u(src, 48+16*count+4*i) for i in range(joints)]
    refs = []
    addresses = set(joint_at+[48+end if end else len(src)])
    for index in range(count):
        words = struct.unpack_from('<4I', src, 48+16*index)
        tags = tuple(x & 255 for x in words)
        offsets = tuple(48+(x >> 8) for x in words)
        addresses.update(offsets)
        assert tags[1] in (0,1)
        if u(src,offsets[0]) & mask:
            refs.append((tags,offsets))
    addresses = sorted(addresses)

    def record(start, sizes):
        end = addresses[addresses.index(start)+1]
        assert end-start in sizes
        return bytearray(src[start:end])

    used = list(range(joints))
    out = bytearray(src[:48])
    out[:8] = template[:8]
    struct.pack_into('<HH', out, 16, len(refs), len(used))
    out += bytes(16*len(refs)+4*len(used))
    out += bytes(-len(out) % 16)
    moved = {}
    for col, sizes in enumerate(((192,), (320, 352, 384, 416, 448, 544, 576), (16,), (16, 80))):
        for i, (tags, offsets) in enumerate(refs):
            old = offsets[col]
            if old not in moved:
                block = record(old, sizes)
                if col == 0:
                    assert u(block, 4) in (0x22, 0xffffffff)
                    struct.pack_into('<I', block, 0, u(block, 0) & mask)
                    struct.pack_into('<I', block, 4, 0xffffffff)
                if col == 1:
                    assert (tags[1], len(block)) in ((0, 416), (0, 448), (1, 544), (1, 576))
                    assert all(x == 0 or x in (416, 512) and x+32 <= len(block)
                               for x in struct.unpack_from('<3H', block, 66))
                    key = block[304:368].rstrip(b'\0').decode().split('\\')[-1]
                    _, atlas_name, suffix = ATLAS[key]
                    assert block[112:176].rstrip(b'\0').endswith((key+suffix).encode())
                    assert not any(block[176:304])
                    block[112:176] = (atlas_name+suffix).encode().ljust(64, b'\0')
                    block[304:368] = atlas_name.encode().ljust(64, b'\0')
                moved[old] = len(out)-48
                out.extend(block)
            tag = tags[col] if col else used.index(tags[0])
            struct.pack_into('<I', out, 48+16*i+4*col, (moved[old] << 8) | tag)
    for i, joint in enumerate(used):
        block = record(joint_at[joint], (112,))
        assert block[0] == joint and u(block,44)==(4 if joint==0 else 0xffffffff) and all(u(block,o)==0xffffffff for o in (76,96))
        block[0] = i
        struct.pack_into('<I', out, 48+16*len(refs)+4*i, len(out)-48)
        out.extend(block)
    struct.pack_into('<I', out, 8, len(out)-48)
    return bytes(out)



def assets(source, ctr, stock):
    if not __debug__:
        raise ValueError("Build requires source layout checks")
    header = next(v for n,k,v in stock if k==EAN and n.endswith('cm090_010'))
    template = next(v for n,k,v in stock if k==EFL)
    src, = (v for n,v in ctr if n.endswith('em040_002') and v[:3]==b'EFL')
    effect=convert(src,0x5e,template)
    yield PATH,EFL,effect
    for key,(arc,name,suffix) in ATLAS.items():
        values={n.split('\\')[-1]:v for n,v in source(arc) if n.endswith((key,key+suffix)) and v[:3] in (b'EAN',b'TEX')}
        data=bytearray(values[key])
        tex=values[key+suffix]
        assert data[:8]==bytes.fromhex('45414e0024091020') and u(data,8)+16==len(data)
        data[:8]=header[:8]
        data[15]=header[15]
        for offset in range(16,16+data[12]*32,32):
            pos,count=struct.unpack_from('<IH',data,offset)
            assert pos>=data[12]*32 and pos+count*24<=u(data,8)
        yield name,EAN,bytes(data)
        image=la8(tex) if key=='cm000' else decode(tex)
        yield name+suffix,TEX,texwrite.encode_tex(image,fmt=7,mip_count=1)


def bind(pel,ctr,beam_path,alternate_path):
    if pel[:8]!=b'PEL\0\x0f\0\0\0':
        raise ValueError('Unexpected Gravios PEL header')
    mef,=(v for n,v in ctr if v[:3]==b'MEF' and n.endswith('041_1'))
    records={u(mef,i+4)&65535:mef[i:i+72] for i in range(12,len(mef),72)}
    p=8
    groups=[]
    for group in range(3):
        rows=[]
        if p+4>len(pel):
            raise ValueError('Missing Gravios PEL group')
        count=u(pel,p)
        p+=4
        for _ in range(count):
            start=p
            for _field in range(2):
                if p>=len(pel):
                    raise ValueError('Truncated Gravios PEL name')
                p+=1+pel[p]
            if p+160>len(pel):
                raise ValueError('Truncated Gravios PEL record')
            rows.append(pel[start:p+160])
            p+=160
        groups.append(rows)
    if p!=len(pel):
        raise ValueError('Unexpected Gravios PEL trailing data')
    # Clone just the private projectile row. Preserve the GU gates and every
    # attachment/transform field on both variants, including the -1 joint.
    projectile_ids=[struct.unpack_from('<H',row,-112)[0] for row in groups[2]]
    if projectile_ids.count(150)!=1 or 151 in projectile_ids:
        raise ValueError('Expected one projectile PEL 150 and a free 151')
    index=projectile_ids.index(150)
    row=groups[2][index]
    if (row[1:1+row[0]]!=br'effect\em\em005\em005_00_000' or
            struct.unpack_from('<h',row,-110)[0]!=-1 or u(row,-88)!=0xffffffff or
            beam_path==alternate_path or not row[0]==len(beam_path.encode())==len(alternate_path.encode())):
        raise ValueError('Unknown GU beam path')
    groups[2][index]=row[:1]+beam_path.encode()+row[1+row[0]:]
    alternate=bytearray(row)
    alternate[1:1+row[0]]=alternate_path.encode()
    struct.pack_into('<H',alternate,len(row)-112,151)
    groups[2].insert(index+1,bytes(alternate))
    ids={struct.unpack_from('<H',row,len(row)-112)[0]:row for row in groups[1]}
    for uid,selector in ((2030,2),(2032,4),(2033,8),(2041,16),(2043,64)):
        src=records[uid]
        assert uid not in ids and struct.unpack_from('<HH',src,6)==(40,2) and 1<<u(src,16)==selector
        joint=struct.unpack_from('<h',src,10)[0]
        template=ids[230 if joint==4 else 251]
        path=PATH.encode()
        b=bytearray(bytes([len(path)])+path+template[1+template[0]:])
        b[-160:-112]=src[24:72]
        struct.pack_into('<Hh',b,len(b)-112,uid,joint)
        struct.pack_into('<I',b,len(b)-88,selector)
        groups[1].append(b)
    return pel[:8]+b''.join(struct.pack('<I',len(g))+b''.join(g) for g in groups)
