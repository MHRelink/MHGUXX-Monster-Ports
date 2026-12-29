"""Build an MH4G 1.2 Stygian port for GU 1.4.0. Input ROMs remain local."""
from pathlib import Path
from quest import ROOT as root,GU,member_list,arc,EXT,write,emit_quest
from pub_quests import encode, tower_recipe
from fourth_gen import apply as finish_hunt
import struct,re,zlib,json,os,subprocess
import lz4.block
import tune
from capstone import Cs,CS_ARCH_ARM,CS_MODE_ARM

MOD='stygian-zinogre'
LIBRARY='stygian'
VERSION='0.8.0'
dst=root/'04_assets/private_arc/stygian_313'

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

base=root/'04_assets/MH4G romfs/000400000011D700/data'
def u(v,i):return struct.unpack_from('<I',v,i)[0]
def check(ok,what):
 if not ok:raise ValueError(what)
def scripts(v,g):
 n,o=struct.unpack_from('<II',v,16+16*g)
 for i in range(n):
  l,s=struct.unpack_from('<II',v,o+i*16);yield v[s:s+l]

def maps(v):
 ids={3:13,4:14,5:2,13:250,15:12}
 return re.sub(rb'\*\x01(.)',lambda m:b'*\1'+bytes([ids[m[1][0]]]),v)

def translate(g,i,v):
 # The GU runtime implements patrol selection through opcodes 94/95.
 if g==0:
  if i==0:return v[:2]+bytes.fromhex('9e0000')+v[4:14]+v[16:82]+v[96:]
  if i==1:return bytes.fromhex('940000950000ff')
  if i==2:
   # Only Volcanic Hollow, Heaven's Mount and Sunken Hollow are registered.
   v=maps(v[:2]+v[151:412]+v[469:604]+v[629:])
   return v.replace(b'\x36\0\0',b'\x96\0\0').replace(b'\x4d\0',b'\x97\0')
  if i==3:return v[:35]+v[72:]
 if (g,i) in ((0,12),(0,13),(0,14),(8,0)):
  pre,rest=v.split(bytes.fromhex('4600460130'),1)
  selected=rest.split(bytes.fromhex('460131'),1)[1]
  branch=re.split(b'\x46\x01\x72|\x46\x02',selected,1)[0]
  return pre+branch+selected.split(bytes.fromhex('46ff'),1)[1]
 if g==1:
  if i in (18,19,20,31,57,74,80):return v.rsplit(b'F\2',1)[1][:-3]+b'\xff'
  if i==59:return v.rsplit(b'*\2',1)[1][:-3]+b'\xff'
  if i in (62,63,88):return maps(v)
 if g==20:
  # The high bit selects GU's imported transition table.
  return bytes.fromhex('a00000a100')+maps(re.sub(rb'\x05\x08(.)',lambda m:b'\5\x08'+bytes([128+m[1][0]]),v,flags=re.S))
 return v

def decisions(emc,indices=(4,5,15,16,17,18)):
 # The six shared flat combat tables, plus GU-only tables in control tests.
 # Other routines can have nested
 # switches or literal 02 01 inside their operands.
 commands=list(scripts(emc,0))
 for i in indices:
  data=commands[i]
  for m in re.finditer(rb'\x02\x00(.*?)\x02\xff',data,re.S):
   options=m[1].split(b'\x02\x01')
   check(options[0]==b'' and all(options[1:]),('decision layout',i,m.start()))
   lo=0
   start=m.start()+2
   for seq,v in enumerate(options[1:]):
    end=start+2+len(v)
    # Two disabled choices in table 5 have zero weight. Keep their
    # script offsets intact. Three branches return without an action.
    check(len(v)==1 or v[1]==20,('combat choice',i,start))
    yield i,m.start(),seq,start,end,lo,lo+v[0],v[1:]
    start=end
    lo+=v[0]
   check(lo==100 and start==m.end()-2,('weights',i,m.start()))

