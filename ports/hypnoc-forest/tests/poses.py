"""Read back every exported pose channel, including the known GU em074 conversion."""
from pathlib import Path
from struct import unpack_from
from math import isfinite
import json, sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pub
from inputs import arguments
from assets import Assets, u32
import motions

def read_rotation(word):
    parts=[]
    for shift in (42,28,14,0):
        v=(word>>shift)&0x3fff
        parts.append((v if v<8192 else v-16383)/4095.75)
    return tuple(parts)

def channels(raw,ofs,frames):
    table,num=unpack_from('<II',raw,ofs)
    values={}
    for entry in range(table,table+36*num,36):
        kind,usage,_,joint=unpack_from('<4B',raw,entry)
        size,data=unpack_from('<II',raw,entry+8)
        rest=unpack_from('<4f',raw,entry+16)
        if kind<3:
            pts=[rest]
        else:
            assert size==frames*8
            if kind==4:
                info=unpack_from('<8f',raw,u32(raw,entry+32))
                pts=[]
                for pos in range(data,data+size,8):
                    point=unpack_from('<3H',raw,pos)
                    pts.append(tuple(info[i+4]+info[i]*point[i]/65535 for i in range(3))+(0.,))
            else:
                assert kind==6 and usage==0
                pts=[read_rotation(unpack_from('<Q',raw,pos)[0]) for pos in range(data,data+size,8)]
        assert (joint,usage) not in values
        values[joint,usage]=pts
    return values

def run():
    paths = arguments(__doc__)
    assets = Assets(paths)
    records, _ = pub.catalog()
    monsters = {m['id']: m for m in json.loads((paths.mod/'content.json').read_bytes())['monsters']}
    assert set(monsters) == {b.species for b in pub.active_birds(records)}
    for b in pub.active_birds(records):
        _,skl,_,motion=assets.pack(b.source)
        joints=motions.skeleton(skl)
        # Check traversal order used by the original three FSKL motion layers.
        for first,count in ((0,32),(32,8),(40,5)):
            order=[];stack=[first]
            while stack:
                j=stack.pop()
                assert 0<=j<len(joints) and j not in order
                at=32+268*j
                child,sibling=unpack_from('<ii',skl,at+20)
                if sibling>=0:stack.append(sibling)
                if u32(skl,at+80)!=u32(skl,32+268*first+80):continue
                order.append(j)
                if child>=0:stack.append(child)
            assert order==list(range(first,first+count))
        bank=motions.directory(motion)
        arc=(paths.nx/f'arc/enemy/{b.tag}.arc').read_bytes()
        raw,=(fn() for name,kind,_,__,fn in assets.q.members(arc) if kind==0x76820d81)
        slots={v%200 for v in bank}
        # The original GU em074 rig omits three 9-track auxiliary clips.
        omitted={179,180,181} if b.source==74 else set()
        assert all(u32(bank[k],4)==9 for k in omitted)
        controller=monsters[b.species]['controller']
        assert not omitted.intersection(m['clip'] for m in controller['moves'])
        slots-=omitted
        assert slots=={s for s in range(200) if u32(raw,8+4*s)}
        samples=0;tracks=0
        peaks=[0.,0.,0.,0.,0.]
        for slot in sorted(slots):
            frames,expected=motions.bake(joints,motions.layers(bank,slot))
            ofs=u32(raw,8+slot*4)
            assert u32(raw,ofs+8)==frames,(b.tag,slot,frames)
            decoded=channels(raw,ofs,frames)
            assert {(bone,usage) for bone,usage,points in expected}==decoded.keys()
            for bone,usage,points in expected:
                output=decoded[bone,usage]
                if usage==4:
                    last=unpack_from('<3f',raw,ofs+16)
                    assert max(abs(a-b) for a,b in zip(last,points[-1]))<0.02
                tracks+=1
                for i in range(max(len(points),len(output))):
                    left=output[i%len(output)];right=points[i%len(points)]
                    diff=max(abs(a-b) for a,b in zip(left,right))
                    if usage==0:
                        diff=min(diff,max(abs(a+b) for a,b in zip(left,right)))
                        assert abs(sum(x*x for x in left)-1)<0.001
                    assert isfinite(diff) and diff<(.0003 if usage==0 else .15),(b.tag,slot,bone,usage,i,diff)
                    peaks[usage]=max(peaks[usage],diff)
                    samples+=1
        print(b.tag,len(slots),'clips,',tracks,'tracks,',samples,'samples, peak differences',peaks,flush=True)

if __name__=='__main__':run()
