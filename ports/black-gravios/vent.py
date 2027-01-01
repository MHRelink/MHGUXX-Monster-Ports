"""Decode local MH4G em038 mono Nintendo DSP ADPCM, without block padding."""
import struct

CLIPS = (("fx_fire",20076,16000), ("laser_atk_s",10392,12000),
         ("pre_laser_atk",9601,16000))


def decode(data, samples, rate):
    if (data[:12] != bytes.fromhex('4d4144500500000001000001') or
            struct.unpack_from('<II',data,12)!=(samples,rate) or
            struct.unpack_from('<I', data, 28)[0] != 96 or any(data[80:82]) or
            len(data)<96+8*((samples+13)//14)):
        raise ValueError('Unexpected MH4G MADP')
    coefs = struct.unpack_from('<16h', data, 48)
    pcm = []
    prev = older = 0
    for offset in range(96, 96+8*((samples+13)//14), 8):
        header = data[offset]
        idx = (header >> 4)*2
        if idx >= 16 or header & 15 > 12:
            raise ValueError('Bad predictor')
        for value in data[offset+1:offset+8]:
            for nibble in (value >> 4, value & 15):
                delta = ((nibble ^ 8) - 8) << (header & 15)
                prediction = (prev*coefs[idx]+older*coefs[idx+1]+1024) >> 11
                older, prev = prev, max(-32768, min(32767, prediction+delta))
                pcm.append(prev)
    return struct.pack('<%dh' % samples, *pcm[:samples])


def bank(ctr):
    out = bytearray()
    for name,count,rate in CLIPS:
        data, = (v for n,v in ctr if n.endswith("em038_se_"+name))
        out.extend(decode(data,count,rate))
    return bytes(out[:60936])+smoke216(ctr)+bytes(out[60936:])


def smoke216(ctr):
    """Resolve the local JP em041 MSS -> SREQ -> SNDB -> MADP chain."""
    mss, = (v for n,v in ctr if v[:3]==b'MSS')
    req, = (v for n,v in ctr if v[:4]==b'SREQ')
    bank, = (v for n,v in ctr if v[:4]==b'SNDB')
    def u(data,p):
        return struct.unpack_from('<I',data,p)[0]
    if u(req,4)!=8 or u(req,12)!=16+92*u(req,8) or u(bank,4)!=11:
        raise ValueError('Unexpected request/bank layout')
    rows={struct.unpack_from('<H',req,i)[0]:req[i:i+92] for i in range(16,u(req,12),92)}
    for rid,op in ((216,1),(217,2)):
        r=rows[rid]
        # +16 is not the wave group. Group at +30, selector at +2.
        if (r[2],u(r,8),struct.unpack_from('<hH',r,28))!=(70,op,(-1,0)):
            raise ValueError('Unexpected 216/217 request target')
    if struct.unpack_from('<ffii',rows[216],36)!=(-3.,-3.,-100,0):
        raise ValueError('Changed 216 gain or pitch')
    found=[]
    for i in range(struct.unpack_from('<H',mss,8)[0]):
        motion,p=struct.unpack_from('<II',mss,1040+8*i)
        if motion!=2046:continue
        for k in range(struct.unpack_from('<H',mss,p+4)[0]):
            frame,q=struct.unpack_from('<II',mss,p+16+8*k)
            q+=p
            for j in range(struct.unpack_from('<H',mss,q+2)[0]):
                at=q+u(mss,q+4+4*j)
                if mss[at:at+16]!=struct.pack('<HH3I',355,259 if frame==122 else 3,3,6,3):continue
                rid,joint,flags=struct.unpack_from('<3H',mss,at+16)
                if rid in (216,217):found.append((frame,rid,joint,flags))
    if found!=[(122,216,2,0),(153,217,2,0)]:
        raise ValueError(('Unexpected smoke timeline',found))
    group, = (i for i in range(20,20+12*u(bank,8),12) if bank[i:i+2]==bytes(2))
    p=20+12*u(bank,8)
    names=[]
    for i in range(u(bank,12)):
        end=bank.index(0,p)
        if u(bank,end+1)!=0x67195a2e:raise ValueError('Unknown sound row')
        if u(bank,group+4)<=i<u(bank,group+16) and bank[end+17:end+20]==bytes([70])*3:
            names.append(bank[p:end].decode())
        p=end+81
    name,=names
    data,=(v for n,v in ctr if n==name)
    if not name.endswith('em038_se_smoke'):raise ValueError(name)
    # The beam can finish before 153. Bound this voice to the original
    # 31-frame window at 60 Hz even if the stop callback is skipped.
    rate=round(16000*2**(-100/1200))
    count=round(rate*31/60)
    raw=decode(data,37960,16000)
    samples=list(struct.unpack_from('<%dh'%count,raw))
    for i in range(80):samples[-80+i]=round(samples[-80+i]*(79-i)/80)
    print('MH4G 216/217',name,rate,count)
    return struct.pack('<%dh'%count,*samples)
