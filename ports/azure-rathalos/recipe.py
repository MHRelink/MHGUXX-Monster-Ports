"""Generate a private Azure Rathalos on GU's species-2 template."""
import struct
import re
from quest import GU, ROOT, EXT, member_list, arc, write, emit_quest
from pub_quests import encode, tower_recipe
from fourth_gen import apply as finish_hunt
from source import bm, ctr, scripts, u
MOD='azure-rathalos'
LIBRARY='azure'
VERSION='0.4.0'
def texture(v,source):
 import texwrite as tx
 from PIL import Image,ImageFilter
 import numpy as np
 a=next(bm(w) for n,w in source if n.endswith('_01_BM'))
 b=next(bm(w) for n,w in source if n.endswith('_02_BM'))
 im=tx.decode_tex(tx.parse_tex(v))
 # One continuous 384-wide atlas, sampled at common pixel centres.
 # Scale detail comes from the registered GU diffuse, never its red hue.
 canvas=Image.new('RGB',(384,256))
 canvas.paste(b,(0,0));canvas.paste(a,(128,0))
 base=canvas.resize(im.size,Image.Resampling.LANCZOS)
 y=im.convert('L')
 def detail(layer,radius):
  return np.asarray(layer,dtype=np.float32)-np.asarray(layer.filter(ImageFilter.GaussianBlur(radius)),dtype=np.float32)
 val=np.asarray(base,dtype=np.float32)
 hi=np.clip(detail(y,1.55),-34,34)
 # Avoid strong halos on UV borders and the transparent wing cutouts.
 gain=np.clip((val.mean(2)-8)/38,0,1)
 val+=((.78*hi+.24*detail(base.convert('L'),2.1))*gain)[:,:,None]
 result=Image.fromarray(np.clip(val,0,255).astype('uint8'))
 result.putalpha(im.getchannel('A'))
 return tx.encode_like(v,result)

def commands(g,c):
 groups=[list(scripts(g,k)) for k in range(21)]
 a,b=[list(scripts(c,k)) for k in range(2)]
 branch = bytes((0x20,38))
 assert bytes((0x92,1,1))+branch in groups[0][0] and bytes((0x46,1,4))+branch in a[0]
 # Retail 4G em004 -> 38 -> 42. GU 14 ed wraps the old 07/6f action.
 groups[0][38]=a[38]
 assert a[42].replace(b'\0\7\x6f',b'\x14\xed')==groups[0][42]
 assert len(groups[1][237])==7 and groups[1][237][1:3]==bytes((7,111))
 assert groups[1][237][4:6]==bytes((4,3))
 # 4G exits the native claw recovery directly. The GU wrapper otherwise
 # adds a separate 4/3 hover after the 7/111 -> 7/112 sequence.
 groups[0][42]=a[42]
 assert len(b[39])==7 and b[39][1:3]==bytes((4,4)) and b[39][4:6]==bytes((7,111))
 groups[1][39]=b[39]
 # Fold the 4G species switches before running in GU's different ID space.
 def azure_branch(match):
  branches, default = match[1].split(b'F\2')
  choices = [v[1:] for v in branches.split(b'F\1')[1:] if v and v[0] == 4]
  assert len(choices)==1 and choices[0] and default
  return choices[0]
 for i in (9,24,75):
  v,count=re.subn(rb'F\x00F\x01\x02.*?F\x01\x04(.*?)F\x02.*?F\xff',rb'\1',b[i],flags=re.S)
  assert count and b'F\x00' not in v
  groups[1][i]=v
 groups[1][30],count=re.subn(rb'F\x00(.*?)F\xff',azure_branch,b[30],flags=re.S)
 assert count==2 and b'F\x00' not in groups[1][30]
 for i in (85,86):groups[1][i]=b[i][:2]+b[i].split(b'F\xff')[1]
 data=bytearray(g[:352])
 for j,items in enumerate(groups):
  start=len(data)
  struct.pack_into('<II',data,16+16*j,len(items),start)
  data+=bytes(16*len(items))
  for i,v in enumerate(items):
   assert v.endswith(b'\xff')
   struct.pack_into('<II',data,start+16*i,len(v),len(data))
   data+=v+bytes(-len(v)%16)
 assert all(list(scripts(data,j))==items for j,items in enumerate(groups))
 return bytes(data)

