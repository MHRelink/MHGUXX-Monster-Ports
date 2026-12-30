"""Join Iceborne's TIML, EPV3, EPVSP and WWCOL battle cues.
The Arena uses one dry ground profile. Room sends are resolved by sound_routing per leaf.
"""
from collections import defaultdict
import struct

from epv_format.epv import EPVFile

# Shell IDs are local em100 IDs. The two regular jets use the same WW
# action for the stream and have separate stop events. Both GU shells have
# a 3000-unit ray. Keep a source near the mouth as its centre swings out
# of earshot. Sharing the 4505 emitter is a GU adaptation.
JETS={7:(4501,4505),8:(4601,4505)}
JET_STOP={4501:4502,4505:4506,4601:4602}

def source_contact(heights,first,last,limit,request,*,wall=False):
    """Sample the actual em100 rig, before GU blending, on the authored interval."""
    # In 5.5 and 5.6 the wall recoil is already lifting the torso/tail at
    # the first enabled sample. The swept joint still intersects the limit
    # on that sample. Do not move the wall sound to the next landing.
    if wall and 0<first<len(heights) and heights[first-1]<=limit<heights[first]:
        return first
    for i in range(first,min(last+1,len(heights))):
        if heights[i]<=limit:return i
    # A changed clip, probe or skeleton needs a new mapping. Never turn an
    # unconfirmed collision into a generic sound at the end of the window.
    raise ValueError(('No source contact',request,first,last,limit))

def surface(run):
    result={}
    for suffix,slot in [('',0),('_effect',1),('_wall',0)]:
        data=(run/f'ice/sound/em/wwsw/attribute_type_em{suffix}.wwsw').read_bytes()
        magic,ver,count,_,_,_,group=struct.unpack_from('<4s6I',data)
        if magic!=b'WWSW' or ver!=3 or len(data)!=28+count*8:raise ValueError('WWSW switch table')
        mapping=dict(struct.iter_unpack('<iI',data[28:]))
        result[group]=mapping[slot]
    return result

class Markers:
    def __init__(self,run):
        home=run/'ice/em/em100/00'
        ep=EPVFile.parse((home/'epv/em100_00.epv3').read_bytes())
        sound=(home/'sound/em100_00.epvsp').read_bytes()
        start=sound.index(0,16)+1
        if sound[4:12]!=b'ESP\0\x08\0\0\0' or len(sound)-start-8!=20*struct.unpack_from('<I',sound,start)[0]:
            raise ValueError('expected ESP8')
        lookup={(group,row):r for _,r,_,group,row in struct.iter_unpack('<5i',sound[start+4:-4]) if r>0}
        self.fx=defaultdict(list)
        for t in ep.trails:
            g=ep.groups[t.blockID]
            cue=lookup.get((g.groupID,t.recordID))
            if not cue or not t.trailID:continue
            effect=g.records[t.recordID]
            self.fx[t.trailID].append((cue,effect.boneID,tuple(effect.position)))
        # The shell controller supplies the world-space position for the
        # two fire emitters without a motion trail (2008/0 and 1501/0).
        self.fire={11:lookup[2008,0],17:lookup[1501,0]}
        self.breakage=[lookup[2007,i]for i in (2,0,1)]
        b=(run/'ice/sound/em/wwcol/em100_00.wwcol').read_bytes()
        magic,ver,count,_=struct.unpack_from('<4s3I',b)
        if magic!=b'WCOL' or ver!=5 or len(b)!=16+count*40:raise ValueError('expected WCOL5')
        # Collision cues point at WWCOL rows by WWEV +16. E.g. 81 and 82
        # deliberately share the foot probes of requests 51 and 52.
        from audio_bank import event_records
        probes={probe:(int(height),bone) for probe,kind,_,_,_,speed,height,floor,bone,_ in
                struct.iter_unpack('<5i3fii',b[16:]) if kind in (0,1)}
        records=event_records(run)
        self.ground={r:probes[col] for r,(_,_,col,_) in records.items() if col in probes}
        # Probe and emitter are distinct. 501 tests joint 203 but plays
        # from joint 2. Do not spend a live GU emitter slot on the probe.
        self.origins={r:bone for r,(_,bone,_,_) in records.items()}
    def resolve(self,clip,lifetimes):
        for index,(at,r,group,bit,on) in enumerate(clip['audio']):
            if not on or r<=0:continue
            end=height=0
            bone=-1
            if group.startswith('Collision'):
                if r not in self.ground:raise ValueError(('Unknown WWCOL request',r))
                end=next((t for t,_,tag,b,on2 in clip['audio'][index+1:]
                          if group==tag and bit==b and not on2),at+5)
                height,bone=self.ground[r]
            yield at,r,end,height,bone,(0,0,0)
        for at,t in clip['fx']:
            for r,bone,offset in self.fx.get(t,()):
                # EPVSP -1 denotes the current effect origin. 5008 is the
                # extra muzzle burst. Use the mouth even when the jet sweeps.
                yield at,r,0,0,3 if t==5008 and bone<0 else bone,offset
        for at,sh in clip['shell']:
            if sh in JETS:
                for req in JETS[sh]:
                    yield at,req,min(at+lifetimes[sh],clip['frames']),0,400,(0,0,0)
            if sh in self.fire:
                yield at,self.fire[sh],0,0,400 if sh==11 else 401,(0,0,0)
