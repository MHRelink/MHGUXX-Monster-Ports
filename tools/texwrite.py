"""GU 2D monster TEX. Block codecs come from Pillow, GPU layout is handled here."""
from dataclasses import dataclass
from io import BytesIO
from struct import pack, unpack_from

import numpy as np
from PIL import Image

# kind -> DDS encoder, bytes per 4x4 block, input mode
FORMATS = {0x13: ('DXT1',8,'RGB'), 0x17: ('DXT5',16,'RGBA'), 0x1f: ('BC5',16,'RGB')}


@dataclass(frozen=True)
class Surface:
    raw: bytes
    width: int
    height: int
    kind: int
    starts: tuple


def parse_tex(raw):
    if len(raw)<24 or raw[:4]!=b'TEX\0' or raw[13] not in FORMATS:
        raise ValueError('Expected a GU BC1, BC3 or BC5 monster texture')
    dimensions = unpack_from('<I',raw,8)[0]
    levels, w, h = dimensions & 63, (dimensions>>6)&8191, dimensions>>19
    data = 20 + 4*levels
    if not (w and h and w==h and not w & (w-1) and levels==w.bit_length()
            and raw[12]==1 and len(raw)==data+unpack_from('<I',raw,16)[0]):
        raise ValueError('Expected a square, single-layer surface with a full mip chain')
    starts=tuple(data+n for n in unpack_from(f'<{levels}I',raw,20))+(len(raw),)
    stride=FORMATS[raw[13]][1]
    for i, (start,end) in enumerate(zip(starts,starts[1:])):
        blocks=max(1,w>>(2+i))
        if starts[0]!=data or end-start!=max(64,blocks*stride)*max(8,blocks):
            raise ValueError(f'Incorrect mip bounds at {i}')
    return Surface(raw,w,h,raw[13],starts)


def block_order(columns, rows, stride):
    # NVIDIA block-linear layout. 64 bytes per GOB row, 8 rows per GOB.
    gx=max(1,columns*stride//64)
    stack=min(16,max(1,rows//8))
    y,x=np.indices((rows,columns),dtype=np.int32)
    b=x*stride
    g=(y//(8*stack)*gx+b//64)*stack + (y//8)%stack
    sub=(b&32)*8+(y&6)*32+(b&16)*2+(y&1)*16+(b&15)
    return ((g*512+sub)//stride).ravel()


def indices(size, stride):
    blocks=max(size//4,1)
    return block_order(blocks,blocks,stride)


def encode_tex(image, *, fmt, mip_count):
    """Single-level GU BGRA8 effect atlas. No padding or implicit resampling."""
    w,h=image.size
    if (fmt!=7 or mip_count!=1 or not 16<=w<8192 or w%16
            or not 8<=h<8192 or h&(h-1)):
        raise ValueError('Expected a single aligned BGRA8 effect atlas')
    pixels=np.frombuffer(image.convert('RGBA').tobytes('raw','BGRA'),dtype='V4')
    dest=np.empty_like(pixels)
    dest[block_order(w,h,4)]=pixels
    dims=(h<<19)|(w<<6)|1
    return pack('<4s5I',b'TEX\0',0x200080a0,dims,0x10701,dest.nbytes,0)+dest.tobytes()


def decode_tex(tex):
    if tex.kind!=0x17:
        raise ValueError('Only BC3 diffuse input is decoded')
    blocks=np.frombuffer(tex.raw,dtype='V16',offset=tex.starts[0])
    stream=blocks[indices(tex.width,16)].tobytes()
    return Image.frombytes('RGBA',(tex.width,tex.height),stream,'bcn',(3,'DXT5'))


def encode_like(raw, image):
    tex=parse_tex(raw)
    if image.size!=(tex.width,tex.height):
        raise ValueError('Unexpected atlas size')
    fmt,stride,mode=FORMATS[tex.kind]
    result=bytearray(raw)
    layer=image.convert(mode)
    for i,(start,end) in enumerate(zip(tex.starts,tex.starts[1:])):
        size=tex.width>>i
        if i:
            layer=layer.resize((size,size),Image.Resampling.LANCZOS)
        stream=BytesIO()
        block_image=layer if size>=4 else layer.resize((4,4),Image.Resampling.NEAREST)
        block_image.save(stream,'DDS',pixel_format=fmt)
        offset=148 if fmt=='BC5' else 128
        encoded=np.frombuffer(stream.getvalue(),dtype=f'V{stride}',offset=offset)
        dest=np.frombuffer(result,dtype=f'V{stride}',count=(end-start)//stride,offset=start)
        addresses=indices(size,stride)
        if encoded.size!=addresses.size:
            raise ValueError(f'Unexpected DDS size for {size}')
        dest[addresses]=encoded
    return bytes(result)
