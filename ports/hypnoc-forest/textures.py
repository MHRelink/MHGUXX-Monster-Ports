"""The indexed PNGs used by the FZ bird family and GU RGBA8 block-linear textures."""
from struct import pack, unpack_from
from zlib import crc32, decompress


def png(data):
    assert data[:8] == b'\x89PNG\r\n\x1a\n'
    pos = 8
    colors = mask = b''
    payload = bytearray()
    while pos < len(data):
        size, name = unpack_from('>I4s', data, pos)
        part = data[pos+8:pos+8+size]
        assert crc32(name + part) == unpack_from('>I', data, pos+size+8)[0]
        pos += 12+size
        if name == b'IHDR':
            w,h,depth,kind,comp,filtering,interlace = unpack_from('>2I5B', part)
            assert (depth,kind,comp,filtering,interlace)==(8,3,0,0,0)
            assert w == h and w in (128,256)
        elif name == b'PLTE': colors = part
        elif name == b'tRNS': mask = part
        elif name == b'IDAT': payload.extend(part)
        elif name == b'IEND': break
    palette = [colors[j:j+3]+(mask[j//3:j//3+1] or b'\xff') for j in range(0,len(colors),3)]
    raw = decompress(payload)
    assert len(raw)==(w+1)*h
    pixels = bytearray()
    above = bytearray(w)
    for offset in range(0,len(raw),w+1):
        predictor = raw[offset]
        row = bytearray(raw[offset+1:offset+1+w])
        if predictor == 0: pass
        elif predictor == 2: row = bytearray((x+y)&255 for x,y in zip(row,above))
        else:
            assert predictor in (1,3,4)
            left = diagonal = 0
            for i,up in enumerate(above):
                if predictor == 1: delta = left
                elif predictor == 3: delta = (left+up)//2
                else:
                    a,b,c = abs(up-diagonal),abs(left-diagonal),abs(left+up-2*diagonal)
                    delta = left if a<=b and a<=c else up if b<=c else diagonal
                diagonal = up
                left = row[i] = (row[i]+delta)&255
        pixels.extend(b''.join(palette[k] for k in row))
        above = row
    return w,h,bytes(pixels)


def mip(rgba, width):
    """2x2 filter, weighted by opacity at the feather edges."""
    assert len(rgba) == width**2*4
    reduced = bytearray()
    for start in range(0,len(rgba),width*8):
        for i in range(start,start+width*4,8):
            j = i+width*4
            a,b,c,d = rgba[i+3],rgba[i+7],rgba[j+3],rgba[j+7]
            weight = a+b+c+d
            for k in range(3):
                v = a*rgba[i+k]+b*rgba[i+4+k]+c*rgba[j+k]+d*rgba[j+4+k]
                reduced.append((v+weight//2)//max(weight,1))
            reduced.append((weight+2)//4)
    return reduced


def tex(data, *, sprite=False):
    width,height,rgba = png(data)
    side = 128 if sprite else 256
    assert width==height==side
    offsets, surface = [], bytearray()
    while True:
        cols = (side+15)//16
        rows = min(16,(side+7)//8)
        base = len(surface)
        offsets.append(base)
        surface.extend(bytes(cols*rows*((side+127)//128)*512))
        for y in range(side):
            line = base+512*((y//(rows*8))*cols*rows+(y//8)%rows)+y%8//2*64+y%2*16
            run = min(side*4,16)
            for x in range(0,side*4,16):
                a = line+512*rows*(x//64)+256*(x%64//32)+32*(x%32//16)
                k = y*side*4+x
                surface[a:a+run] = rgba[k:k+run]
        if sprite or side==1: break
        rgba = mip(rgba,side)
        side //= 2
    dims = height<<19 | width<<6 | len(offsets)
    return pack(f'<4s4I{len(offsets)}I',b'TEX\0',0x200080a0,dims,0x00010701,len(surface),*offsets)+surface
