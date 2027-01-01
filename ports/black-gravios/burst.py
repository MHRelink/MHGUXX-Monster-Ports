"""Add a body heat cue to the GU beam without creating another projectile."""
import struct
from motions import word


def heat_cue(data, source):
    from motions import entries,events
    flags,keys=list(events(source,entries(source)[46]))[2]
    if (struct.unpack_from('<6H',flags)!=(2030,2033,2043,2044,2032,2035) or
            list(struct.iter_unpack('<II',keys))!=[(0,29),(12,1),(0,70),(3,14),(0,5),(48,1),(0,37)]):
        raise ValueError('Unexpected MH4G beam markers')
    # d2e4c4/d2e4dc/d2e4fc all play 558, bank 2 index 46.
    # Reuse Gravios' body vent emitter (PEL u 260 on joint 2).
    out = bytearray(data)
    record = word(data, 8 + 4*46)
    channel = word(data, record+8)
    if data[:4] != b'PSL\0' or not channel or word(data, record)!=157:
        raise ValueError('Unexpected GU beam effect timeline')
    n, addr = struct.unpack_from('<II', data, channel+324)
    if not 0 < n <= 156 or addr+n*8>len(data):
        raise ValueError('Invalid PSL spans')
    masks = []
    for mask, frames in struct.iter_unpack('<II', data[addr:addr+n*8]):
        if not 0 < frames <= 156-len(masks) or mask & (28|0xc520):
            raise ValueError('Invalid beam effect mask')
        masks.extend([mask]*frames)
    if len(masks)!=156 or word(data,channel)!=0xc3:
        raise ValueError('Beam schedule changed')
    # Keep the original 156 samples. Pair GU vent buildup and release, then emit the impact at the hit.
    if struct.unpack_from('<H',data,channel+4+2*13)[0]!=251:
        raise ValueError('GU beam channel moved')
    spans=[]
    for frame, mask in enumerate(masks):
        # Carry the CTR muzzle envelope, while keeping GU projectile commands.
        # Private em040_002 layers follow the 4G beam marker windows.
        if frame==29:
            mask |= 1<<5
        if 100<=frame<114:
            mask |= (1<<8) | (1<<14)
        if frame==119:
            mask |= 1<<10
        if frame<29:
            mask &= ~0x1240
        if 100<=frame<119:
            mask |= 1<<15
        if 120<=frame<140:
            mask |= 1<<2
        elif frame>=140:
            mask |= 1<<4
            if frame==140:
                mask |= 1<<3
        if not spans or spans[-1][0]!=mask:
            spans.append([mask,0])
        spans[-1][1]+=1
    # Charge is a held cue. Vent release and impact are rising edges.
    new = bytearray(data[channel:channel+332])
    struct.pack_into('<I',new,0,word(new,0)|4|0xc520)
    for bit, cue in zip((4,2,3,5,8,10,14,15),(260,261,380,2043,2033,2032,2030,2041)):
        if word(new,68+4*bit) or word(new,196+4*bit):
            raise ValueError("Occupied vent channel")
        struct.pack_into('<H',new,4+2*bit,cue)
        struct.pack_into('<I',new,68+4*bit,4)
    struct.pack_into('<II',new,324,len(spans),len(out)+332)
    struct.pack_into('<I',out,record+8,len(out))
    return bytes(out+new)+b''.join(struct.pack('<II',*span) for span in spans)


def idle_cue(data):
    """Retain the original first eight idle spans. Silent recovery to frame 432."""
    out=bytearray(data)
    record=word(data,8+4*103)
    channel=word(data,record+8)
    count,addr=struct.unpack_from('<II',data,channel+324)
    if (data[:4]!=b'PSL\0' or word(data,record)!=261 or count!=8 or
            sum(n for _,n in struct.iter_unpack('<II',data[addr:addr+count*8]))!=260):
        raise ValueError('Unexpected idle PSL')
    struct.pack_into('<I',out,record,433)
    struct.pack_into('<II',out,channel+324,9,len(out))
    return bytes(out)+data[addr:addr+64]+struct.pack('<II',0,172)
