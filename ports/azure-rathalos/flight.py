"""Translate only matching 4G channels into the private GU bank-4 effect sequence."""
import struct
from source import u

def sequence(stock,lmt,mef,pel):
 # em002_00u already contains these bindings, with the same attachment
 # translations as 4G. The host and the other Raths keep their tables.
 assert struct.unpack_from('<4sHH',stock)==(b'PSL\0',2,69) and mef[:4]==b'MEF\0'
 me={struct.unpack_from('<H',mef,j+4)[0]:mef[j:j+72] for j in range(12,len(mef),72)}
 trans={4000:(230,859),4001:(231,1050),4002:(232,1241),4011:(230,859)}
 for key,(uid,j) in trans.items():
  assert struct.unpack_from('<H',pel,j)[0]==uid
  assert me[key][24:48]==pel[j-48:j-24]
 out=bytearray(stock)
 for i,expected in [(37,[4000,4001,4002,2011,1100]),(68,[1100,4011])]:
  assert not u(stock,12+4*i)
  h=u(lmt,12+4*i)
  frames=u(lmt,h+8)
  events=u(lmt,h+52)+144
  assert list(struct.unpack_from('<32H',lmt,events))==expected+[0]*(32-len(expected))
  # Keep mapped channels only. 1100 is a shared cue, 2011 uses a
  # different attachment in GU. Neither is given a fabricated effect.
  mapping={j:trans[k][0] for j,k in enumerate(expected) if k in trans}
  spans=[]
  off=u(lmt,events+68)
  for j in range(u(lmt,events+64)):
   flags,duration=struct.unpack_from('<II',lmt,off+j*8)
   mask=sum(1<<b for b,k in enumerate(mapping) if flags&(1<<k))
   if spans and mask==spans[-1][0]:spans[-1][1]+=duration
   else:spans.append([mask,duration])
  assert sum(r[1] for r in spans)==frames
  # PSL uses the playable interval, excluding the terminal LMT key.
  spans[-1][1]-=1
  if not spans[-1][1]:spans.pop()
  if i==68:assert spans==[[0,9],[1,63]]
  out+=bytes(-len(out)%16)
  pos=len(out);c=pos+12
  struct.pack_into('<I',out,12+4*i,pos)
  out+=struct.pack('<III',frames,0x200000,c)+bytes(332)
  struct.pack_into('<I',out,c,(1<<len(mapping))-1)
  for j,uid in enumerate(mapping.values()):
   struct.pack_into('<H',out,c+4+2*j,uid)
   struct.pack_into('<I',out,c+68+j*4,4)
  struct.pack_into('<II',out,c+324,len(spans),len(out))
  for mask,length in spans:out+=struct.pack('<II',mask,length)
  print('PSL',1024+i,mapping,spans)
 return bytes(out)