def ai(emc,stock):
 # Both VMs draw modulo 100 and stop at the first cumulative total
 # strictly above the roll. A slot's action roll is a separate value.
 check(W(0x93a280)==0x51eb851f and W(0x915520)==0xdaffff82,'4G weighted choice')
 check(stock[:8]==emc[:8]==b'EMC\0\x04\x08\x12\x20' and u(stock,8)==21 and
       u(emc,8)==23,'GU/4G EMC versions')
 options=list(decisions(emc))
 check(len(options)==714 and len({x[:2]for x in options})==95 and
       sum(x[5]==x[6] for x in options)==2,'4G combat tables')
 # GU's own 0/14 switches on variant 1 (op 92) and charge (op 6f).
 # 0/15 and 0/16 are identical to 4G, but many of their child scripts
 # changed. Compare complete payloads, not just the probability ranges.
 ranges=lambda data:[(i,j,low,high) for i,_,j,_,_,low,high,_ in data]
 check(ranges(decisions(stock))==ranges(options),'GU/4G combat weights')
 groups=[list(scripts(stock,g)) for g in range(21)]
 check(len(groups[0])==23 and len(groups[1])==180 and
       sum(map(len,groups))==226 and
       bytes.fromhex('9201016f00006f010120106f02200f6fff') in groups[0][14],
       'GU em057 variant selector')
 count=changed=0
 for g in range(21):
  for i,v in enumerate(scripts(emc,g)):
   new=translate(g,i,v)
   if new!=groups[g][i]:
    check(g!=0 or i not in (15,16),'unexpected GU Stygian combat table')
    groups[g][i]=new
    changed+=1
   count+=1
 check((count,changed)==(136,63),'4G/stock script coverage')
 # Rebuild each index and align each script. GU and 4G child scripts
 # have different sizes, so writing them in-place can overwrite a neighbor.
 out=bytearray(stock[:16])+bytearray(16*len(groups))
 for g,group in enumerate(groups):
  start=len(out)
  struct.pack_into('<II',out,16+16*g,len(group),start)
  out+=bytes(16*len(group))
  for i,v in enumerate(group):
   check(v.endswith(b'\xff'),('EMC end',g,i))
   struct.pack_into('<II',out,start+i*16,len(v),len(out))
   out+=v+bytes(-len(v)%16)
 check(len(out)==18656 and all(list(scripts(out,g))==rows for g,rows in enumerate(groups)),
       'rebuilt Stygian EMC')
 return bytes(out),count

def attacks(etd,template):
 start,end=struct.unpack_from('<II',etd,112)
 check((start,end)==(1000,4000) and len(template)==2480,'ETD/HDE')
 out=bytearray(template)
 for i in range(75):
  src=etd[start+40*i:start+40*(i+1)]
  k=16+32*i
  # 4G packs the high value into bits 18..23. GU uses byte 31 instead.
  row=bytearray(src[:32])
  check(not row[31] and row[18]%4==0 and row[28] in (0,1),'ETD flags')
  row[31]=row[18]>>2
  row[18]=0
  row[28]=template[k+28]  # GU-specific reaction class
  out[k:k+32]=row
 return bytes(out)

