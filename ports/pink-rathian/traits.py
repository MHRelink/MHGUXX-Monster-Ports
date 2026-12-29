"""Private body collision and G-rank encounter parameters for MH4G em003."""
import struct

def word(data,pos):
    return struct.unpack_from('<I',data,pos)[0]

def require(condition,reason):
    if not condition:
        raise ValueError(reason)

def behavior(code):
    def at(pc):
        return word(code,pc-0x100000)
    def jump(action):
        # MH4G 6D1CB0 dispatches group 7 via unsigned byte [status+1CB].
        pc=at(0x6d1cb8+4*action)+12
        op=at(pc)
        require(op>>24==0xea,'Unexpected action stub')
        return pc+8+(((op&0xffffff)^0x800000)-0x800000)*4
    require(all(jump(i)==0x6ca1ac for i in (80,83,88,89)) and
            all(jump(i)==0x6cdbd0 for i in (90,91)) and
            all(jump(i)==0x6cfb70 for i in (113,114)),'Flip dispatch')
    require([at(i) for i in (0x6ca4c8,0x6ca4cc,0x6ca4f0,0x6ca8ec,
                              0x6ca480,0x6ca334,0x6cfe2c)]==
            [1075,1073,1074,1076,0xe3a0202d,0xe3a02007,0xe3a0202d],'4G tail routes')
    require(all(jump(i)==0x6c9fa0 for i in (8,34)) and
            [struct.unpack_from('<f',code,i-0x100000)[0] for i in
             (0x6ca188,0x6ca190,0x6ca198,0x6d088c,0x6d0b18,0x6d08ac)]
            ==[78,120,164,64,69,74],'4G fireball timing')

def break_groups(dtp,emd):
    # The G-rank triplets selected at GU +CF56B4 already agree with
    # MH4G's condition 6. Verify them without allocating a private DTP.
    start=word(emd,136)
    require(dtp[:4]==b'DTP\0' and start==2760 and word(emd,140)==3048,'Break tables')
    pairs=list(struct.iter_unpack('<IHHII',emd[start:start+128]))
    for i,(slot,part,a,b) in enumerate(((1,6,4,5),(2,10,6,7),(6,2,2,3),(0,14,102,10))):
        threshold=dtp[77+part]
        require(pairs[2*i:2*i+2]==[(a,6,0,slot,threshold),(b,6,1,slot,threshold)],
                ('Break gate mismatch',slot,threshold))

def body(gu,emd,etd):
    start=word(emd,32)
    require(gu[:4]==b'BDD\0' and word(gu,8)==32 and start==196 and word(emd,36)==1648,'Body layout')
    require(etd[314:317]==bytes((38,30,25)) and etd[284:287]==bytes((24,24,20)),'Tail rows')
    out=bytearray(gu)
    for i in range(32):
        a,b=start+44*i,16+44*i
        old=struct.unpack_from('<8H',gu,b)
        new=struct.unpack_from('<8H',emd,a)
        # GU encodes an absent second joint as 0xffff. Preserve the host's
        # joint and flag conventions and the sever gate. Row 4 is the tip.
        require(new[:1]+(new[1] or 65535,)+new[2:3]+new[4:]==old[:3]+old[4:],('Body shape',i))
        if i==4:
            require(old[:5]==(144,65535,1,4,7) and new[3]==7,'Tip binding')
            out[b+6:b+8]=emd[a+6:a+8]
        else:
            require(old[3]==new[3],('Unexpected damage slot',i))
        # End B is unused on type 0 spheres. Avoid copying dead fields.
        length=16 if old[2]==0 else 28
        out[b+16:b+16+length]=emd[a+16:a+16+length]
    return bytes(out)

def encounter(ext,quest,code):
    require(quest[4:8]==b'v005' and struct.unpack_from('<H',quest,192)[0]==10833 and
            quest[52:60]==quest[60:68]==bytes((100,0,28,42,100,56,4,0)),'10833 size and stamina')
    p=word(code,0xe1a424+4*quest[54])-0x100000
    bands=list(struct.iter_unpack('<3H',code[p:p+48]))
    require(bands==[(60,95,97),(60,98,100),(100,101,105),(100,106,110),
                    (290,111,115),(290,116,120),(40,121,122),(60,123,125)] and
            code[p+48:p+50]==b'\xff\xff','Size group 28')
    require(ext[109:113]==bytes((100,0,13,1)),'GU boss layout')
    # GU row 12 has every size from 95 to 125. The private BEFORE callback
    # feeds its percentile for the actual MH4G selection, retaining GU's draw.
    return ext[:109]+quest[52:54]+bytes((12,quest[58]))+ext[113:]

def stamina(dtt,etd):
    # GU+554 and 4G ETD+64: per-rank stamina on recovery and initial pool.
    e=word(etd,64)
    p=word(etd,e+4)+4*8
    require(dtt[620:632]==struct.pack('<I4H',4,800,800,100,65535),'Rank 4 stamina')
    require(etd[p+4:p+6]==struct.pack('<H',1000) and
            etd[word(etd,p):word(etd,p)+6]==struct.pack('<3H',100,800,65535),'4G stamina')
    dtt[624:626]=etd[p+4:p+6]



def status(dtt,etd):
    # 4G ETD table pointers, mirrored in GU +57740 as a 16-byte record,
    # six 12-byte records, a 12-byte pair table and the 14-byte blast row.
    rows=struct.unpack_from('<9I',etd,68)
    require(rows==(596,612,624,636,648,660,672,684,696),'Ailment tables')
    require(dtt[640:860]==etd[3760:3980],'Status timing')
    require(struct.unpack_from('<6H',dtt,912)==(180,600,5,0,75,480) and
            struct.unpack_from('<6H',etd,648)==(180,600,5,600,75,480),'Exhaust data')
    require(struct.unpack_from('<6H',dtt,936)==(60,0,0,0,100,800) and
            struct.unpack_from('<6H',etd,672)==(50,0,0,0,60,410),'Riding data')
    require(dtt[924:936]==etd[660:672] and dtt[960:974]==etd[696:710],
            'Aerial stagger or blast data')
    # Keep GU-only indexing and padding beyond this run of records.
    dtt[860:974]=etd[596:710]
