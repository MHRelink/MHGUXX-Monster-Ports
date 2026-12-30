"""Generate a private Pink Rathian on GU's species-1 template."""
import re
import struct
import zlib
from quest import GU, ROOT, EXT, member_list, arc, write, emit_quest
from pub_quests import encode, tower_recipe
from fourth_gen import apply as finish_hunt

def rows(p):
 with p.open('rb') as f:
  magic,ver,count,_=struct.unpack('<4sHHI',f.read(12))
  if magic!=b'ARC\0':return
  for i in range(count):
   name,k,l,size,o=struct.unpack('<64s4I',f.read(80))
   yield name.split(b'\0')[0].decode('ascii','replace'),k,l,size&0x1fffffff,o
def read(p,r):
 n,k,l,size,o=r
 with p.open('rb') as f:f.seek(o);v=f.read(l)
 return zlib.decompress(v) if v[:1]==b'x' else v

base=ROOT/'04_assets/MH4G romfs/000400000011D700/data'
def u(v,i):return struct.unpack_from('<I',v,i)[0]
def check(ok,what):
 if not ok:raise ValueError(what)
def scripts(v,g):
 n,o=struct.unpack_from('<II',v,16+16*g)
 for i in range(n):
  l,s=struct.unpack_from('<II',v,o+i*16);yield v[s:s+l]


from motions import rebuild,entries
import traits
from mesh import convert