def hit_shapes(etd,template):
 # 4G ETD has 32 sentinel-terminated sets. GU HTS uses two aligned
 # vectors per entry and one extra (empty) set for template 57.
 check(template[:4]==b'HTS\0' and u(template,8)==33 and u(etd,108)==872,'shape layout')
 out=bytearray(template[:280])
 for i in range(33):
  offset=len(out)
  if i<32:
   src=u(etd,872+4*i)
   limit=u(etd,876+4*i) if i<31 else 9324
   check(limit>src and (limit-src)%40==0 and etd[limit-40:limit-38]==b'\xff\xff','shape end')
   for j in range(src,limit-40,40):
    out+=etd[j:j+28]+bytes(4)+etd[j+28:j+40]+bytes(4)
  struct.pack_into('<II',out,16+8*i,(len(out)-offset)//48,offset)
 check(len(out)==4360,'85 collision shapes')
 return bytes(out)

md=Cs(CS_ARCH_ARM,CS_MODE_ARM)
def W(x):return u(code,x-0x100000)
def group(i):return W(0x83f24c+i*4)
tables={1:(0x83c6c0,44),2:(0x82d554,83),7:(0x83ac84,221),13:(0x837fe0,8)}


def armcase(i):
 a=W(0x83ac84+i*4);args=[None]*5
 for _ in range(15):
  x=next(md.disasm(code[a-0x100000:a-0x100000+4],a))
  if x.mnemonic in ('bl','b'):
   a=int(x.op_str[1:],16)
   if 0x83aff8<=a<0x83bf54:continue
   return (hex(a),*args[1:])
  if x.mnemonic=='mov' and x.op_str.startswith('r'):
   j,src=x.op_str.split(', ');args[int(j[1:])]=int(src[1:],0) if src.startswith('#') else args[int(src[1:])]
  if x.mnemonic=='str' and x.op_str.endswith('[sp]'):args[4]=args[int(x.op_str[1])]
  a+=4
 return ('?',)

def shell_vectors():
 # Execute only the JP 1.2 per-species initializer. Skip the unrelated
 # global zero-fill at d0a4d8. No emulator state enters the runtime mod.
 import unicorn as uc
 from unicorn import arm_const as reg
 cpu=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM)
 for p in (0xd0a000,0xfcc000):
  cpu.mem_map(p,4096)
  cpu.mem_write(p,code[p-0x100000:p-0x100000+4096])
 cpu.reg_write(reg.UC_ARM_REG_C1_C0_2,0xf00000)
 cpu.reg_write(reg.UC_ARM_REG_FPEXC,1<<30)
 for start,stop in ((0xd0a0c8,0xd0a0cc),(0xd0a374,0xd0a4d8),(0xd0a520,0xd0ac04)):
  cpu.emu_start(start,stop,count=600)
  check(cpu.reg_read(reg.UC_ARM_REG_PC)==stop,'4G projectile initializer')
 return cpu.mem_read(0xfcc3d0,0x180),cpu.mem_read(0xfcc550,26*72)

def projectile_parameters(image):
 # MH4G 0x8400d8 looks up one of five 72-byte tables by rank and type.
 # The 3DS vectors in the first 48 bytes are built by static initializers.
 # The six floats following them are already present in the ExeFS.
 check(W(0x83f94c)==0xed8d8a15 and W(0x83f950)==0xed8d8a27 and
       W(0x83f7d4)==0xed9f8aa1 and W(0x83fa60)==0 and
       W(0x83fa68)==u(image,0xdb80)==0x43960000,
       '4G type 4 paired launch')
 # 1/6 (clip 19) and both halves of 2/40 (clips 3 and 4) use
 # three preceding 24-byte tables. Their positions also come from
 # the static initializer, not the zero-filled on-disk coordinates.
 pillars,vectors=shell_vectors()
 for ref,src,dst,count in ((0x8309f8,0xfcc3d0,0x13e4c,5),
                           (0x82ed34,0xfcc460,0x13edc,5),
                           (0x82ed50,0xfcc4f0,0x13f6c,3)):
  start=src-0xfcc3d0
  rows=pillars[start:start+24*(count+1)]
  check(W(ref)==src and len(rows)==24*(count+1) and u(rows,24*count)==0xbf800000
        and all(u(rows,i*24)==u(image,dst+i*24) for i in range(count+1)),
        ('4G pillar pattern',hex(src)))
  image[dst:dst+len(rows)]=rows
 # MH4G 83f800 selects the primary row. A charged launch also uses
 # the adjacent row. Keep the original seven clip variants including 549/550.
 selectors=bytes(W(W(0x83f80c+i*4))&255 for i in range(7))
 check(selectors==image[0x14770:0x14777]==bytes((2,0,4,6,8,2,0)),'4G paired rows')
 for ref,source,base,count in ((0x840208,0xfcc550,0x14020,4),
                               (0x840204,0xfcc670,0x14140,4),
                               (0x84020c,0xfcc790,0x14650,4),
                               (0x840210,0xfcc8b0,0x14260,4),
                               (0x840214,0xfcc9d0,0x14380,10)):
  check(W(ref)==source,'4G projectile table')
  for i in range(count):
   p=source-0x100000+72*i+48
   dest=base+72*i+48
   start=source-0xfcc550+72*i
   image[dest-48:dest]=vectors[start:start+48]
   params=code[p:p+24]
   check(image[dest:dest+24]==params,('shell scalar layout',base,i))
   image[dest:dest+24]=params
   if source==0xfcc9d0:
    # The launcher raises both staging points by 300 (already done at
    # guest d908), then overwrites amplitude on BOTH stack copies with
    # zero.  Without that last override the straight shots swerve by
    # 300/500 units and keep the wrong velocity after passing the target.
    struct.pack_into('<f',image,dest+12,0.0)