def combat(slot,v,t):
 d=bytearray(v)
 if slot==33:
  assert d[:3]==b'DTT' and len(t)==6518 and u(t,16)==4300
  d[56:60]=t[16:20]
  d[60:142]=t[160:242]
  d[142:222]=t[244:324]
  assert d[318:334]==t[3684:3700]==d[374:390] and d[334:350]==t[452:468]
  assert struct.unpack_from('<4f',t,436)==(700,1150,1900,4000)
  d[318:334]=t[436:452]
  assert u(t,u(t,64)+4)+8*4==3744 and u(t,3748)==1000
  assert struct.unpack_from('<3H',t,u(t,3744))==(100,800,65535)
  assert struct.unpack_from('<I4H',d,620)==(4,800,800,100,65535)
  d[624:626]=t[3748:3750]
  assert struct.unpack_from('<3H',d,980)==(1080,1080,1800)
  d[980:986]=t[3988:3994]
  d[430:486]=t[528:584]
  assert struct.unpack_from('<HH3f',t,528)[:2]==(450,5400)
  assert u(t,584)==3000 and struct.unpack_from('<HI',d,554)==(4800,6)
  assert d[640:860]==t[3760:3980]
  d[554:556]=t[584:586]
  d[860:964]=t[596:700]
 elif slot==26:
  assert u(t,112)==976 and u(t,116)==3176 and u(v,8)==64
  for i in range(54):
   p=16+i*32
   row=bytearray(t[976+i*40:1008+i*40])
   assert not row[31] and not row[18]%4
   row[31]=row[18]>>2
   row[18]=0
   row[28]=v[p+28]
   if i==50:row[6]=v[p+6]
   d[p:p+32]=row
 elif slot==28:
  assert u(t,108)==888 and u(v,8)==23
  for i in range(22):
   start=u(t,888+i*4)
   count,pos=struct.unpack_from('<II',v,16+i*8)
   assert t[start+count*40:][:2]==b'\xff\xff'
   for j in range(count):
    r=t[start+40*j:][:40]
    d[pos:pos+48]=r[:28]+bytes(4)+r[28:]+bytes(4)
    pos+=48
 return bytes(d)

def bodydata(gu,emd,etd):
 # EMD stores zero where GU uses FFFF for an unused second joint.
 # Keep GU collision flags, geometry, sever gate and part ID unchanged.
 assert gu[:4]==b'BDD\0' and u(gu,8)==32 and u(emd,32)==196 and u(emd,36)==1648
 offset=u(emd,32)+4*44
 stock=16+4*44
 assert struct.unpack_from('<8H',emd,offset)==(144,0,1,7,7,0,1,0)
 assert struct.unpack_from('<8H',gu,stock)==(144,65535,1,4,7,0,1,0)
 assert emd[offset+8:offset+44]==gu[stock+8:stock+44]
 assert tuple(etd[u(etd,28)+70:u(etd,28)+73])==(40,40,35)
 assert tuple(etd[u(etd,28)+40:u(etd,28)+43])==(22,22,20)
 for i in range(32):
  a=u(emd,32)+44*i;b=16+44*i
  assert emd[a:a+2]==gu[b:b+2] and emd[a+8:a+16]==gu[b+8:b+16]
  if i!=4:assert emd[a+6:a+8]==gu[b+6:b+8]
 return gu[:stock+6]+emd[offset+6:offset+8]+gu[stock+8:]