MOD='pink-rathian'
LIBRARY='pink'
VERSION='0.4.0'
def texture(orig):
 import texture2ddecoder as td, numpy as np
 from PIL import Image

 import texwrite as tx
 def decode(v):
  w=u(v,8)>>6&8191;h=u(v,8)>>19
  raw=v[16+4*(v[8]&63):]
  check(v[13]==12 and len(raw)>=w*h,'CTR ETC1A4')
  rgb=b''.join(raw[j:j+8][::-1] for y in range(h//4) for x in range(w//4) for j in [(y//2*w//8+x//2)*64+(y%2*2+x%2)*16+8])
  return Image.frombytes('RGBA',(w,h),td.decode_etc1(rgb,w,h),'raw','BGRA')
 def atlas(i):
  p=base/f'em{i:03}.arc'
  tiles={r[0][-4]:decode(read(p,r)) for r in rows(p) if r[0].startswith('enemy') and r[0].endswith('_BM')}
  # Independent filtering avoids importing the other material across the UV seam.
  return np.concatenate([np.asarray(tiles[key].resize((width,1024),Image.Resampling.BICUBIC),dtype=np.float32)[:,:,:3]
                          for key,width in [('2',341),('1',683)]],axis=1)
 gu=np.asarray(tx.decode_tex(tx.parse_tex(orig)),dtype=np.float32)
 normal,pink=atlas(1),atlas(3)
 # Match value changes, retaining the native high-resolution relief. Chroma
 # comes from the pink atlas, never the green scales in the native diffuse.
 def luma(rgb):return rgb@np.array([.299,.587,.114],dtype=np.float32)
 def blur(channel):
  from PIL import ImageFilter
  return np.asarray(Image.fromarray(np.clip(channel,0,255).astype('uint8')).filter(ImageFilter.GaussianBlur(3)),dtype=np.float32)
 light=luma(gu[:,:,:3])
 source=luma(pink)
 delta=source-luma(normal)
 light=np.maximum(0,light+np.clip(blur(delta),-32,32))
 # Avoid tint leaking into the dark gaps between UV islands and cut surfaces.
 gain=np.minimum(1.6,(light+12)/(source+12))
 chroma=pink-source[:,:,None]
 gu[:,:,:3]=light[:,:,None]+chroma*gain[:,:,None]
 return tx.encode_like(orig,Image.fromarray(np.clip(gu,0,255).astype('uint8')))

def commands(emc,stock):
 groups=[list(scripts(stock,g)) for g in range(21)]
 src=[list(scripts(emc,g)) for g in range(21)]
 # Keep GU's environment transitions and replace only the selector block.
 gu, ctr = groups[0][0], src[0][0]
 begin=gu.index(bytes((0x91,0)))
 end=gu.index(bytes((0x11,2)),begin)
 check((len(gu),begin,end)==(236,142,209),'GU selector layout')
 pink=ctr.split(bytes((0x46,1,3)),1)[1][:2]
 check(tuple(pink)==(0x20,37) and bytes((0x92,1,1))+pink in gu,'Pink selector')
 groups[0][0]=groups[0][0][:begin]+pink+groups[0][0][end:]
 # Both VMs share these chains. Never route Pink to Gold 0/43 or import
 # the 7/90 and 7/91 sequence from that table to raise flip frequency.
 for i in (125,140,150,156,158,165,166,172,173):
  check(src[1][i]==groups[1][i],('4G chain',i))
 check(src[0][41]==groups[0][41] and bytes.fromhex('149c') in src[0][41],'4G combat')
 # Resolve retail 4G op 46 (combined monster ID) for em003 at build time.
 def select(m):
  cases=m[1].split(b'F\2')
  check(len(cases)==2,'selector')
  for row in cases[0].split(b'F\1')[1:]:
   if row[0]==3:return row[1:]
  return cases[1]
 for g,ids in [(0,[37,41]),(1,[6,9,17,24,30,39,50,62,75,85,86,99,132,141,164]),(5,[0,1]),(6,[0]),(8,[0]),(9,[0])]:
  for i in ids:
   v=re.sub(b'F\0(.*?)F\xff',select,src[g][i],flags=re.S)
   check(v.endswith(b'\xff') and b'F\0' not in v,(g,i))
   groups[g][i]=v
 # Keep GU's patrol/maps, riding, area transitions and invalid action fallback.
 out=bytearray(stock[:16])+bytearray(16*len(groups))
 for g,group in enumerate(groups):
  start=len(out)
  struct.pack_into('<II',out,16+16*g,len(group),start)
  out+=bytes(16*len(group))
  for i,v in enumerate(group):
   struct.pack_into('<II',out,start+i*16,len(v),len(out))
   out+=v+bytes(-len(v)%16)
 return bytes(out)

def build(out, run):
 p=base/'em003.arc'
 models={r[0].endswith('_tail'):read(p,r)for r in rows(p) if r[0].startswith('enemy') and read(p,r)[:3]==b'MOD'}
 emc=next(read(p,r)for r in rows(p) if r[0].endswith('_cmd'))
 p2=base/'em_data.arc'
 etd=next(read(p2,r) for r in rows(p2) if 'em003' in r[0] and read(p2,r)[:3]==b'etd')
 emd=next(read(p2,r) for r in rows(p2) if 'em003' in r[0] and read(p2,r)[:3]==b'emd')
 quests=base/'quest01.arc'
 original=next(read(quests,r) for r in rows(quests)if r[0]==r'quest\m10833')
 code=(ROOT/'04_assets/MH4G exefs/exefs_up/code.bin').read_bytes()
 check(u(code,0x83a280)==0x51eb851f and u(code,0x815520)==0xdaffff82,'MH4G choice VM')
 check((u(etd,12),u(etd,112),u(etd,116))==(54,976,3176),'ETD')
 traits.behavior(code)
 clips={int(r[0][-1]):read(p,r)for r in rows(p)if re.search(r'em001_[0-4]$',r[0]) and read(p,r)[:4]==b'LMT\0'}
 rom=out/'romfs/nativeNX'
 q=emit_quest(rom,257,12000257,'Pink Rathian','樱火龙',arena=True)
 path=rom/'loc/arc/quest/q12000257.arc'
 records=[]
 for n,k,v in member_list(path):
  if k==EXT:
   check(v[18:21]==bytes((3,0,9)),'rank')
   v=traits.encounter(v[:19]+bytes((5,))+v[20:],original,code)
  records.append((n,k,v))
 write(path,arc(records))
 q=tower_recipe(rom,q,MOD)
 resources={}
 data=[]
 def private(n,k,v,slot=None):
  name=n.replace('em001_00','em001_01').replace('em001_02','em001_01')
  if slot!=None:resources[slot]=name
  data.append((name,k,v))
 for n,k,v in member_list(GU/'arc/enemy/em001_00.arc'):
  if n.startswith('enemy\\em001\\') and '\\mod\\' in n:
   if v[:3]==b'MRL':v=v.replace(b'em001_00',b'em001_01')
   if v[:3]==b'MOD':v=convert(models[n.endswith('_tail')],v,n.endswith('_tail'))
   if n.endswith('_BM'):v=texture(v)
   private(n,k,v,1 if n.endswith('_tail') else 3 if v[:3]==b'XFS' else 0 if v[:3]==b'MOD' else None)
  elif v[:3]==b'LMT' and re.search('em001_00_[0-3]$',n):
   bank=int(n[-1])
   private(n,k,rebuild(clips[bank],v,bank),4+bank)
  elif v[:3]==b'HTS' and n.endswith('em001_00_hitsize'):
   # 4G set 6 has shorter paired limb capsules and a forward-offset body.
   h=bytearray(v)
   check(u(v,8)==23 and u(v,64)==4 and u(etd,912)==4652,'HTS layout')
   for i in range(4):
    j=u(v,68)+48*i
    t=u(etd,912)+40*i
    check(v[j:j+16]==etd[t:t+16],'HTS joint pair/radius')
    h[j+16:j+28]=etd[t+16:t+28]
    h[j+32:j+44]=etd[t+28:t+40]
   private(n,k,bytes(h),28)
  elif v[:3]==b'HDE':
   check(u(v,8)==64,'attack rows')
   h=bytearray(v)
   for i in range(54):
    row=bytearray(etd[976+40*i:1008+40*i])
    check(row[18]%4==0 and not row[31],'HDE flags')
    row[31]=row[18]>>2;row[18]=0
    j=16+32*i;row[28]=v[j+28]
    h[j:j+32]=row
   private(n,k,bytes(h),26)
  elif v[:3]==b'DTP' and n.endswith('em001_00_dtbparts'):
   traits.break_groups(v,emd)
   data.append((n,k,v))
  elif v[:3]==b'BDD' and n.endswith('em001_00_bodydata'):
   private(n,k,traits.body(v,emd,etd),30)
  elif v[:3]==b'DTT':
   check(u(v,56)==4500 and v[142:145]==bytes((90,80,70)),'DTT')
   t=bytearray(v)
   t[56:60]=etd[16:20]
   t[60:142]=etd[160:242]
   t[142:222]=etd[244:324]
   t[318:350]=etd[436:468]
   # The second range bank is indirectly addressed in MH4G.
   check(u(etd,48)==508 and u(etd,508)==3684 and
         t[374:390]==etd[3684:3700],'Secondary ranges')
   check(u(etd,56)==528 and etd[528:584]==struct.pack('<hh13f',500,5400,1.2,1.28,1.,1.5,1.25,1.15,1.1,1.,1.5,3.,.5,2.,2.),'Pink anger')
   t[430:486]=etd[528:584]
   # ETD stores five rank pairs. Use the native DTT boundaries, skipping
   # ETD alignment and preserving unrelated GU-only fields and flags.
   for dst,src,previous in [(554,584,'c012'),(980,3988,'380438040807')]:
    before=bytes.fromhex(previous)
    check(t[dst:dst+len(before)]==before,('DTT layout',dst))
    t[dst:dst+len(before)]=etd[src:src+len(before)]
   traits.stamina(t,etd)
   traits.status(t,etd)
   private(n,k,bytes(t),33)
  elif v[:3]==b'EMC':private(n,k,commands(emc,v),37)
  else:data.append((n,k,v))
 # Keep GU-only slot 39 and the native event tracks for effect/sound timing.
 for n,k,v in member_list(GU/'arc/enemy/em001_02.arc'):
  if n.endswith('em001_02_4'):
   if v[:3]==b'LMT':
    private(n,k,rebuild(clips[4],v,4),8)
   elif n.startswith('effect'):private(n,k,v,22)
 check(set(resources)=={0,1,3,4,5,6,7,8,22,26,28,30,33,37},resources)
 write(rom/'arc/enemy/em001_01.arc',arc(data))
 species=dict(id=257,template=1,name='Pink Rathian',names=['リオレイア亜種','Pink Rathian',None,None,None,None,None,'櫻火龍','樱火龙'],resources=[dict(slot=k,path=v) for k,v in resources.items()])
 write(out/'content.json',encode(finish_hunt(rom,species,q)))
