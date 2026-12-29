"""Build timed private cues for retained GU actions, using local 4G FX audio."""
import struct
def u(b,i):return struct.unpack_from('<I',b,i)[0]
def pcm(assets):
 out=bytearray()
 for name in ('spark','bomb'):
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


from blast import path
FX=path(6)

def requests(assets,cues,run):
 # Native em011 MSS is shared by all three Tigrex in MH4G. The conditional
 # 320/355 pair requests 207 at the specified joint. Never patch shared MSS.
 mss=next(v for n,k,v in assets if v[:3]==b'MSS')
 req=next(v for n,k,v in assets if v[:4]==b'SREQ')
 bank=next(v for n,k,v in assets if v[:4]==b'SNDB')
 assert u(req,4)==8 and u(req,12)==16+92*u(req,8)
 rows={struct.unpack_from('<H',req,p)[0]:req[p:p+92] for p in range(16,u(req,12),92)}
 import re
 waves=re.findall(rb'sound[^\0]+',bank)
 group=next(u(bank,p+4) for p in range(20,20+12*u(bank,8),12) if bank[p:p+2]==b'\x14\x00')
 voice=[]
 for num,wave,link in ((207,b'spark',208),(208,b'bomb',-1)):
  r=rows[num]
  assert struct.unpack_from('<hH',r,28)==(link,20) and u(r,24)==2
  assert waves[group+r[2]].endswith(b'em080_fx_'+wave)
  db,hi,pitch,delay=struct.unpack_from('<ffii',r,36)
  assert db==hi and 0<=delay<=100
  voice.append((10**(db/20),2**(pitch/1200),delay/1000))
 (run/'voice.inc').write_text(''.join('{%.8ff,%.8ff,%.8ff},\n'%v for v in voice))
 audio=[]
 cond=struct.pack('<HH3I3I',320,3,11,11,7,66,1,2)
 play=struct.pack('<HH3I',355,3,3,6,3)
 for i in range(struct.unpack_from('<H',mss,8)[0]):
  motion,p=struct.unpack_from('<II',mss,1040+8*i)
  bank,j=divmod(motion,1000)
  count=struct.unpack_from('<H',mss,p+4)[0]
  for k in range(count):
   frame,q=struct.unpack_from('<II',mss,p+16+8*k)
   q+=p
   ct=struct.unpack_from('<H',mss,q+2)[0]
   if ct<2:continue
   prev,cur=struct.unpack_from('<II',mss,q+4*(ct-1))
   if mss[q+cur:q+cur+18]!=play+b'\xcf\0':continue
   assert mss[q+prev:q+cur]==cond
   joint,flags=struct.unpack_from('<HH',mss,q+cur+18)
   assert flags==0 and frame<cues[bank][j][0]
   audio.append((bank*256+j,frame,joint))
 assert len(audio)==97 and len({x[0] for x in audio})==28
 assert [t for m,t,_ in audio if m==516]==[112,122,130,142,146,160,174]
 assert [t for m,t,_ in audio if m==9]==[50,76,102]
 return audio

def schedule(assets,stock,run):
 mef=next(v for n,k,v in assets if v[:3]==b'MEF' and n.endswith('080_1'))
 mapping={}
 for p in range(12,len(mef),72):
  uid,owner,fx,joint=struct.unpack_from('<HHHh',mef,p+4)
  if owner==80:
   mapping[uid]=(fx,joint,1<<u(mef,p+16),mef[p+24:p+72])
 cues={};bindings={}
 for n,k,v in assets:
  if v[:3]!=b'LMT' or n[-1] not in '02':continue
  bank=int(n[-1])
  gu=next(w for name,_,w in stock if w[:3]==b'LMT' and 'em032' in name and name[-1]==n[-1])
  for j in range(struct.unpack_from('<H',v,6)[0]):
   rec=u(v,8+4*j)
   if not rec or not u(v,rec+52):continue
   ev=u(v,rec+52)+144
   ct,q=struct.unpack_from('<II',v,ev+64)
   frame=0;hits=[]
   for mask,duration in struct.iter_unpack('<II',v[q:q+ct*8]):
    for ch in range(32):
     if not mask&(1<<ch):continue
     uid=struct.unpack_from('<H',v,ev+2*ch)[0]
     if uid not in mapping or uid in (3030,3031):continue
     assert duration==1
     bindings[uid]=mapping[uid]
     hits.append((frame,uid))
    frame+=duration
   if hits:
    frames=u(v,rec+8)
    assert u(gu,u(gu,8+j*4)+8)==frames
    cues.setdefault(bank,{})[j]=(frames,hits)
 assert cues[0][9][1]==[(48,3023),(74,3024),(98,3023)]
 assert cues[2][4][1][0]==(109,3010) and cues[2][9][1][2]==(60,3011)
 assert 25 not in cues[0] and 12 not in cues[2]
 audio=requests(assets,cues,run)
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
 for uid,(fx,joint,mask,transform) in sorted(bindings.items()):
  base=dust if fx in (6,14) else burst
  name=path(fx).encode()
  b=bytearray(bytes([len(name)])+name+base[1+base[0]:])
  b[-160:-112]=transform
  struct.pack_into('<Hh',b,len(b)-112,uid,joint)
  struct.pack_into('<I',b,len(b)-88,mask)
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
