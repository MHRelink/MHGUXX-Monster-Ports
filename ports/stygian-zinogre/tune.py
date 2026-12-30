"""Translate only layouts checked against MH4G 1.2 em049 and GU 1.4 em057."""
import struct

def need(test, description):
    if not test:
        raise ValueError("Stygian data layout: " + description)

def word(data, at):
    return struct.unpack_from('<I', data, at)[0]

def encounter(ext, quest, code, run):
    """GU group 12 can return all sizes present in JP 1.2 group 28."""
    need(quest[4:8]==b'v005' and struct.unpack_from('<H',quest,192)[0]==10930
         and quest[52:60]==bytes((100,0,28,61,104,82,4,2)) and
         quest[60:68]==bytes(8), 'quest 10930 single target')
    p = word(code, 0xe1a424+4*quest[54])-0x100000
    bands = list(struct.iter_unpack('<3H',code[p:p+48]))
    need(code[p+48:p+50]==b'\xff\xff' and word(code,0x1a9134)==0x2015aea7,
         '4G size group 28')
    # The callback needs cumulative limits and a span per interval.
    total, expected = 0, 95
    with (run / 'size_bands.inc').open('x', encoding='ascii') as fp:
        for weight, lo, hi in bands:
            need(weight > 0 and expected == lo <= hi <= 125, 'size interval')
            total += weight
            print('{%d,%d,%d},' % (total, lo, hi-lo+1), file=fp)
            expected = hi+1
    need(total == 1000 and expected == 126, 'size distribution')
    need(ext[109:113]==bytes((100,0,13,1)), 'GU encounter layout')
    return ext[:109]+quest[52:54]+bytes((12,quest[58]))+ext[113:]

def body(emd, gu):
    """Physical BDD, independent from the camera BDD in slot 31."""
    need(len(gu)==1248 and gu[:4]==b'BDD\0' and word(gu,8)==27 and
         word(emd,32)==196 and word(emd,36)==196 and word(emd,52)==2748,
         'body table')
    start = word(emd, 32)
    rows = list(struct.iter_unpack('<8H7f', emd[start:start+29*44]))
    need(rows[28][0]==65535 and [row[0] for row in rows[25:28]]==[255,140,0]
         and gu[-88:-84]==b'\xff\0\xff\xff', 'body sentinel')
    result = bytearray(gu[:16])
    struct.pack_into('<I', result, 8, 28)
    # GU em057 keeps the broad auxiliary sphere last. Use its sentinel
    # for an unused joint, and retain its cut-tail flag only on 144/145.
    # 4G bit 2 does not occur on the equivalent GU head and limb shapes.
    for i in [*range(25),26,27,25]:
        j,other,shape,zone,part,mask,flags,pad,*geometry = rows[i]
        need(shape in (0,1,2) and part<8 and zone<8 and not pad and
             flags in (0,1,4) and (flags==1)==(j==144 and other==145)
             and (shape==2 or not other), 'body joints and parts')
        result += struct.pack('<8H7f', j,other if shape==2 else 65535,
                              shape,zone,part,mask,flags&1,0,*geometry)
    result += gu[-44:]
    need(len(result)==1292 and result[-88:]==gu[-88:], 'body length')
    return bytes(result)

def energy(etd):
    """ETD has a pointer per tier, DTT has flattened weight/value pairs."""
    p = word(etd, 64)
    table, start = struct.unpack_from('<II', etd, p + 4)
    end = word(etd, word(etd, 104))
    need((p, table, start, end) == (568, 4404, 4452, 4612), 'energy offsets')
    result = bytearray(etd[p:p+2])
    for i in range(5):
        pos, regain = struct.unpack_from('<II', etd, table + 8*i)
        values = []
        while True:
            weight, = struct.unpack_from('<H', etd, pos)
            if weight == 0xffff:
                break
            amount, = struct.unpack_from('<H', etd, pos+2)
            need(0 < weight <= 100 and 0 < amount <= 2000, 'weighted stamina')
            values.extend((amount, weight))
            pos += 4
        need(sum(values[1::2]) == 100, 'stamina tier')
        result += struct.pack('<IH', len(values)+2, regain)
        result += struct.pack('<%dH' % len(values), *values) + b'\xff'*4
    result += struct.pack('<IH', 0, 65535)
    costs = etd[start:end]
    entries = list(struct.iter_unpack('<BBh', costs))
    # Keep the duplicate 7/62 in order. GU stops at the first match.
    need(entries[-1] == (255, 255, 255) and len(entries) == 40
         and all(g == 7 and k <= 220 and v in (-8, -15, -25) for g,k,v in entries[:-1])
         and [v for g,k,v in entries if k == 62] == [-8, -15], 'action costs')
    return result, costs

