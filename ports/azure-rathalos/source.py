import struct,zlib
from quest import ROOT
base=ROOT/'04_assets/MH4G romfs/000400000011D700/data'
def ctr(p,match=lambda n:True):
 with (base/p).open('rb') as f:
  magic,ver,count,_=struct.unpack('<4sHHI',f.read(12))
  assert magic==b'ARC\0'
  table=f.read(count*80)
  for raw,k,l,size,o in struct.iter_unpack('<64s4I',table):
   n=raw.split(b'\0')[0].decode('ascii','replace')
   if match(n):
    f.seek(o);v=f.read(l)
    yield n,zlib.decompress(v) if v[:1]==b'x' else v
def bm(v):
 import numpy as np,texture2ddecoder as td
 from PIL import Image
 wh=u(v,8);m=wh&63;w=wh>>6&8191;h=wh>>19
 assert v[13]==12
 blocks=np.frombuffer(v,np.uint8,w*h,16+4*m).reshape(h//8,w//8,2,2,16).transpose(0,2,1,3,4)[...,15:7:-1].tobytes()
 return Image.frombytes('RGBA',(w,h),td.decode_etc1(blocks,w,h),'raw','BGRA')
def u(v,i):return struct.unpack_from('<I',v,i)[0]
def scripts(v,g):
 n,o=struct.unpack_from('<II',v,16+16*g)
 for i in range(n):
  l,s=struct.unpack_from('<II',v,o+i*16);yield v[s:s+l]
