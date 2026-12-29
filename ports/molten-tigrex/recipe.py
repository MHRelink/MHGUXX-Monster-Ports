"""Generate a private Molten Tigrex on GU's species-32 template."""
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


MOD='molten-tigrex'
LIBRARY='molten'
VERSION='0.2.0'
def ai(v,emc):
 groups=[list(scripts(v,i)) for i in range(21)]
 for i in (4,5,*range(7,12),*range(13,21),*range(23,50)):
  assert groups[0][i]==list(scripts(emc,0))[i]
  groups[0][i]=list(scripts(emc,0))[i]
 for i in (17,19,20):
  groups[1][i]=list(scripts(emc,1))[i]
 res=bytearray(v[:352])
 for j,group in enumerate(groups):
  start=len(res)
  struct.pack_into('<II',res,16+j*16,len(group),start)
  res+=bytes(len(group)*16)
  for i,s in enumerate(group):
   struct.pack_into('<II',res,start+i*16,len(s),len(res))
   res+=s+bytes(-len(s)%16)
 return bytes(res)
def combat(k,v,etd,emc):
 if k==0x3aabba02:return ai(v,emc)
 if k==0x70bb64ba:
  b=bytearray(v)
  for i in range(67):
   off=1016+40*i
   r=bytearray(etd[off:off+32])
   assert not r[31]
   r[31]=r[18]>>2
   r[18] &= 3
   r[28]=v[44+i*32]
   b[16+i*32:48+i*32]=r
  print('HDE changed bytes',sum(x!=y for x,y in zip(v,b)))
  return bytes(b)
 if k==0x5653c1b0 and len(v)==4432:
  b=bytearray(v)
  for i in range(29):
   ct,dst=struct.unpack_from('<II',v,16+i*8)
   start=u(etd,900+4*i)
   assert etd[start+40*ct:][:2]==b'\xff\xff'
   for j in range(ct):
    s=start+40*j;t=dst+48*j
    b[t:t+28]=etd[s:s+28]
    b[t+32:t+44]=etd[s+28:s+40]
  print('HTS changed bytes',sum(x!=y for x,y in zip(v,b)))
  return bytes(b)
 return v
def build(out, run):
 rom = out / 'romfs/nativeNX'
 # The two native hit windows identify the supported retail action table.
 with (ROOT/'04_assets/MH4G exefs/exefs_up/code.bin').open('rb') as fp:
  fp.seek(0x5fde70)
  check(struct.unpack('<ff',fp.read(8)) == (236.,282.), 'MH4G 1.2 hit windows')
 src=base/'em080.arc'
 data=base/'em_data.arc'
 assets=[(r[0],r[1],read(src,r)) for r in rows(src)]
 emd,etd=sorted(read(data,r) for r in rows(data) if 'em080' in r[0])
 assert u(etd,112)==1016 and u(etd,116)==3736
 emc=next(v for n,k,v in assets if n.endswith('em080_cmd'))
 stock=list(member_list(GU/'arc/enemy/em032_00.arc'))
 from skin import textures
 from model import mesh
 from cues import pcm,pel,psl,schedule,powder,FX
 cues,bindings=schedule(assets,stock,run)
 write(out/'dust.pcm',pcm(assets))
 skins=textures(assets,stock)
 q=emit_quest(rom,544,12000544,'Molten Tigrex','大轰龙',arena=True)
 f=rom/'loc/arc/quest/q12000544.arc'
 write(f,arc([(n,k,v[:19]+b'\x05'+v[20:] if k==EXT else v)for n,k,v in member_list(f)]))
 q=tower_recipe(rom,q,MOD)
 entries=[];res=[]
 paths=['mod/em032_02','mod/em032_02_tail',None,'mod/em032_02',*['mot/em032_02_'+i for i in '0123'],None,None,None,'mot/em032_02_cam']
 def slot(i,n):res.append(dict(slot=i,path=n.replace("/",chr(92))))
 for i,path in enumerate(paths):
  if path:slot(i,'enemy\\em032\\em032_02\\'+path)
 for n,k,v in stock:
  n=n.replace('em032_00','em032_02')
  if n.startswith('enemy') and v[:3]==b'TEX':
   for key,tex in skins.items():
    if n.endswith('em032_02'+key):v=tex
  if n.startswith('enemy') and v[:3]==b'MOD':
   v=mesh(next(w for path,_,w in assets if path.startswith('enemy') and w[:3]==b'MOD' and path.endswith('tail')==n.endswith('tail')),v)
  if v[:3]==b'DTT':
   assert v[60:62]==bytes((220,0)) and v[142]==65
   v=v[:60]+etd[160:242]+etd[244:314]+v[212:222]+etd[324:394]+v[292:]
  if v[:3]==b'DTB':
   assert abs(struct.unpack_from('<f',v,21)[0]-.9)<1e-6
   v=v[:21]+emd[12:16]+v[25:]
  if v[:3]==b'PEL' and n.endswith('02c'):v=pel(v,bindings)
  if v[:3]==b'PSL' and 'em032_02' in n:v=psl(v,cues.get(int(n[-1]),{}))
  v=combat(k,v,etd,emc).replace(b'em032_00',b'em032_02')
  if n.startswith('enemy') and not n.startswith('enemy\\em032'):
   for i,s in enumerate(['attackdata',None,'hitsize',None,'_bodydata','_cambodydata','_dtbase','_dttune','_dtbparts','_actiontune',None,'_cmdtbl','_doumouka','_doumouka_G']):
    if s and n.endswith(s):slot(26+i,n)
   for i,s in enumerate(('area_link','area_eat','map_info','area_select','area_patrol')):
    if s in n:slot(40+i,n)
   if 'hagi_s' in n:slot(46+int(n.split('hagi_s')[1][0]),n)
  if n.startswith('effect\\psl\\enemy\\em032'):slot(18+int(n[-1]),n)
  if n.startswith('effect\\pel\\em\\em032'):slot(16+int(n.endswith('u')),n)
  if n.startswith('sound\\pts\\em\\em032'):slot(14+int(n.endswith('u')),n)
  if n.endswith('snd_em032_02') and not any(r['slot']==13 for r in res):slot(13,n)
  if n.endswith('cm202_002') and v[:3]==b'EFL':entries.append((FX,k,powder(v)))
  entries.append((n,k,v))
 monster=dict(id=544,template=32,name='Molten Tigrex',names=['ティガレックス希少種','Molten Tigrex',None,None,None,None,None,'大轟龍','大轰龙'],resources=res)
 print(sorted(t['slot'] for t in res))
 write(out/'content.json',encode(finish_hunt(rom,monster,q)))
 write(rom/'arc/enemy/em032_02.arc',arc(entries))