def charge_table(code):
 # Run only em049's signed point-cost routine. Its charge check reads
 # s+7e6b, work at actor+8d88, and the quest getter reads quest+8b.
 import unicorn as uc
 from unicorn import arm_const as reg
 cpu=uc.Uc(uc.UC_ARCH_ARM,uc.UC_MODE_ARM)
 for p in (0x842000,0x8f9000,0x684000,0xf9f000):
  cpu.mem_map(p,0x1000)
  cpu.mem_write(p,code[p-0x100000:p-0x100000+4096])
 actor,s,work,hub,quest,stop=0x2000000,0x2010000,0x2020000,0x2030000,0x2040000,0x2050000
 cpu.mem_map(actor,0x61000)
 for p,x in [(actor+0xe28,s),(actor+0x8d88,work),(0xf9fb1c,hub),
             (hub+0xd480,quest),(quest+0x64,quest)]:
  cpu.mem_write(p,struct.pack('<I',x))
 cpu.mem_write(s+0x7e6b,b'\x01')
 result=bytearray(512)
 for bank,level in enumerate([1,5]):
  cpu.mem_write(quest+0x8b,bytes([level]))
  for i in range(221):
   for regid,v in [(reg.UC_ARM_REG_R0,actor),(reg.UC_ARM_REG_R1,i),
                   (reg.UC_ARM_REG_LR,stop),(reg.UC_ARM_REG_SP,stop+0x8000)]:
    cpu.reg_write(regid,v)
   cpu.mem_write(work,b'\x64\0')
   cpu.emu_start(0x8424c4,stop,count=180)
   cost=100-int.from_bytes(cpu.mem_read(work,2),'little')
   check(cpu.reg_read(reg.UC_ARM_REG_PC)==stop and cost in (0,1,2,3,5),'4G charge walk')
   result[256*bank+i]=cost
 check(list(result[256+118:256+125])==[0,0,0,0,1,1,1] and
       (result[186],result[442],result[256+210])==(5,2,1),'charge debit tiers')
 return result

def arm_block(run, name, flags=()):
 # The builder selects the NDK host directory for both targets.
 clang=Path(os.environ['MH_PORT_CLANG'])
 objcopy=clang.with_name('llvm-objcopy'+clang.suffix)
 readobj=clang.with_name('llvm-readobj'+clang.suffix)
 source=Path(__file__).with_name(name)
 obj=run/source.with_suffix('.o').name
 binary=run/source.with_suffix('.bin').name
 subprocess.run([clang,'--target=armv7-none-eabi',*flags,'-c',source,'-o',obj],check=True)
 check(b'.rel.text' not in subprocess.check_output([readobj,'-r',obj]),name+' relocation')
 subprocess.run([objcopy,'-O','binary','-j','.text',obj,binary],check=True)
 return binary.read_bytes()

