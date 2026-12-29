import struct
def word(b,p):return struct.unpack_from('<I',b,p)[0]

def break_table(dtp,normal,rare):
 # The first GU break table has pairs of rank-specific thresholds.
 # Match them against both intact and damaged groups in CTR EMD.
 def thresholds(emd):
  rules=struct.iter_unpack('<IHHII',emd[word(emd,136):word(emd,140)])
  bypart={}
  for group,kind,show,part,n in rules:
   if kind==6:
    assert bypart.setdefault(part,n)==n
  return bypart
 src=thresholds(normal)
 dst=thresholds(rare)
 assert src=={0:2,4:1,6:1} and dst=={0:3,4:1,6:1}
 assert dtp[:3]==b'DTP' and word(dtp,72)==3
 b=bytearray(dtp)
 for pos in (77,81,85):
  part=b[pos]
  assert b[pos+1:pos+3]==bytes([src[part]])*2
  b[pos+1:pos+3]=bytes([dst[part]])*2
 assert [i for i in range(len(dtp)) if dtp[i]!=b[i]]==[78,79]
 return bytes(b)

def visibility(emd,run):
 # em080. EMD +136 refers to an array of {group, type, show, arg, count}.
 # Keep the GU blink/sleep groups 1..3. All other conditional groups use
 # the original CTR model IDs. Generate the predicates from the source.
 table=word(emd,136)
 rows=[]
 for i in range(26):
  group,kind,show,arg,n=struct.unpack_from('<IHHII',emd,table+i*16)
  if group==0xffffffff:break
  if group<4:continue
  assert show in (0,1)
  if kind==7:
   assert show and not n and 2<=arg<=1024 and arg&(arg-1)==0
  elif kind==6:
   assert (arg,n) in ((0,3),(4,1),(6,1))
  else:
   assert kind==1 and arg==1 and not n
  rows.append((group,kind,show,arg,n))
 assert i==25 and sorted(row[0] for row in rows)==[*range(4,25),101]
 assert sorted(row[3] for row in rows if row[1]==7)==[1<<i for i in range(1,11)]
 (run/'visibility.inc').write_text(''.join('{%d,%d,%d,%d,%d},\n'%row for row in rows),encoding='ascii')

def group_table(a,t):
 # The retained rare-form branch computes all ten masks, but GU's
 # em032_00 model lacks thirteen groups. Keep the original CTR IDs and
 # use conservative GU culling spheres, not the CTR dummy infinities.
 start=word(t,40)
 assert word(t,44)==start+32*word(t,32)
 old={word(t,p):t[p:p+32] for p in range(start,word(t,44),32)}
 ids=[word(a,p) for p in range(word(a,44),word(a,48),32)]
 assert ids==[*range(25),100,101] and set(old)=={*range(11),15,100,101}
 b=bytearray(t[:start])
 for group in ids:
  if group in old:src=group
  elif 11<=group<=14:src=group-4
  else:src=100
  b+=struct.pack('<I',group)+old[src][4:]
 pad=len(b)-word(t,44)
 b+=t[word(t,44):word(t,48)]
 struct.pack_into('<I',b,32,len(ids))
 struct.pack_into('<II',b,44,word(t,44)+pad,word(t,48)+pad)
 return b

def mesh(source,template):
 # CTR v230 uses 24-entry joint palettes. Switch v212 stores global
 # skeleton ordinals. Keep Switch materials and its per-bone cull data.
 a,t=source,template
 tail=not a[6]
 assert a[4]==230 and t[4]==212 and a[6]==t[6] in (0,41)
 if not tail:assert all(a[128+i*24:130+i*24]==t[132+i*24:134+i*24] for i in range(41))
 b=bytearray(t[:word(t,48)]) if tail else group_table(a,t)
 bounds={}
 for i in range(word(t,128)):
  off=word(t,48)+48*t[8]+144*i
  bounds[t[off]]=t[off:off+144]
 vb=bytearray();ib=bytearray();boxes=bytearray();groups=set();count=0
 for i in range(a[8]):
  off=word(a,52)+48*i
  desc=bytearray(a[off:off+48])
  n=struct.unpack_from('<H',desc,2)[0]
  group=desc[4];mat=desc[5]>>4
  stride=desc[10]
  start,rel,fmt,idx,total=struct.unpack_from('<5I',desc,12)
  src=word(a,56)+rel+stride*start
  faces=struct.unpack_from('<%dH'%total,a,word(a,60)+idx*2)
  used={j-start for j in faces if j!=65535}
  assert min(used)>=0 and max(used)<n
  first,last=min(used),max(used)
  if tail:mat=0
  groups.add(group)
  base=len(vb);ix=len(ib)//2;ids=set()
  for j in range(first,last+1):
   v=a[src+j*stride:src+(j+1)*stride]
   if tail:
    assert stride==32
    vb+=v[:16]+v[28:32]+struct.pack('<2e',*struct.unpack_from('<2f',v,16))*2
    ids.add(0)
    continue
   palette=6616+28*desc[37]
   indices=v[24:26]+v[32:34]
   weights=v[26:28]+v[34:36]
   assert max(indices)<24
   joints=bytes(a[palette+4+z]for z in indices)
   ids.update(z for z,w in zip(joints,weights) if w)
   x,y,z=struct.unpack_from('<3f',v)
   weights=[w/(sum(weights) or 1)for w in weights]
   uv=struct.pack('<2e',*struct.unpack_from('<2f',v,16))
   uv2=struct.pack('<2e',*struct.unpack_from('<2f',v,36)) if stride==44 else uv
   vb+=struct.pack('<4h',*(round(q*32767) for q in (x,y,z,weights[0])))+v[12:16]+v[28:32]+joints+uv+struct.pack('<2e',*weights[1:3])+uv2+bytes(4)+uv
  if ix%2:ib+=b'\xff\xff';ix+=1
  ib+=struct.pack('<%dH'%total,*(j-start-first if j!=65535 else j for j in faces))
  desc[:2]=bytes.fromhex('c0e4' if group==100 or (group==101 and mat==0) else 'ffef')
  struct.pack_into('<HH',desc,2,last-first+1,group+(mat<<12))
  desc[8:12]=bytes((1,0,28,68) if tail else (33, max(0,mat-1),40,68 if mat!=2 else 4))
  struct.pack_into('<6I',desc,12,0,base,0x5e7f2030 if tail else 0x64593025,ix,total,0)
  desc[36:40]=bytes((int(tail),len(ids),i+1,0))
  struct.pack_into('<HHI',desc,40,0,last-first,0)
  for joint in sorted(ids):
   box=bytearray(bounds.get(joint,next(iter(bounds.values()))))
   box[0]=joint
   boxes+=box
  count+=last-first+1
  b+=desc
 assert len(boxes)%144==0
 if not tail:assert groups=={*range(25),100,101}
 struct.pack_into('<H',b,8,a[8])
 struct.pack_into('<I',b,128,len(boxes)//144)
 b+=boxes
 if len(ib)%4:ib+=b'\xff\xff'
 struct.pack_into('<III',b,12,count,len(ib)//2,word(a,20))
 struct.pack_into('<I',b,24,len(vb))
 struct.pack_into('<III',b,52,len(b),len(b)+len(vb),len(b)+len(vb)+len(ib))
 return bytes(b+vb+ib+bytes(4))