def motions(mot,gu):
 # Keep GU 1091 alongside the 4G-only actions. Each track stores two
 # absolute file offsets. Four event arrays follow the keyframe data.
 slot=8+67*4
 assert not u(mot,slot) and u(gu,slot)==2272
 head=u(gu,slot)
 lo,hi=u(gu,head),u(gu,u(gu,slot+4))
 assert (lo,hi,u(gu,head+4))==(0xc19ec,0xc425c,42)
 dst=bytearray(mot)
 pos=len(dst)
 dst+=gu[head:head+64]+gu[lo:hi]
 struct.pack_into('<I',dst,slot,pos)
 delta=pos+64-lo
 offsets=[pos,pos+52]+[pos+64+36*i+k for i in range(42) for k in (12,32)]
 offsets.extend(u(gu,head+52)+delta+72*i+68 for i in range(4))
 for at in offsets:
  p=u(dst,at)
  if p:
   assert lo<=p<hi
   struct.pack_into('<I',dst,at,p+delta)
 return bytes(dst)

def encounter(ext,quest,code):
 # 10917 em004 at slot zero. Keep GU battle rank separate from the menu.
 assert quest[4:8]==b'v005' and struct.unpack_from('<H',quest,192)[0]==10917
 assert struct.unpack_from('<IHHI',quest,204)==(1,4,1,0)
 assert quest[52:60]==bytes((100,0,28,61,102,82,4,2)) and quest[60:68]==bytes(8)
 p=u(code,0xe1a424+4*quest[54])-0x100000
 assert list(struct.iter_unpack('<3H',code[p:p+48]))==[
  (60,95,97),(60,98,100),(100,101,105),(100,106,110),
  (290,111,115),(290,116,120),(40,121,122),(60,123,125)]
 assert code[p+48:p+50]==bytes((255,255))
 assert ext[18:21]==bytes((3,0,9)) and ext[109:113]==bytes((100,0,13,1))
 # GU row 12 spans 95..125. size4g.h maps the real call's seed to this row.
 return ext[:19]+bytes((quest[139],))+ext[20:109]+quest[52:54]+bytes((12,quest[58]))+ext[113:]

