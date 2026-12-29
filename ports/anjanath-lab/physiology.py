"""Data-driven Iceborne Anjanath -> GU body, sever selectors and attack rows."""
from sources import *
from species_pack import native_parameters
from combat import Volume, Attacks, body_file
from quest import GU, member_list
from iceborne import Contacts
from dataclasses import dataclass, asdict
import struct

# Solo MR 2 "Stick Your Nose Somewhere Else". See README for rank and source.
# World order is cut, blunt, shot, fire, water, thunder, ice, dragon, KO, exhaust.
WORLD = {
    'nose': (65,63,55,0,30,15,20,10,100,100),
    'head': (60,60,45,0,25,10,15,5,100,100),
    'neck': (30,30,10,0,20,5,15,5,0,100),
    'sail': (63,45,55,0,30,15,20,10,0,100),
    'body': (30,30,45,0,15,5,10,0,0,100),
    'leg': (21,21,15,0,15,5,10,0,0,100),
    'broken_leg': (45,45,50,0,15,5,10,0,0,100),
    'tail': (60,60,75,0,20,10,15,5,0,100),
}
ZONES=('head','neck','body','nose','leg','leg','tail','sail')
PART_SCALE=4.4
TARGET_HP=18239
CAPTURE_PERCENT=30
TRANQ_LIMIT=150
RIDING=(50,100,550)
# The compatibility quest reuses the GU arena. Calibrated against its actual
# boss roll, independently of status, part and attack scaling.
BASE_HP=24985
GU_PART_RATE=1.25
# The sever selector 1 is GU's cutting channel, 126 is independent part damage.
# Slots 4,5,6 are deliberately kept for left, right and tail.
PARTS = [(150,750,126,1),(350,0,0,2),(350,0,0,2),(350,0,0,2),
         (80,240,126,3),(80,240,126,3),(100,350,1,2),(350,0,0,2)]
# Collision bits mean disabled. 0x01 is GU's detached-tail flag.
BODY=[(1,0,0,0),(2,0,0,0),(0,1,1,0),(3,2,1,0),
      (5,4,4,0),(6,4,4,0),(7,5,5,0),(8,5,5,0),
      (4,6,6,0),(12,6,6,1),(9,3,0,2),(10,7,1,4),(11,7,1,4)]


def gu_zone(name):
    cut,blunt,shot,fire,water,thunder,ice,dragon,ko,ex=WORLD[name]
    return bytes([cut,blunt,shot,fire,water,ice,thunder,dragon,ko,ex])


def scaled_ailments():
    # MR 2★ solo. For poison/sleep/paralysis/blast the quest scales base and
    # later increases separately. Maximum scales with the number of steps.
    # The compatibility arena independently applies KO 1.2, fatigue 1.25
    # and mounting 1.2. Compensate those as well, within GU's integer rounding.
    def scaling(first,step,limit,base=1.30,rise=2.,native=1.):
        return (round(first*base/native),round(step*rise/native),
                round((first*base+(limit-first)*rise)/native))
    def repeat(timing,profile,*extra):
        a,b,c=profile
        return (a,600,5,timing,b,c,*extra)
    def immediate(profile,*extra):
        a,b,c=profile
        return (a,0,0,0,b,c,*extra)
    return {0:repeat(1200,scaling(150,100,550),16,60),
            1:repeat(2400,scaling(150,100,550)),
            2:repeat(600,scaling(180,130,570)),
            3:repeat(420,scaling(150,120,630,1.15,1.15,1.2)),
            4:repeat(0,scaling(225,75,900,1.5,1.5,1.25)),
            # 5 is the separate GU jump flinch meter. Only 6 feeds riding.
            5:immediate((50,120,1000)),
            6:immediate(scaling(*RIDING,1.,1.,1.2)),
            8:immediate(scaling(120,90,1920),100)}


def ride_windows(moves):
    # sub_2b1a2c reads a clip, [first,last], alert level and two rates
    # from each DTT row. Use GU's own warning and shake rates. The timing
    # comes from the longest authored hit window(s) of the *actual* clip.
    rows=[]
    for name,count in (("RUSH",1),("RIDE_BODY",2),("SIDE_L",1),("SIDE_R",1),("TAIL_DOWN",1)):
        node=moves[name]
        windows=sorted(set((h["start"],h["stop"]) for h in node["hits"]),
                       key=lambda x:(x[0]-x[1],x[0]))
        if len(windows)<count:raise ValueError("Incomplete riding attack "+name)
        last=0
        for start,stop in sorted(windows[:count]):
            warn=max(last,start-20)
            if start<=warn or start>=stop:raise ValueError("Cannot align riding telegraph "+name)
            rows.extend([(node["clip"],warn,start-1,1,10,20),(node["clip"],start,stop-1,2,10,40)])
            last=stop
    return rows


