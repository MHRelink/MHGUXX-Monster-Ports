"""Build timed private cues for retained GU actions, using local 4G FX audio."""
import struct
def u(b,i):return struct.unpack_from('<I',b,i)[0]
def pcm(assets):
 out=bytearray()
 for name in ('spark','bomb','blast'):
  v=next(v for n,k,v in assets if n.endswith('em080_fx_'+name))
  assert v[:4]==b'MADP'
  count,rate=struct.unpack_from('<II',v,12)
  coef=struct.unpack_from('<16h',v,48)
  prev=last=0
  samples=[]
  for p in range(96,96+8*((count+13)//14),8):
   i=v[p]>>4;scale=1<<(v[p]&15)
   for j in range(14):
    x=(v[p+1+j//2]>>(4 if j%2==0 else 0))&15
    y=(x-16 if x>=8 else x)*scale+((coef[2*i]*last+coef[2*i+1]*prev+1024)>>11)
    prev,last=last,max(-32768,min(32767,y))
    samples.append(last)
  out+=struct.pack('<II%dh'%count,count,rate,*samples[:count])
 return bytes(out)


FX=r'effect\em\em032\em032_02_806'
def powder(v):
 # Private variant of GU foot dust. Preserve all native emitters, decay and textures.
 b=bytearray(v)
 for i in range(v[16]):
  p=48+(u(v,52+i*16)>>8)+76
  red,green,blue,alpha=v[p:p+4]
  b[p:p+4]=bytes((min(255,48+red*2),green*2//3,blue//3,alpha*4//5))
 return bytes(b)

def schedule(assets,stock,run):
 mef=next(v for n,k,v in assets if v[:3]==b'MEF' and n.endswith('080_1'))
 mapping={}
 for p in range(12,len(mef),72):
  uid,owner,fx,joint=struct.unpack_from('<HHHh',mef,p+4)
  if owner==80:mapping[uid]=(fx,joint,struct.unpack_from('<3f',mef,p+24))
 cues={};bindings={};audio=[]
 for n,k,v in assets:
  if v[:3]!=b'LMT' or n[-1] not in '02':continue
  bank=int(n[-1])
  gu=next(w for name,_,w in stock if w[:3]==b'LMT' and 'em032' in name and name[-1]==n[-1])
  for j in range(struct.unpack_from('<H',v,6)[0]):
   rec=u(v,8+4*j)
   if not rec or not u(v,rec+52):continue
   ev=u(v,rec+52)+144
   ct,q=struct.unpack_from('<II',v,ev+64)
   frame=0;hits=[];spark=False
   for mask,duration in struct.iter_unpack('<II',v[q:q+ct*8]):
    for ch in range(32):
     if not mask&(1<<ch):continue
     uid=struct.unpack_from('<H',v,ev+2*ch)[0]
     if uid not in mapping or uid in (3030,3031):continue
     assert duration==1
     fx=mapping[uid][0]
     bindings[uid]=mapping[uid]
     hits.append((frame,uid))
     if fx in (5,8,9) or (fx==6 and not spark):
      audio.append((bank*256+j,frame,{5:2,6:0,8:1,9:1}[fx]))
      spark=True
    frame+=duration
   if hits:
    frames=u(v,rec+8)
    assert u(gu,u(gu,8+j*4)+8)==frames
    cues.setdefault(bank,{})[j]=(frames,hits)
 assert cues[0][9][1]==[(48,3023),(74,3024),(98,3023)]
 assert cues[2][4][1][0]==(109,3010) and cues[2][9][1][2]==(60,3011)
 assert 25 not in cues[0] and 12 not in cues[2]
 (run/'dust.inc').write_text(''.join('{%d,%d,%d},\n'%row for row in audio))
 print('4G motions / FX / sounds',sum(map(len,cues.values())),sum(len(h) for slots in cues.values() for _,h in slots.values()),len(audio))
 return cues,bindings

def pel(v,bindings):
 p=8;groups=[]
 for h in range(3):
  rows=[]
  count=u(v,p);p+=4
  for _ in range(count):
   start=p;p+=1+v[p];p+=1+v[p]
   rows.append(v[start:p+160])
   p+=160
  groups.append(rows)
 assert p==len(v)

 def row(group,idx):
  return next(r for r in groups[group] if struct.unpack_from('<H',r,len(r)-112)[0]==idx)
 burst=row(2,1130)
 dust=row(1,2)
 for uid,(fx,joint,offset) in sorted(bindings.items()):
  scale={5:.59,6:1.35,8:.98,9:1.28,14:1.72}[fx]
  if fx in (6,14):
   b=bytearray(bytes([len(FX)])+FX.encode()+dust[1+dust[0]:])
  else:b=bytearray(burst)
  struct.pack_into('<3f',b,len(b)-160,*offset)
  struct.pack_into('<3f',b,len(b)-128,scale,scale,scale)
  struct.pack_into('<Hh',b,len(b)-112,uid,joint)
  groups[1].append(bytes(b))
 return v[:8]+b''.join(struct.pack('<I',len(rows))+b''.join(rows)for rows in groups)

def psl(v,cues):
 b=bytearray(v)
 # Bank 2 ends at slot 30 in GU. Move only the missing slots' worth of
 # data and relocate existing absolute pointers, including span tables. Record +12 can alias the next mask.
 old=struct.unpack_from('<H',b,6)[0]
 count=max(old,max(cues,default=-1)+1)
 if count>old:
  delta=(4*(count-old)+15)&~15
  b[8+4*old:8+4*old]=bytes(delta)
  struct.pack_into('<H',b,6,count)
  seen=set()
  def relocate(at):
   if at not in seen and u(b,at):
    struct.pack_into('<I',b,at,u(b,at)+delta)
    seen.add(at)
   return u(b,at)
  for i in range(old):
   addr=relocate(8+4*i)
   if addr:
    ch=relocate(addr+8)
    if ch:relocate(ch+328)
 for index,(frames,events) in cues.items():
  slot=8+4*index
  addr=u(b,slot)
  if not addr:
   addr=len(b)
   struct.pack_into('<I',b,slot,addr)
   b+=struct.pack('<4I',frames,0x200000,0,0)
  assert u(b,addr)==frames
  pos=u(b,addr+8)
  ch=bytearray(b[pos:pos+332]) if pos else bytearray(332)
  masks=[0]*(frames-1)
  if pos:
   p=u(ch,328);i=0
   for j in range(u(ch,324)):
    mask,length=struct.unpack_from('<II',b,p+8*j)
    masks[i:i+length]=[mask]*length;i+=length
   assert i==frames-1
  used=u(ch,0)
  for mask in masks:used|=mask
  bits={}
  for frame,uid in events:
   assert frame<len(masks)
   if uid in bits:
    masks[frame]|=bits[uid];continue
   bit=used.bit_length()
   used|=1<<bit
   struct.pack_into('<I',ch,0,u(ch,0)|(1<<bit))
   struct.pack_into('<H',ch,4+2*bit,uid)
   struct.pack_into('<I',ch,68+4*bit,3)
   bits[uid]=1<<bit
   masks[frame]|=1<<bit
  spans=[]
  for mask in masks:
   if not spans or spans[-1][0]!=mask:spans.append([mask,0])
   spans[-1][1]+=1
  struct.pack_into('<I',b,addr+8,len(b))
  struct.pack_into('<II',ch,324,len(spans),len(b)+332)
  b+=ch+b''.join(struct.pack('<II',*s)for s in spans)
 return bytes(b)