def dispatch(image,run):
 global code
 code=(root/'04_assets/MH4G exefs/exefs_up/code.bin').read_bytes()
 check(W(0x83f238)==0xe5901e28 and W(0x83ac78)==0xe35100dd and group(7)==0x83f330,'requires 4G update')
 for target,sites in [(0x900014,(0x832520,0x832d50,0x832ed0,0x837c90,0x837e50)),
                      (0x904c1c,(0x832598,0x832d74)),
                      (0x92b4b4,(0x837d7c,0x837f40))]:
  for site in sites:
   check(W(site)==0xeb000000|(((target-site-8)//4)&0xffffff),('chain call',hex(site)))
 check(W(0x837e18)==0x41f00000 and W(0x837fa4)==0x43100000,'7/99 timing')
 projectile_parameters(image)
 # 4G 838b5c is shared by 125/126. 838910 handles both 109/127.
 # Keep GU channel 0 and remap 26->52 always, 31->66 only while charged.
 check(W(0x838b80)==0xe3a02034 and W(0x838a40)==0xe3a02042,'HDE variants')
 check(u(image,0x55dc)==0xe694 and u(image,0x5548)==0xe356000f and u(image,0x5584)==0xe3040e0c,'hit remap table')
 remap=image[0x13bd0:0x13c2a]+bytes([7,125,0,26,0,52,7,127,0,31,1,66])
 image[0x19500:0x19500+len(remap)]=remap
 for at,value in [(0x55dc,0x19500-0x553c),(0x5548,0xe3560011),(0x5584,0xe30c0e0c)]:
  struct.pack_into('<I',image,at,value)
 old=[struct.unpack_from('<3I',image,i) for i in range(0x164c8,0x16990,12)]
 keys={k for k,_,_ in old}
 def add(slot,handler,args,g=7):
  key=g+slot*256
  check(key not in keys,slot)
  keys.add(key)
  old.append((key,handler,int.from_bytes(bytes(x or 0 for x in args),'little')))
 # Recover arguments from the ARM cases, not from GU's same-numbered moves.
 for i in [79,80,116,117,128,129,184,185,37,94,114,105,106,107,108,122,123,124,*range(139,154),211,212,213]:
  f,*params=armcase(i)
  handler={'0x831ae8':0x6d54,'0x835a58':0x5a24,'0x834d20':0x7a14,'0x83751c':0xc73c}[f]
  if handler==0xc73c:params[1]=7
  add(i,handler,params)
 # The ordinary turns (90/91) wait for motion end. Scripted variants
 # follow at 52/60. Both sides use 4G's charged and wide-turn rates.
 check(W(0x834c6c)==0x3fa66666 and W(0x834c7c)==0x3f8ccccd,'4G turn rates')
 for i in range(221):
  if W(0x83ac84+4*i)==0x83b040:continue
  f,*params=armcase(i)
  if f=='0x83495c' and params[1]!=255 and params[2] not in (8,9,12,13,70,71,81,82,118,119,130,131,99):
   add(i,0x19000,params)
 for i in [8,9,10,11,12,13,70,71,81,82,118,119,130,131,*range(178,184),42,99,219]:
  f,*params=armcase(i)
  check(f in {'0x8323cc','0x833464','0x83ddb0','0x83e0e0','0x83559c','0x837b00','0x83a4e4'},f)
  add(i,0x19100 if i==219 else 0x1a000,params[:3]+[i])
 for i in range(221):
  if W(0x83ac84+4*i)==0x83b040 or 7+i*256 in keys:continue
  f,*params=armcase(i)
  if f=='0x83495c':add(i,0x19000,params)
 # 4G group 2 closes distance before dispatching the same claw variants.
 for i in range(53,61):
  a=W(0x82d554+4*i)
  check(W(a+20)&0xffffff00==0xe3a02000 and W(a+28)==(0xea000000|((0x82f7c0-a-36)//4)),('approach',i))
  target=W(a+20)&255
  check(7+target*256 in keys,('claw',target))
  add(i,0x5a70,[(i-53)&1,target,0,0],2)
 for i,args in [(71,[1,0,0,1]),(74,[1,1,31,0])]:
  a=W(0x82d554+4*i)
  check(W(a+24)==(0xeb000000|(((0x82d014-a-32)//4)&0xffffff)),('rush',i))
  add(i,0x5e28,args,2)
 check(W(0xb58c58)==0xe92d41f0 and W(0xb58d80)==0xee310a40,'4G attack clock')
 for name,offset,limit in [('chain',0x1a000,0x1d000),('attack_time',0x1e000,0x1e800)]:
  body=arm_block(run,name+'.c',[
    '-marm','-mfpu=vfpv3','-mfloat-abi=hard','-O2','-ffreestanding','-fno-jump-tables',
    '-fno-builtin','-fno-unwind-tables','-fno-stack-protector','-fno-vectorize','-fno-slp-vectorize'])
  check(0<len(body)<=limit-offset and not any(image[offset:offset+len(body)]),name+' allocation')
  image[offset:offset+len(body)]=body
 body=arm_block(run,'arm_clock.s')
 check(len(body)==0x164 and not any(image[0x1e800:0x1e964]),'local attack table')
 image[0x1e800:0x1e964]=body
 for at,ins,target in [(0x551c,0xe30703e1,0x1e800),(0xe058,0xe3500001,0x1e860),(0xe034,0,0x1e940)]:
  check(u(image,at)==ins,'private attack entry')
  struct.pack_into('<I',image,at,0xeb000000|((target-at-8)//4))
 body=arm_block(run,'turn.s')
 check(len(body)==0x154 and len(old)<256 and u(body,0x150)==0xea000000|(((0x9af0-0x19158)//4)&0xffffff),'block size or 219 branch')
 image[0x19000:0x19000+len(body)]=body
 body=arm_block(run,'charge.s')
 check(len(body)==0x400 and not any(body[0x200:]) and not any(image[0x1f000:0x1f400]) and
       u(image,0x35f4)==0xeb003830 and u(image,0x116bc)==0xe1a01000 and
       W(0x8424c4)==0xe92d4070 and W(0x842724)==0xebf9067d and W(0x842790)==0xe8bd8070,
       'charge entry and original')
 image[0x1f000:0x1f200]=body[:0x200]
 image[0x1f200:0x1f400]=charge_table(code)
 struct.pack_into('<I',image,0x35f4,0xeb000000|((0x1f000-0x35fc)//4))
 for off,value in [(0x57b8,0x18000-0x576c),(0x5780,0xe3530000+len(old)-1),(0x5794,0xe3530000+len(old)),(0x169e0,0x18000)]:
  struct.pack_into('<I',image,off,value)
 for j,(key,fn,args) in enumerate(old):
  g,i=key&255,key>>8
  table,n=tables[g]
  check(i<n and 0x820000<W(table+i*4)<0x850000,(g,i))
  struct.pack_into('<3I',image,0x18000+j*12,key,fn,args)
 return len(old)

def tower_hunt(monster,out,run):
 # One public hunt under the old arena ID. The collection index and
 # GU's AI difficulty byte are independent. Apply the G-rank fields last.
 rom=out/'romfs/nativeNX'
 quest=emit_quest(rom,313,12000313,'Stygian Zinogre','狱狼龙',arena=True)
 quests=base/'quest01.arc'
 original=read(quests,next(r for r in rows(quests) if r[0]==r'quest\m10930'))
 rel=Path('loc/arc/quest/q12000313.arc')
 entries=[];found=0
 for name,kind,v in member_list(rom/rel):
  if kind==EXT:
   check(len(v)==369 and v[18:21]==bytes((3,0,9)),'arena rank fields')
   v=tune.encounter(v[:19]+bytes((5,))+v[20:],original,code,run)
   found+=1
  entries.append((name,kind,v))
 check(found==1,'single EXT')
 write(rom/rel,arc(entries))
 q=tower_recipe(rom,quest,MOD)
 manifest=finish_hunt(rom,monster,q)
 # Zinogre belongs to the fanged wyverns in the GU field guide.
 monster['note']['family']=12
 ext=(rom/'loc/quest/questData/questData_12000313.ext').read_bytes()
 check(ext[105:113]==bytes((61,104,82,2,100,0,12,4)), '10930 encounter')
 write(out/'content.json',encode(manifest))

def carve_tables(stock):
 # GU requires all five carve resources to finish initialization, including
 # for arena hunts. A failed load leaves actor+7652 clear, so GU skips every
 # incoming attack at 36b424. The older 01 tables refer to external items
 # 0xa6xx. Use GU's own template loot until dedicated materials exist.
 rows={n:v for (n,k),v in stock.items() if k==0x33a84e14}
 result={}
 for i in range(5):
  key=rf'enemy\hagi\hagi_s{i}_em057'
  v=rows[key+'_00']
  check(len(v)==346 and v[:4]==bytes.fromhex('03011214') and
        all(item<0x8000 for _,_,item in struct.iter_unpack('<BBH',v[26:])),
        ('GU carve table',i))
  result[key+'_01']=v
 return result

def combat_template():
 # Only the private combat section of the local GU port. The first pages
 # stay empty for Relink's own continuations. No service table or loader.
 image=bytearray(0x20000)
 combat=(dst/'combat.arm').read_bytes()
 check(len(combat)==0x169e8-0x3498,'combat section')
 image[0x3498:0x169e8]=combat
 check(u(image,0x57b8)==0x10d5c and u(image,0xe034)==0,'Relink template')
 # Only species 313 may enter the action and projectile handlers.
 # In particular, 0xfff is a possible content ID, not a safe wildcard.
 check(u(image,0x3c58)==0xe3001139 and u(image,0x3c64)==0x0a000006 and
       u(image,0x3c68)==0xea000057 and not any(image[0x57bc:0x5810]) and
       all(u(image,k)==0xe3002139 and u(image,k+12)==0x1a000009
           for k in (0xd124,0xd680)), 'species 313 guards')
 for i in range(0x3498,0x11f40,4):
  ins=u(image,i)
  if (ins>>25)&7==5:
   target=i+8+(ins&0xffffff)*4-((ins&0x800000)<<3)
   check(not (0<=target<0x3498 or 0x3ab0<=target<0x3c44 or
              0x57bc<=target<0x5810),('orphan branch',hex(i)))
 return image

def combat_sites(image):
 # A stub's position in the private template fixes its job. Do not rely on
 # the order of declarations in port.json when connecting these entries.
 targets=(0xf03620,0xeef31c,0x7dc2c,0xeefed0,0xef3214,0xb1d1c,0xf060c4,
          0xef4484,0xef6450,0xef6338,0xefa930,0xefaa6c,0xefaab4,0x70028)
 claims=json.loads(Path(__file__).with_name('port.json').read_text(encoding='utf8'))['hooks']
 expected={(i,'exclusive','species',8) for i in targets}
 expected.add((0x684b4,'before','species',None))
 check(len(claims)==len(expected) and
       {(int(h['offset'],16),h['mode'],h['scope'],h.get('size')) for h in claims}==expected,
       'Stygian hook ownership differs from port.json')

 # Read each pair of original instructions from the local GU executable.
 # Registration and first-frame installation both compare against this copy.
 main=(root/'04_assets/gu-native/exefs/main').read_bytes()
 check(main[:4]==b'NSO0' and u(main,20)==0 and u(main,24)==0x13f1dec,'expected GU 1.4.0 main')
 start,size=u(main,16),u(main,24)
 if u(main,12)&1:
  packed=main[start:start+u(main,96)]
  text=lz4.block.decompress(packed,uncompressed_size=size)
 else:
  text=main[start:start+size]
 check(len(text)==size and u(text,0x16919c)==0xe92d4830 and u(text,0x1691a0)==0xe1a04000,
       'GU attack interface')
 entries=[i for i in range(0x3498,0x3ab0,4) if u(image,i+8)==0xea000004]
 check(len(entries)==len(targets) and entries[-1]==0x3a48,'private combat entry layout')
 sites=[]
 # Two inline paths have an extra exit. Only an empty return slot needs
 # a Relink continuation that replays the displaced pair.
 for offset,entry,slot in zip(targets,entries,(*range(12),13,15),strict=True):
  resume=0x16488+4*slot
  direct=u(image,resume)
  check(direct==(offset+8 if slot in (7,8,9,11,13) else 0),'private combat continuation')
  sites.append((offset,u(text,offset),u(text,offset+4),entry,0 if direct else resume))
 return sites

def species():
 prefix=r'enemy\em057\em057_01'
 model=prefix+r'\mod\em057_01'
 motion=prefix+r'\mot\em057_01_'
 paths={0:model,1:model+'_tail',3:model}
 paths.update({4+i:motion+str(i) for i in (0,2,3)})
 paths.update({11:motion+'cam',12:r'sound\call\em\em057_01',
               13:r'sound\se\em\em057_01\snd_em057_01',17:r'effect\pel\em\em057_01u'})
 paths.update({18+i:'effect\\psl\\'+motion+str(i) for i in (0,2,3)})
 paths.update({26:r'enemy\hit_data\em057_01_attackdata',31:r'enemy\cam_body_data\em057_01_cambodydata',
               33:r'enemy\dt_tune\em057_01_dttune',37:r'enemy\cmd_tbl\em057_01_cmdtbl'})
 areas=('area_link','area_eat','map_info','area_select','area_patrol')
 paths.update({40+i:rf'enemy\{key}\em057_01' for i,key in enumerate(areas)})
 names=['ジンオウガ亜種','Stygian Zinogre',None,None,None,None,None,'獄狼龍','狱狼龙']
 return dict(id=313,template=57,name=names[1],names=names,
             resources=[dict(slot=k,path=v) for k,v in paths.items()])

def build(mod,run):
 for name in ('combat.arm','em057_01.arc'):
  if not (dst/name).is_file():
   raise ValueError(f'Missing private Stygian input {dst/name}. See ports/{MOD}/README.md')
 out=mod
 image=combat_template()
 sites=combat_sites(image)
 ed=base/'em_data.arc'
 emd,etd=sorted(read(ed,r)for r in rows(ed) if 'em049' in r[0])
 check(emd[:4]==b'emd\0' and etd[:4]==b'etd\0','em049')
 monster=base/'em049.arc'
 emc=next(read(monster,r)for r in rows(monster) if r[0].endswith('_cmd'))
 count=dispatch(image,run)
 folder=Path('romfs/nativeNX/arc/enemy/em057_01.arc')
 monster_def=species()
 resources=monster_def['resources']
 check(all(r['slot'] not in (28,30,46,47,48,49,50) for r in resources),'private hit, body and carve slots')
 path=r'enemy\hit_data\em057_01_hitsize'
 resources.append(dict(slot=28,path=path))
 body_path=r'enemy\body_data\em057_01_bodydata'
 resources.append(dict(slot=30,path=body_path))
 stock={(n,k):v for n,k,v in member_list(GU/'arc/enemy/em057_00.arc')
        if k in (0x33a84e14,0x3aabba02,0x70bb64ba,0x5653c1b0,0x1ac7b52d)}
 carves=carve_tables(stock)
 resources.extend(dict(slot=46+i,path=n)for i,n in enumerate(carves))
 tower_hunt(monster_def,out,run)
 clips={r[0][-1]:read(monster,r) for r in rows(monster) if re.search(r'em048_[023]$',r[0]) and read(monster,r)[:3]==b'LMT'}
 check(set(clips)==set('023'),'LMT banks')
 data=[]
 for name,kind,v in member_list(dst/folder.name):
  check(kind not in (0x33a84e14,0x3aabba02) and not name.startswith('enemy\\hit_data\\'),
        'Expected asset-only input without AI, attack or carve tables')
  if name==r'enemy\dt_tune\em057_01_dttune':
   v=tune.tune(etd,v)
  if name==r'enemy\body_data\em057_00_bodydata':
   check(kind==0x1ac7b52d and v==stock[name,kind],'em057 BDD template')
   name=body_path
   v=tune.body(emd,v)
  if v[:3]==b'LMT' and name[-1] in clips:
   source=clips[name[-1]]
   if name[-1]=='2':
    # GU adds motion 554 (bank 2 slot 42) after the original LMT.
    check(u(source,176)==0 and u(v,176)>=len(source),'GU extra motion')
    source=source[:176]+v[176:180]+source[180:]+v[len(source):]
   check(len(source)==len(v),'motion length')
   v=source
  data.append((name,kind,v))
 check(sum(n==body_path for n,k,v in data)==1 and
       sum(n==r'enemy\dt_tune\em057_01_dttune' and len(v)==1403 for n,k,v in data)==1,
       'private em049 body and DTT')
 # Preserve member order in the local archive. Source all three tables
 # from retail GU + 4G, independent of the old port's command data.
 cmd,num=ai(emc,stock[r'enemy\cmd_tbl\em057_00_cmdtbl',0x3aabba02])
 hde=attacks(etd,stock[r'enemy\hit_data\em057_00_attackdata',0x70bb64ba])
 hts=hit_shapes(etd,stock[r'enemy\hit_data\em057_00_hitsize',0x5653c1b0])
 data.insert(19,(r'enemy\cmd_tbl\em057_01_cmdtbl',0x3aabba02,cmd))
 data.insert(200,(r'enemy\hit_data\em057_01_attackdata',0x70bb64ba,hde))
 data.insert(742,(path,0x5653c1b0,hts))
 print('4G commands',num,'(63 overrides on GU em057_00)')
 data.extend((n,0x33a84e14,v)for n,v in carves.items())
 (out/folder).parent.mkdir(exist_ok=True,parents=True)
 (out/folder).write_bytes(arc(data))
 with (run/'behavior.h').open('w') as f:
  print('#define MOVES',count,file=f)
  print('static const struct site sites[]={',file=f)
  for row in sites:print('{'+','.join(map(hex,row))+'},',file=f)
  print('};\nstatic const unsigned char behavior[0x20000]={',file=f)
  for i in range(0,len(image),32):
   if any(image[i:i+32]):print('[%d]='%i+','.join(map(str,image[i:i+32]))+',',file=f)
  print('};',file=f)
 print('moves',count)