def parameters(moves=None):
    sys.path.insert(0,str(ROOT/"06_tools/mhgu_atlas"))
    from monster_tuning import _tune_layout
    # Keep a known GU large biped layout as the binary container. No donor
    # hitzone, sever selector, threshold or active ailment profile is inherited.
    params=native_parameters(43)
    data=bytearray(params[33])
    fields={k:(o,n)for k,o,n,_ in _tune_layout(data)}
    if data[8]!=2 or data[18]!=0 or fields['parts']!=(60,80):
        raise ValueError("Unsupported GU table layout")
    struct.pack_into('<i',data,56,BASE_HP)
    for i,(hp,cut,kind,color) in enumerate(PARTS):
        threshold=round(cut*PART_SCALE/GU_PART_RATE) if cut else -1
        struct.pack_into('<HHBBhBB',data,60+10*i,round(hp*PART_SCALE/GU_PART_RATE),
                         int(bool(cut)),kind,255 if cut else 0,threshold,color,0)
    o,n=fields["object_108"]
    data[o:o+n]=bytes((1,126))
    for alt in (0,1):
        o,n=fields[f"hit_{alt}"]
        data[o:o+n]=b''.join(gu_zone("broken_leg" if alt and name=="leg" else name) for name in ZONES)
    # Native timed ailment fields use GU's 60 unit clock.
    for i,values in scaled_ailments().items():
        o,n=fields[f"status_{i}"]
        if n!=2*len(values):raise ValueError("Ailment stride")
        struct.pack_into(f"<{len(values)}h",data,o,*values)
    # Capture has a distinct DTT layout. GU 0x281bb0 reads byte 1 of
    # the level-specific pair and compares current/max HP as floats.
    # Byte 0 remains GU's separate low-health warning. GU applies the
    # tranquilizer buildup and enforces actual pitfall/shock occupancy.
    o,n=fields['status_7']
    if n!=12:raise ValueError("Capture thresholds stride")
    struct.pack_into("<H",data,o,TRANQ_LIMIT)
    data[o+3:o+n:2]=bytes([CAPTURE_PERCENT])*5
    struct.pack_into("<3h",data,fields["flag_47"][0],1200,1200,1200)
    if moves:
        p,n=fields["count_15"]
        if n!=14*24:raise ValueError("Incompatible rider pressure rows")
        rows=ride_windows(moves)
        rows+=[(moves["RIDE_TIRED"]["clip"],0,-1,0,10,0),(0xffffffff,0,0,0,10,0)]
        if len(rows)*24!=n:raise ValueError("Rider pressure size")
        data[p:p+n]=b''.join(struct.pack("<Iffiii",*r)for r in rows)
    _tune_layout(data)
    params[33]=bytes(data)
    return params


