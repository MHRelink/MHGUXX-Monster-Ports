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
def textures(assets,stock):
 import texwrite
 result={}
 for n,k,v in assets:
  if v[:3]!=b'TEX' or not n.startswith('enemy'):continue
  im=decode(v)
  key='_NM_MIRROR' if 'NM_' in n else '_blood_BM' if '_02_BM' in n else '_BM'
  orig=next(w for path,_,w in stock if path.startswith('enemy') and path.endswith('em032_00'+key))
  info=texwrite.parse_tex(orig)
  if key=='_blood_BM':
   mask=im.getchannel('R')
   im=Image.merge('RGBA',(mask,mask.point(lambda i:i*0.25),mask.point(lambda i:i*0.07),mask))
   im.putalpha(mask)
  result[key]=texwrite.encode_like(orig,im.resize((info.width,info.height),Image.Resampling.BILINEAR))
 return result
