"""MH4G em080 combat tuning. Only modify the species-local GU DTT."""
import struct


def energy_ranks(etd):
    """Replace CTR pointers with the GU sequence of length-prefixed rows."""
    start, = struct.unpack_from('<I', etd, 64)
    ranks, = struct.unpack_from('<I', etd, start+4)
    result = bytearray()
    for index in range(5):
        addr, recovery = struct.unpack_from('<II', etd, ranks+8*index)
        values = [recovery]
        while True:
            weight, = struct.unpack_from('<H', etd, addr)
            if weight == 65535:
                break
            amount, = struct.unpack_from('<H', etd, addr+2)
            assert 0 < weight <= 100 and amount > 0
            values.extend((amount, weight))
            addr += 4
        assert sum(values[2::2]) == 100
        values.extend((65535, 65535))
        result.extend(struct.pack('<I%dH' % len(values), len(values)-1, *values))
    return bytes(result)

def tune(gu,rare,normal):
    def at(data,p):
        return struct.unpack_from('<I',data,p)[0]
    def block(v,p,n):
        start=at(v,p)
        assert start and start+n<=len(v)
        return v[start:start+n]
    b=bytearray(gu)
    # Shared range breaks (4G ETD +40). Keep GU's other distance banks.
    assert block(normal,40,16)==gu[366:382]
    b[366:382]=block(rare,40,16)
    # Normal anger table: s16 threshold & timer, three floats, ten HP bands.
    # GU adds another seventeen floats for variant 4. Keep those intact.
    org=block(normal,56,56)
    assert org[:4]==gu[410:414] and org[8:]==gu[418:466]
    rage=block(rare,56,56)
    assert rage==struct.pack('<hh13f',800,18000,1.2,1.1,1.,0.,5.,*([100.]*8))
    b[410:466]=rage
    # Stamina. GU 2B96B8 picks the weighted start value, 282CF4 reads
    # the separate recovery value. Both select the rank in state +39F.
    energy=at(rare,64)
    assert gu[534:536]==block(normal,64,2)
    assert gu[624:924]==rare[at(rare,energy+8):at(rare,energy+8)+300]
    b[534:536]=rare[energy:energy+2]
    # Poison, sleep, paralysis, KO, exhaust, aerial stagger, mounting,
    # capture and blast. Preserve GU's zero in the exhaust duration field.
    assert gu[924:976]==normal[608:660] and gu[1024:1038]==normal[708:722]
    pos=924
    for ptr,size in zip(range(68,104,4),(16,12,12,12,12,12,12,12,14)):
        row=block(rare,ptr,size)
        if ptr==84:row=row[:6]+gu[pos+6:pos+8]+row[8:]
        b[pos:pos+size]=row
        pos+=size
    assert pos==1038 and len(b)==len(gu)
    # The GU loader consumes these records sequentially. Do this last so the
    # different table lengths don't move later offsets during conversion.
    assert gu[536:624] == energy_ranks(normal) + struct.pack('<IH', 0, 65535)
    ranks = energy_ranks(rare)
    assert len(ranks) == 74
    b[536:618] = ranks
    assert b[616:916] == gu[624:924]
    # em080 has a separate Gekkou table at ETD +136. GU's optional
    # rEnemyDtTune +DC is gated by a zero header flag (2586FC); its 128
    # bytes precede the five trailing scalars. Keep GU's 17 extra floats
    # at neutral values, then the two signed interval fields (2C8EE4).
    assert at(normal, 136) == 0 and gu[52] == 1
    second = block(rare, 136, 60)
    assert second == struct.pack('<hh13fhh',400,9000,1.4,1.3,.9,
                                 1,1,1.5,1.5,1.5,2,2,2.5,2.5,3,600,0)
    assert gu[466:534] == struct.pack('<17f', *([1.]*17))
    b[52] = 0
    b[-20:-20] = second[:56]+gu[466:534]+second[56:]
    assert b[-20:] == gu[-20:]
    return bytes(b)