def body(c, *, camera=False):
    entries=[(list(c.group(g)),z,p,gate)for g,z,p,gate in BODY]
    raw=body_file(entries)
    if camera:return raw
    # 0x29DC98 accepts an airborne attack only on the 0x200 / 0x400
    # selectors of the BDD entry. Keep the feet and severable tip out.
    # 0x29DBF8 alone produces jump flinch and cannot start a ride.
    raw=bytearray(raw)
    offset=16
    for (g,z,_,_), (volumes,*_) in zip(BODY,entries):
        for _ in volumes:
            if z in (0,1,2,3,7) or g==4:
                struct.pack_into('<H',raw,offset+10,0x600)
            offset+=44
    if offset!=len(raw)-44:raise ValueError("BDD body flags do not match geometry")
    # GU's root-relative trap sensor (native large ground species em043).
    # It is independent of weapon hurtboxes and must not move the camera.
    root=struct.pack('<8H7f',255,65535,0,0,0,0x12,0,0,160.,0.,0.,0.,0.,0.,0.)
    out=bytearray(raw[:-44]+root+raw[-44:])
    struct.pack_into('<I',out,8,(len(out)-60)//44)
    return bytes(out)


@dataclass(frozen=True)
class Attack:
    index:int
    knock:int
    power:int
    guard:int
    guard_type:int
    element:int
    elemental:int
    stun:int


def read_atk(path):
    b=path.read_bytes()
    p=b.index(b'\x01\x10\x09\x18ATK\0')+8
    version,count,mode=struct.unpack_from('<3I',b,p)
    if version!=111 or mode!=2 or count>256 or p+12+171*count>len(b):
        raise ValueError("Unexpected Iceborne attack table")
    rows=[]
    for i in range(count):
        at=p+12+171*i
        idx,k,_,_,power,_,_,guard,guard_type,ele,_,ed=struct.unpack_from('<4If2If3If',b,at)
        stun=struct.unpack_from('<f',b,at+72)[0]
        if idx!=i: raise ValueError("Non-contiguous ATK index")
        rows.append(Attack(idx,k,round(power),round(guard),guard_type,ele,round(ed),round(stun)))
    return rows


def volumes(c,group):
    for en,typ,r,_,_,_,a,b,*offsets in c.shapes[group]:
        if not en:
            continue
        if typ not in [0,1]:
            raise ValueError(f"unknown collider {group}")
        # A terrain-anchored landing quake is centered below root 0.
        if a<0:
            if group!=52:raise ValueError(f"unresolved anchor {group}")
            offsets[1]-=360
            a=0
        yield Volume(c.rig.by_id[a], c.rig.by_id[b] if typ else None,
                     r,tuple(offsets[:3]),tuple(offsets[3:]))


def effects(folder,m):
    out={}
    for idx in (6,7,8,9,10,11,17):
        p=folder/f"shell/em100_{idx:02}/collision/object.col"
        col=Contacts(p,m)
        atk=read_atk(p)[0]
        out[idx]=(col.shapes[0],atk)
    return out


# GU head 9 is a forward-facing joint. Shell axes use an auxiliary, animated
# emitter in the GU rig, so display and contact read *the same* transform.
EMITTER=123
ENDPOINT=124
ZERO=(0.,0.,0.)


def shell_geometry(index,shapes):
    if index in (9,10):
        yield Volume(9,None,shapes[0][2],ZERO,ZERO)
    elif index==6:
        yield Volume(EMITTER,None,shapes[0][2],ZERO,ZERO)
    elif index==17:
        yield Volume(ENDPOINT,None,shapes[0][2],ZERO,ZERO)
    else:
        length=shapes[-1][-1]
        if length!=3000 or index not in (7,8,11):
            raise ValueError(index)
        # World advances the points of its muzzle along the projectile axis.
        # GU HTS uses a fixed line of capsules between the same endpoints.
        for i,f in enumerate(shapes):
            z0=length*i/len(shapes)
            z1=length*(i+1)/len(shapes)
            yield Volume(EMITTER,EMITTER,f[2],(0.,0.,z0),(0.,0.,z1))


TIP_NODES={93,94,95,96,97,98,99,100,101,102,103,104,105,107,115,122}
SPECIAL={5:38,6:36,3:40}
REACTION={0:1,2:2,12:1,16:1,17:3,18:2,**SPECIAL}


class Table(Attacks):
    def __init__(self,folder,m,c):
        super().__init__()
        self.c=c
        self.source=read_atk(folder/'collision/em100.col')
        self.shells=effects(folder,m)
        self.index={}

    def row(self,nodes=(),shell=None):
        key=(tuple(nodes),shell)
        if key in self.index:return self.index[key]
        if shell is not None:
            shapes,atk=self.shells[shell]
            name=f"shell {shell:02}"
            geo=b''.join(v.attack()for v in shell_geometry(shell,shapes))
        else:
            vals=[self.c.by_node[i]for i in nodes]
            ids={row[2]for row in vals}
            if len(ids)!=1 or min(ids)<0:raise ValueError((nodes,ids))
            name=' + '.join(row[0]for row in vals)
            atk=self.source[vals[0][2]]
            geo=b''.join(v.attack(1 if node in TIP_NODES else 0)
                         for node,(_,g,_)in zip(nodes,vals)for v in volumes(self.c,g))
        if not geo or len(geo)%48 or len(self.rows)>=255:
            raise ValueError("Empty or oversized shape table")
        if geo not in self.geo:self.geo.append(geo)
        row=bytearray(32)
        # GU encodes element in the attack flags. Its Rathalos / Rathian
        # fire contacts use 05. The damage packet has one base power field.
        power=atk.power+atk.elemental
        if atk.element not in (0,1) or not 0<=power<256:raise ValueError(atk)
        struct.pack_into('<3H',row,0,0,2,power)
        row[6]=REACTION.get(atk.knock,2)
        row[8]=16 if atk.guard_type>0 or not power else 0
        row[11]=atk.guard
        row[12]=5 if atk.element==1 else 1
        row[25]=self.geo.index(geo)
        row[26]=2 if power else 0
        row[28]=6 if power else 9
        row[29]=atk.stun
        row[31]=0 if power<35 else 2 if power<55 else 4 if power<75 else 5
        i=len(self.rows)
        self.rows.append(row)
        self.index[key]=i
        self.metadata.append(dict(row=i,source=asdict(atk),name=name,shell=shell,nodes=nodes,
                                  power=power,response=row[6],geometry=row[25],volumes=len(geo)//48))
        return i
