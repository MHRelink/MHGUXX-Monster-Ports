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
VERSION='0.4.0'
def ai(v,emc):
 groups=[list(scripts(v,i)) for i in range(21)]
 for i in (4,5,*range(7,12),*range(13,21),*range(23,50)):
  assert groups[0][i]==list(scripts(emc,0))[i]
  groups[0][i]=list(scripts(emc,0))[i]
 for i in (17,19,20):
  groups[1][i]=list(scripts(emc,1))[i]
 # Mode 17 unlocks the second rage tier. Resolve the removed branch
 # from the matching GU programs instead of bundling original commands.
 second,=scripts(emc,17)
 assert not groups[17] and len(second)==42
 for i in (12,21,63,67):
  src=list(scripts(emc,1))[i]
  target=groups[1][i]
  attack=bytes((0,7,6))
  candidates=[(j,src[j:j+len(src)-len(target)+len(attack)]) for j in range(len(target))
              if target.startswith(attack,j) and src.startswith(target[:j])
              and src.endswith(target[j+len(attack):])]
  (j,conditional),=candidates
  assert len(conditional)>len(attack) and src.replace(conditional,attack)==target
  assert second.count(conditional)==1
  if i==12:shared=conditional
  else:assert shared==conditional
 groups[17]=[second.replace(shared,attack)]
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
def tower_ext(body):
 # MH4G m11025 stores scale (u16), size distribution, three quest
 # tuning rows, stamina rank and HP spread. GU places the last two on
 # opposite sides of the scale/distribution fields. Keep rank separate.
 path=base/'quest01.arc'
 record,=(r for r in rows(path) if r[0]==r'quest\m11025' and r[1]==EXT)
 source=read(path,record)
 assert source[4:8]==b'v005' and source[52:60]==bytes((100,0,0,65,109,87,4,1))
 assert len(body)==369 and struct.unpack_from('<H',body,100)[0]==544
 assert body[109:113] in (bytes((100,0,13,1)),bytes((100,0,0,4)))
 return body[:19]+b'\x05'+body[20:109]+source[52:55]+source[58:59]+body[113:]

def build(out, run):
 rom = out / 'romfs/nativeNX'
 # The two native hit windows identify the supported retail action table.
 code=(ROOT/'04_assets/MH4G exefs/exefs_up/code.bin').read_bytes()
 check(struct.unpack_from('<ff',code,0x5fde70)==(236.,282.), 'MH4G 1.2 hit windows')
 src=base/'em080.arc'
 data=base/'em_data.arc'
 from tune import tune
 normal=next(v for r in rows(data) if 'em011' in r[0] and (v:=read(data,r))[:3]==b'etd')
 assets=[(r[0],r[1],read(src,r)) for r in rows(src)]
 emd,etd=sorted(read(data,r) for r in rows(data) if 'em080' in r[0])
 assert u(etd,112)==1016 and u(etd,116)==3736
 emc=next(v for n,k,v in assets if n.endswith('em080_cmd'))
 stock=list(member_list(GU/'arc/enemy/em032_00.arc'))
 from skin import textures
 from model import mesh,visibility,break_table
 normal_emd=next(v for r in rows(data) if 'em011' in r[0] and (v:=read(data,r))[:3]==b'emd')
 from cues import pcm,pel,psl,schedule
 from blast import effects
 from powder import bind_cloud,shell
 visibility(emd,run)
 cues,bindings=schedule(assets,stock,run)
 write(out/'dust.pcm',pcm(assets))
 skins=textures(assets,stock)
 q=emit_quest(rom,544,12000544,'Molten Tigrex','大轰龙',arena=True)
 f=rom/'loc/arc/quest/q12000544.arc'
 write(f,arc([(n,k,tower_ext(v) if k==EXT else v)for n,k,v in member_list(f)]))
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
   v=tune(v,etd,normal)
  if v[:3]==b'DTB':
   assert v[21:25]==bytes.fromhex('6666663f')
   v=v[:21]+emd[12:16]+v[25:]
  if v[:3]==b'DTP':v=break_table(v,normal_emd,emd)
  if v[:3]==b'PEL' and n.endswith('02c'):v=pel(v,bindings)
  if v[:3]==b'PEL' and n.endswith('02u'):v=bind_cloud(v)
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
  entries.append((n,k,v))
 entries.extend(effects(assets,stock,bindings,base,rows,read))
 entries.extend(list(shell(assets,entries,code)))
 monster=dict(id=544,template=32,name='Molten Tigrex',names=['ティガレックス希少種','Molten Tigrex',None,None,None,None,None,'大轟龍','大轰龙'],resources=res)
 print(sorted(t['slot'] for t in res))
 write(out/'content.json',encode(finish_hunt(rom,monster,q)))
 ext=(rom/'loc/quest/questData/questData_12000544.ext').read_bytes()
 assert ext[105:113]==bytes((65,109,87,1,100,0,0,4))
 write(rom/'arc/enemy/em032_02.arc',arc(entries))
