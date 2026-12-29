"""Private GU rShell profiles for em080 41/0, 3/137 and 1/19."""
import struct
from blast import path, u, convert, EFL


UID = 3180
SRC = r'shell\em\em032_02_shell00\em032_02_00'
DST = r'shell\em\em032_02_shell80\em032_02_80'
RADIAL = r'shell\em\em032_02_shell01\em032_02_01'
MUZZLE = r'shell\em\em032_02_shell81\em032_02_81'
BOULDER = r'shell\em\em032_02_shell82\em032_02_82'


def bind_cloud(pel):
    """Extend only em032_02u. Each group is chosen by the projectile."""
    data = bytearray(pel)
    p = 8
    templates = {}
    for bank in range(3):
        start, count = p, u(data, p)
        p += 4
        for _ in range(count):
            pos = p
            p += 1+data[p]
            text = data[pos+1:p]
            extra = p
            p += 1+data[p]
            uid, joint = struct.unpack_from('<Hh', data, p+48)
            assert not UID<=uid<=UID+3
            if bank == 2 and uid in (0,30):
                assert text == (rb'effect\cm\cm202_200' if not uid else rb'effect\cm\cm202_250') and joint == -1
                templates[uid] = bytearray(data[extra:p+160])
            p += 160
    assert p == len(data) and len(templates)==2
    for idx,fx in enumerate((20,2,3,4)):
        name=path(fx).encode()
        # The impact must be a one-shot. The flying effect follows the owner.
        template=templates[30 if idx>=2 else 0]
        struct.pack_into('<3f',template,len(template)-128,1,1,1)
        struct.pack_into('<H',template,len(template)-112,UID+idx)
        struct.pack_into('<I',template,len(template)-88,0xffffffff if idx==0 else 1)
        data+=bytes([len(name)])+name+template
    struct.pack_into('<I',data,start,count+4)
    return bytes(data)


def one_mode(v,src,dst):
    """Keep only mode 0 and the resource references after its array."""
    assert v[:3]==b'XFS' and u(v,20)+24==884 and u(v,888)+888==len(v)
    count=u(v,917)
    assert count in (16,74) and count+2==u(v,8)
    end=908+u(v,908)
    stop=925+u(v,925)
    assert stop==1195 and u(v,end)==8
    b=bytearray(v[:stop]+v[end:])
    for o,count in ((8,3),(917,1),(888,len(b)-888),(908,stop-908)):
        struct.pack_into('<I',b,o,count)
    assert b.count(src.encode()) in (6,7) and len(src)==len(dst)
    return b.replace(src.encode(),dst.encode())


def shell(assets, entries, code):
    # Resolve the 62/19 pair actually referenced by vtable E4DE78, +58.
    # MH4G 1.2 BF0240 indexes the two-dimensional EFL path table.
    def ctr(addr):
        return u(code, addr-0x100000)
    kind, fx = struct.unpack_from('<BB', code, 0x10108a8-0x100000)
    string = ctr(ctr(ctr(0xbf0268)+4*kind)+4*fx)-0x100000
    name = code[string:string+64].split(b'\0')[0].decode()
    assert (kind, fx, name) == (62, 19, r'effect\efl\em\em080\em080_020')
    source, = (v for n, k, v in assets if n == name and k == EFL)
    template = next(v for n, k, v in entries if k == EFL)
    effect = convert(source, 0xffffffff, template)
    assert effect[16] == 3 and u(effect, 44) == 0
    yield path(20), EFL, effect
    # 4G C6AEAC..C6AED8. Mode 0 has a separate hit row and size table.
    time, mode = struct.unpack_from('<fI', code, 0x10108b0-0x100000)
    assert time == 240 and mode == 0
    index = 0x10108c0-0x100000+mode*40
    attack = bytearray(code[index:index+32])
    shape_pos = ctr(0x10108ac+4*attack[25])-0x100000
    shape = code[shape_pos:shape_pos+40]
    assert attack[4:9] == bytes((0, 0, 1, 0, 48))
    assert attack[18] == 2 and attack[24:27] == bytes((10, 0, 1))
    # 4G C6AFB8 refreshes +1C0 to 100 every update. The live attack
    # still has 98.99 remaining after 237 ticks. GU counts it down
    # normally, so cover the complete 240-tick lifetime in the HDS.
    assert struct.unpack_from('<h',attack,2)[0] == 99
    assert ctr(0xc6b050) == 0x42c80000
    struct.pack_into('<h',attack,2,int(time))
    assert struct.unpack_from('<H10xf', shape) == (1001, 180)
    assert not any(shape[16:]) and code[shape_pos+40:shape_pos+42] == b'\xff\xff'
    # The host resolves the private rShell explicitly. Do not replace
    # the actor's existing shell00/01, their registry IDs or their rows.
    for n, k, v in entries:
        if not n.startswith(SRC):
            continue
        key = n[len(SRC):]
        b = bytearray(v)
        if key == '' and v[:3] == b'XFS':
            b=one_mode(v,SRC,DST)
        elif key=='_snd000':
            assert len(v)==20 and not u(v,8)
        elif key == '' and v[:3] == b'FUP':
            assert len(v) == 24 and struct.unpack_from('<f', v, 20)[0] == 180
            struct.pack_into('<f', b, 20, time)
        elif key == '_sh000':
            assert struct.unpack_from('<6i', v, 8) == (3, 3, 1, 0, -1, -1)
            # Fixed heading from the request. No pitch, child rocks or drift.
            struct.pack_into('<3fIff', b, 32, 8, 0, 0, 0, 0, 0)
        elif key == '_hit000':
            assert len(v) == 24 and not u(v, 20)
        elif key == '_ef000':
            assert len(v) == 489 and u(v, 413) == 0
            struct.pack_into('<I', b, 413, UID)
            for pos in (437, 461, 485):
                assert u(v, pos) == 30
                struct.pack_into('<III', b, pos-8, 999, 1, 0xffffffff)
        elif key == '_hitdata':
            assert v[:3] == b'HDS' and u(v, 8) == 4 and len(v) == 240
            b = b[:72]
            struct.pack_into('<I', b, 8, 1)
            b[16:48] = attack
        elif key == '_hitsize':
            assert v[:3] == b'HTS' and len(v) == 72 and u(v, 20) == 24
            # Retain GU's shell collision flags in the shape header.
            assert u(v, 24) == 1001
            b[36:52] = shape[12:28]
            b[56:68] = shape[28:40]
        else:
            continue
        yield DST+key, k, bytes(b)
    yield from volley(assets,entries,code,template)