def tune(etd, gu):
    """Rebuild hitzones, perception, ranges, rage, stamina and status rows."""
    need(len(gu) == 1495 and gu[:4] == b'DTT\0' and len(etd) == 9486 and
         word(etd, 16) == 5100 and word(etd, 20) == 160 and
         word(etd, 28) == 244 and word(etd, 32) == 324, 'combat tables')
    out = bytearray(gu)
    out[56:60] = etd[16:20]
    out[60:142] = etd[160:242]
    # GU inserts a fallback byte before the first hitzone (not ETD alignment).
    need(out[142] == 255 and out[143:214] == etd[244:315] and
         out[215:303] == etd[316:404] and (out[214],etd[315]) == (20,19), 'hitzones')
    out[143:303] = etd[244:404]
    # One sight row. MH4G 0x8fe9f8 selects 28 bytes, GU 0x271144
    # selects 32. Keep GU's extra four bytes between type and ranges.
    pos = word(etd, 36)
    need(pos==404 and word(etd,pos)==word(out,303)==3 and word(out,307)==0
         and etd[pos+28:pos+30]==b'\xff\xff'
         and struct.unpack_from('<4f4H',etd,pos+4)==(100,5000,500,500,20025,8192,14564,8192)
         and struct.unpack_from('<4f4H',out,311)==(400,5000,1000,1000,20025,10923,14564,8192),
         'sight row')
    out[311:335] = etd[pos+4:pos+28]
    for ptr, dst, size in [(40,335,16), (56,467,56)]:
        pos = word(etd, ptr)
        need(out[dst:dst+size] == etd[pos:pos+size], 'range and rage')
        out[dst:dst+size] = etd[pos:pos+size]
    ranks, costs = energy(etd)
    need(len(ranks)==86 and len(costs)==160 and gu[925:929]==costs[-4:] and
         gu[14]*4==929-677 and gu[671:677]==ranks[-6:], 'stamina block')
    # The loader advances to status rows by this count, including the sentinel.
    # The action lookup separately stops on the sentinel's first 0xff byte.
    out[14] = len(costs)//4
    out[591:677] = ranks
    dst = 929
    for ptr,size in zip(range(68,104,4),(16,12,12,12,12,12,12,12,14)):
        pos = word(etd, ptr)
        need(pos==580+dst-929, 'status pointer')
        row = etd[pos:pos+size]
        # GU separates exhaust duration from this status row.
        if ptr == 84:
            row = row[:6]+gu[dst+6:dst+8]+row[8:]
        out[dst:dst+size] = row
        dst += size
    need(dst==1043 and out[1019:1029]==bytes([18,23,14,18,8,10,8,10,6,8]), 'capture tiers')
    # 4G 0x918948 and GU 0x2c07dc both select the fourth timer by
    # index 3. 4G has 2 bytes of padding per triad. GU stores 4 x 6.
    pointers = struct.unpack_from('<4I',etd,word(etd,104))
    timers = b''.join(etd[p:p+6] for p in pointers)
    need(pointers==(4612,4620,4628,4636) and timers[:18]==out[1043:1061]
         and timers[18:]==struct.pack('<3H',300,300,300) and out[1061:1067]==bytes(6),
         'restraint timers')
    out[1043:1067] = timers
    # The first matching motion interval wins, both ends inclusive.
    # Clip 788 uses 65, not template 57's 64, as the first upper bound.
    pos = word(etd,116)
    intervals = etd[pos:word(etd,120)]
    prior = bytearray(intervals)
    for offset in (32,52):
        need(word(intervals,offset)==0x42820000, 'motion 788 boundary')
        struct.pack_into('<f',prior,offset,64.)
    need(len(intervals)==8*24 and word(intervals,24)==788 and word(intervals,96)==791
         and word(intervals,168)==0xffffffff
         and out[1067:1259]==prior,
         'motion intervals')
    out[1067:1259] = intervals
    out[677:929] = costs
    status = 677+4*out[14]
    need(len(out)==1403 and out[status:status+16]==etd[580:596] and
         out[status+114:status+138]==timers and out[status+138:status+330]==intervals
         and out[status+330:]==gu[1259:], 'DTT suffix')
    return bytes(out)