def build(out, run):
 rom=out/'romfs/nativeNX'
 code=(ROOT/'04_assets/MH4G exefs/exefs_up/code.bin').read_bytes()
 for cmp_at,load_at,request in [(0x6cf7fc,0x6cf8ac,1092),(0x6cf9ec,0x6cfa40,1046)]:
  assert u(code,cmp_at-0x100000)==0xe3500004
  ins=u(code,load_at-0x100000)
  assert ins>>12==0xe59f1 and u(code,load_at+8+(ins&4095)-0x100000)==request
 src=list(ctr('em004.arc'))
 emd,t=sorted((v for n,v in ctr('em_data.arc',lambda n:n.endswith('em004'))),key=lambda v:v[:3])
 assert emd[:3]==b'emd' and t[:3]==b'etd'
 cmd=next(v for n,v in src if v[:3]==b'EMC')
 mot=next(v for n,v in src if n.endswith('em002_4') and v[:3]==b'LMT')
 assert [u(mot,u(mot,8+4*i)+8) for i in (7,22,32,56,68,69)]==[139,135,31,201,73,73]
 # MH4G uses the em004 mode-zero follow-up. GU 7/112 requests mode 37
 # which does not exist in the paired stock shell00 set.
 assert u(code,0x6cfa8c-0x100000)==0xe3a03000
 # 7/112 end check -> MH4G aerial recovery (state 3, request 0/6).
 # Keep the callback limited to the revision for which both paths match.
 for at,word in ((0x6cfa98,0xebfded5b),(0x6cfb4c,0x1b09bd41),
                 (0x93f060,0xe3a01003),(0x93f064,0xebff03ea),
                 (0x93f070,0xe3a07006),(0x93f0a8,0xebfee5c9)):
  assert u(code,at-0x100000)==word
 model=next(v for n,v in src if v[:4]==b'MOD\0')
 entries=[];resources=[]
 retail=list(member_list(GU/'arc/enemy/em002_00.arc'))
 shots={n.split('\\')[-1]:v for n,k,v in retail if n.startswith('shell\\em\\em002_00_shell00\\')}
 assert not any(name.endswith('037') for name in shots)
 assert struct.unpack_from('<f',shots['em002_00_00_sh000'],60)==(60.,)
 assert struct.unpack_from('<3f',shots['em002_00_00_sh000'],88)==(0.,-80.,80.)
 for n,k,v in retail:
  slot=None
  if n.startswith('enemy\\em002\\em002_00\\mod\\'):
   if k==0x58a15856:
    slot=int(n.endswith('_tail'))
    from mesh import convert
    geometry=next(w for key,w in src if key==r'enemy\em004\mod\em004'+('_tail' if slot else '') and w[:4]==b'MOD\0')
    v=convert(geometry,v,bool(slot))
    if not slot:
     assert sorted(model[128:1088:24])==sorted(v[132:1092:24])
     assert 14 not in model[128:1088:24] and 14 not in v[132:1092:24]
   if k==0x7cd0e77e:slot=3
   if n.endswith('_BM'):v=texture(v,src)
   n=n.replace('em002_00','em002_01')
   if k in (0x2749c8a8,0x7cd0e77e,0x58a15856):v=v.replace(b'em002_00',b'em002_01')
  elif k==0x76820d81 and n.endswith(tuple('em001_00_'+str(i) for i in range(4))):
   from curves import graft
   bank=int(n[-1]);slot=4+bank
   original=next(w for key,w in src if key.endswith('em001_'+str(bank)) and w[:3]==b'LMT')
   n=rf'enemy\em002\em002_01\mot\em002_01_{bank}'
   v=graft(original,v,bank)
  elif k==0x76820d81 and n.endswith('em002_00_4'):
   n=n.replace('em002_00','em002_01')
   slot=8;v=motions(mot,v)
  elif k==0x254309c9 and n.endswith('em002_00_4'):
   from flight import sequence
   slot=22;n=n.replace('em002_00','em002_01')
   mef=next(w for key,w in src if key.endswith('em002_1') and w[:3]==b'MEF')
   pel=next(w for key,_,w in retail if key.endswith('em002_00u') and w[:3]==b'PEL')
   v=sequence(v,mot,mef,pel)
  elif k==0x1ac7b52d and n.endswith('em002_00_bodydata'):
   slot=30;n=n.replace('em002_00','em002_01')
   v=bodydata(v,emd,t)
  elif k==0x3aabba02:
   n=r'enemy\cmd_tbl\em002_01_cmdtbl';slot=37;v=commands(v,cmd)
  elif n.startswith('enemy\\') and k in (0x70bb64ba,0x5653c1b0,0x48e8ac29,0x33a84e14):
   slot=46+int(n.split('hagi_s')[1][0]) if k==0x33a84e14 else {0x70bb64ba:26,0x5653c1b0:28,0x48e8ac29:33}[k]
   n=n.replace('em002_00','em002_01')
   v=combat(slot,v,t)
  if slot is not None:resources.append(dict(slot=slot,path=n))
  entries.append((n,k,v))
 assert sorted(r['slot'] for r in resources)==[0,1,3,4,5,6,7,8,22,26,28,30,33,37,46,47,48,49,50]
 write(rom/'arc/enemy/em002_01.arc',arc(entries))
 q=emit_quest(rom,258,12000258,'Azure Rathalos','苍火龙',arena=True)
 path=rom/'loc/arc/quest/q12000258.arc'
 original=next(v for _,v in ctr('quest01.arc',lambda n:n==r'quest\m10917'))
 write(path,arc([(n,k,encounter(v,original,code) if k==EXT else v) for n,k,v in member_list(path)]))
 q=tower_recipe(rom,q,MOD)
 m=dict(id=258,template=2,name='Azure Rathalos',names=['リオレウス亜種','Azure Rathalos',None,None,None,None,None,'蒼火龍','苍火龙'],resources=resources)
 write(out/'content.json',encode(finish_hunt(rom,m,q)))
