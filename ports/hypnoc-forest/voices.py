"""Read the five in-game cues from each user's local mono 48 kHz FZ bank."""
from array import array
from hashlib import sha256
from struct import unpack_from
import json, os, shutil, subprocess, sys
from assets import u32
from birds import BIRDS, checked

BANKS = {
    74: ('em074.snp', 'd9bcf9ee100de5234c99e2602db0988aa0d4a4af06e75e183ff3ab907333e402', (2,13,14,19,10)),
    78: ('em078c.snp','6bf597d7123bb9159bac2b51d61ea283e0e3a9046ff2ab06657f3f25189c9a52',(3,14,15,20,11)),
    82: ('em082c.snp','2824056a5ed85c0996e92fa67456d1bdb96eb8d9a9e5880d06d44abddf829fd7',(3,14,15,20,11)),
}
CUES=('spawn','breath','strike','leap','slain')

def source(assets, bird):
    name,digest,indices=BANKS[bird.source]
    bank=checked(assets.paths.fz/'sound'/name,digest)
    assert bank[:4]==b'MOMO' and u32(bank,4)==2
    hdr,size,off,n=unpack_from('<4I',bank,8)
    header=assets.decode(bank[hdr:hdr+size])
    p=u32(header,28)
    assert header[p:p+4]==b'Vagi' and header[:4]==b'Head'
    slices=[]
    for i in indices:
        start,count,_,__,freq=unpack_from('<5I',header,p+16+i*20)
        assert freq>>16==48000 and start%2==0 and count>0
        slices.append((start,count))
    stream=bank[off:off+n]
    assert len(stream)==n and stream[:4]==b'OggS'
    return stream,slices

def packets(stream):
    # These banks contain a single logical stream. Granule positions only
    # apply to the last completed packet on each Ogg page.
    offset=seq=0
    buf=bytearray()
    while offset<len(stream):
        assert stream[offset:offset+5]==b'OggS\0' and u32(stream,offset+18)==seq
        flags=stream[offset+5]
        assert bool(flags&1)==bool(buf)
        granule=unpack_from('<q',stream,offset+6)[0]
        n=stream[offset+26]
        lengths=stream[offset+27:offset+27+n]
        last=max(i for i,l in enumerate(lengths) if l<255)
        offset+=27+n
        for j,length in enumerate(lengths):
            buf.extend(stream[offset:offset+length])
            offset+=length
            if length==255: continue
            yield bytes(buf),bool(flags&4 and j==last),granule if j==last else -1
            buf.clear()
        seq+=1
    assert not buf and offset==len(stream) and flags&4

def vorbis(stream):
    """Optional Linux decoder. libvorbis handles synthesis and the overlap window."""
    import ctypes as c
    class Packet(c.Structure):
        _fields_=[('data',c.c_char_p),('bytes',c.c_long),('bos',c.c_long),
                  ('eos',c.c_long),('granule',c.c_int64),('number',c.c_int64)]
    lib = c.CDLL('libvorbis.so.0')
    info,comment,dsp,block=[(c.c_uint64*512)() for _ in range(4)]
    lib.vorbis_info_init(info)
    lib.vorbis_comment_init(comment)
    decoded=array('f')
    initialized=False
    try:
        for i,(data,last,granule) in enumerate(packets(stream)):
            op=Packet(data,len(data),i==0,last,granule,i)
            if i<3:
                if i==0: assert data[:7]==b'\x01vorbis' and data[11]==1 and u32(data,12)==48000
                assert lib.vorbis_synthesis_headerin(info,comment,c.byref(op))==0
                continue
            if not initialized:
                assert lib.vorbis_synthesis_init(dsp,info)==0
                assert lib.vorbis_block_init(dsp,block)==0
                initialized=True
            assert lib.vorbis_synthesis(block,c.byref(op))==0
            assert lib.vorbis_synthesis_blockin(dsp,block)==0
            pcm=c.POINTER(c.POINTER(c.c_float))()
            count=lib.vorbis_synthesis_pcmout(dsp,c.byref(pcm))
            assert 0<=count<=4096
            if count:
                decoded.frombytes(c.string_at(pcm[0],count*4))
                assert lib.vorbis_synthesis_read(dsp,count)==0
        assert initialized and last and len(decoded)==granule
    finally:
        if initialized:
            lib.vorbis_block_clear(block)
            lib.vorbis_dsp_clear(dsp)
        lib.vorbis_comment_clear(comment)
        lib.vorbis_info_clear(info)
    return decoded

def decode(ogg,slices):
    ffmpeg = os.getenv('FFMPEG') or shutil.which('ffmpeg')
    if ffmpeg:
        raw=subprocess.check_output([ffmpeg,'-v','error','-i','pipe:0','-f','s16le','pipe:1'],input=ogg)
        return 'ffmpeg',[raw[p:p+n*2] for p,n in slices]
    data=vorbis(ogg)
    def convert(p,n):
        values=data[p//2:p//2+n]
        pcm=array('h',(max(-32768,min(32767,round(x*32768))) for x in values))
        if sys.byteorder!='little': pcm.byteswap()
        return pcm.tobytes()
    return 'libvorbis',[convert(p,n) for p,n in slices]

def generate(assets):
    samples=bytearray()
    offsets={}
    sounds=[]
    audit=[]
    for bird in BIRDS:
        name,digest,indices=BANKS[bird.source]
        stream,slices=source(assets, bird)
        backend,clips=decode(stream,slices)
        row=[]
        cues=[]
        for cue,i,(src,n),pcm in zip(CUES,indices,slices,clips,strict=True):
            assert len(pcm)==n*2 and any(pcm)
            # Both subspecies use several byte-identical cues. Share only
            # after decoding and comparing the complete PCM slice.
            if pcm not in offsets:
                offsets[pcm]=len(samples)//2
                samples.extend(pcm)
            first=offsets[pcm]
            row.append([first,n])
            cues.append(dict(cue=cue,index=i,source_bytes=src,first=first,count=n,sha256=sha256(pcm).hexdigest()))
        sounds.append(row)
        audit.append(dict(source=name,digest=digest,backend=backend,form=bird.species,cues=cues))
    assert 0<len(samples)<8*1024**2 and len(sounds)==3
    (assets.paths.mod/'voice.pcm').write_bytes(samples)
    (assets.paths.out/'voice-source.json').write_bytes(json.dumps(audit,indent=2).encode())
    print(f'Voices: {len(samples)//2} mono samples, {len(offsets)} distinct cues from three banks')
    return sounds,len(samples)//2