def volley(assets,entries,code,template):
    """The close blast and the travelling shell share one native serial."""
    def ptr(ad):
        return u(code,ad-0x100000)
    # MH4G 1.2 C31474 (flight), C33CEC and C33B84 (ground / wall).
    for ad,fx,count in ((0xff83a8,2,3),(0xff8788,3,7),(0xff8b68,4,5)):
        bank,idx,mask=struct.unpack_from('<BBxxI',code,ad+19*8-0x100000)
        name=ptr(ptr(ptr(0xbf0268)+4*bank)+4*idx)-0x100000
        path4=code[name:name+64].split(b'\0')[0].decode()
        assert (bank,idx,mask)==(62,fx+2,1)
        assert path4==r'effect\efl\em\em080\em080_%03d'%fx
        raw,=(v for n,k,v in assets if n==path4 and k==EFL)
        converted=convert(raw,mask,template)
        assert converted[16]==count
        yield path(fx),EFL,converted
    # C3A3E8. The stationary 3/137 attack has no separate effect.
    assert ptr(0xffe9f4+137*8)==65535
    assert ptr(0xffb858+4*19)==70
    assert struct.unpack_from('<f',code,0xffba4c+4*19-0x100000)==(180.,)
    for close,src,dst in ((True,RADIAL,MUZZLE),(False,SRC,BOULDER)):
        off=(0xfffc58+40*137 if close else 0xffa958+40*70)-0x100000
        attack=bytearray(code[off:off+32])
        assert struct.unpack_from('<hhHB',attack)==((4,10,60,31) if close else (0,99,70,2))
        assert attack[18]==10 and attack[24]==10 and attack[26]==2 and not attack[31]
        box=ptr((0xfff9e4 if close else 0xffa878)+4*attack[25])-0x100000
        shape=code[box:box+40]
        assert struct.unpack_from('<H10xf',shape)==((255,350) if close else (1001,210))
        assert code[box+40:box+42]==b'\xff\xff'
        assert struct.unpack_from('<f',shape,36)==((300.,) if close else (0.,))
        # GU separates element flags. Use GU's shell hit category and
        # private shape index zero. 4G refreshes the 99-tick travelling
        # attack. GU counts it down continuously (as for 41/0).
        attack[31],attack[18]=attack[18]>>2,attack[18]&3
        attack[25]=0
        if not close:
            struct.pack_into('<H',attack,2,180)
        for n,k,v in entries:
            if not n.startswith(src):
                continue
            key=n[len(src):]
            b=bytearray(v)
            if key=='' and v[:3]==b'XFS':
                b=one_mode(v,src,dst)
            elif not key and not close:
                assert v[:3]==b'FUP' and struct.unpack_from('<f',v,20)==(180.,)
            elif key=='_sh000' and close:
                # GU 1038CF8 and 5FB3AC put shell01 on the owner's floor
                # when flag 0x80 is set. Here use the supplied joint origin.
                assert len(v)==48 and not u(v,20)
                struct.pack_into('<i',b,20,-1)
            elif key=='_sh000' and not close:
                # Match the existing straight GU throw, fixed pitch/yaw
                # supplied by the owner, no secondary shots on landing.
                assert len(v)==56 and struct.unpack_from('<ii',v,24)==(-1,-1)
                struct.pack_into('<f',b,40,0)
            elif key=='_ef000':
                if close:
                    assert len(v)==441 and u(v,413)==32
                    struct.pack_into('<III',b,405,999,1,0xffffffff)
                else:
                    assert len(v)==489 and not u(v,413)
                    for j,effect in enumerate((1,3,2,3)):
                        struct.pack_into('<I',b,413+24*j,UID+effect)
            elif key=='_hitdata':
                assert v[:3]==b'HDS'
                b=b[:72]
                struct.pack_into('<I',b,8,1)
                attack[28]=v[44]
                b[16:48]=attack
            elif key=='_hitsize':
                assert v[:3]==b'HTS' and len(v)==72
                assert u(v,24)==u(shape,0)
                b[28:32]=shape[4:8]
                b[36:52]=shape[12:28]
                b[56:68]=shape[28:40]
            elif key not in ('_hit000','_sh000','_snd000'):
                continue
            yield dst+key,k,bytes(b)
