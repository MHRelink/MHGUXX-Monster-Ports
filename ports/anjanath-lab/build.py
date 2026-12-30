"""Build the single two-platform private Anjanath runtime mod. No install or publish."""
from sources import *
import argparse
import struct
import subprocess
from shutil import copyfile
from quest import GU, member_list, arc
from species_pack import SpeciesAssets, MODEL
from iceborne import Model
from timeline import analyze, read_inputs
from physiology import Table, body, parameters, PARTS, WORLD, TARGET_HP, PART_SCALE
from moves import compile_moves, add_joints, SOURCES
from monster_ir import emit_ir
from compiler import Compiler
import appearance
from appearance import MATERIALS
import materials
import quest_icon
import challenge

ASSETS=SpeciesAssets(SPECIES,appearance.SUFFIXES)
# Source group -> compact GU draw group (0 is shared).
DRAWS={0:0,1:0,2:1,3:2,4:3,5:4,90:5,95:6,100:7,101:16,102:17,
       105:8,106:9,107:10,200:11,203:12,205:13,206:14,207:15}


def select(i,g,m,lod):
    if lod==1 and m==0:return 5,0
    if lod==1 and m==1:return 1,0
    if m==2 and lod==1:
        # The original mouth, membrane and claw meshes share the body atlas.
        # They need different specular powers in GU, even after a part breaks.
        if i==8 and g==0:return 6,0
        if g in (106,107,206,207):return 7,DRAWS[g]
        return (4 if g==2 else 0),DRAWS[g]
    if m==3 and lod==1:
        return 2,DRAWS[g]
    if lod==1 and m==4:return 3,DRAWS[g]


def tail_select(i,g,m,lod):
    if lod==1 and m==0:return 0,0
    if lod==1 and m==1:return 3,0
    if lod==1 and m==2:return 2,0


def convert(run,folder,model,rig,clips):
    writer=run.parent/"writer-build/release/relink-monster-writer.exe"
    tail=Model(folder/"mod/em100_00_tail.mod3")
    for tag,skel,parts,banks in [("",rig,model.parts(select),{0:clips} if clips is not None else {}),("-tail",tail.rig,tail.parts(tail_select),{})]:
        if set(p.group for p in parts)!=set(range(1 if tag else 18)):
            raise ValueError("Invalid draw group mapping")
        inp,out=run/("ir"+tag),run/("encoded"+tag)
        parts=appearance.model_coat(folder/"mod",parts,bool(tag))
        emit_ir(inp,skel,parts,{},MATERIALS,0xffffffff,banks)
        subprocess.run([writer,inp,out,"--geometry-only"],check=True)
    appearance.make(folder,run,ASSETS)


def rider_camera(blob):
    """Retain the biped camera curve but frame a high-backed animal."""
    raw=bytearray(blob)
    def u32(at): return struct.unpack_from('<I',raw,at)[0]
    def adapt(at,scale,bias):
        xyz=struct.unpack_from("<3f",raw,at)
        struct.pack_into("<3f",raw,at,*(x*s+b for x,s,b in zip(xyz,scale,bias)))
    slot=u32(8)
    if (slot!=1032 or u32(slot+32)!=159 or u32(slot+160)!=0x41f00000 or
        u32(slot+76)!=2928 or u32(slot+112)!=2960):
        raise ValueError("Unexpected GU rider camera version")
    # LCM v5, slot 0 selected by the original 10:161 and 1:16 event.
    # Both type 4 curves store unquantized initials and a scale/bias pair.
    # Raise the eye above the fins, keep the target by the seat, allow room
    # in the frame for the upstroke. Do not change the other camera slots.
    for offset,scale,bias in ((44,(1.25,1.,1.25),(0.,420.,0.)),
                              (80,(.30,.23,.30),(0.,465.,0.))):
        p=slot+offset
        if u32(p)!=260:raise ValueError("Unsupported position track")
        affine=u32(p+32)
        adapt(p+16,scale,bias)
        adapt(affine,scale,(0.,0.,0.))
        adapt(affine+16,scale,bias)
    struct.pack_into('<f',raw,slot+160,42.)
    return bytes(raw)


def archive(run,ctl,rig,c,attacks):
    tail_key=ASSETS.model+"_tail"
    lots=materials.carve()
    extra={1:(tail_key,MODEL,(run/"encoded-tail/enemy.mod").read_bytes())}
    # Use the local GU biped camera for the native boarding/minigame events.
    # The unbound LCM path leaves the point of interest at the boarding site.
    cam=[b for key,k,b in member_list(GU/"arc/enemy/em043_00.arc")
         if k==0x39C52040 and key.endswith(r"\em043_00_cam")]
    if len(cam)!=1 or not cam[0].startswith(b"LCM\x00\x05\x00"):
        raise ValueError("Missing GU 1.4.0 rider camera")
    extra[11]=(rf"{ASSETS.prefix}\mot\{ASSETS.stem}_cam",0x39C52040,rider_camera(cam[0]))
    for rank in range(5):
        extra[46+rank]=(f"enemy\\hagi\\hagi_s{rank}_{ASSETS.stem}",0x33a84e14,lots)
    monster,payload=ASSETS.encode(run/"encoded",name="Anjanath",controller=ctl,joints=len(rig.parents),
                  body=body(c),camera_body=body(c,camera=True),attacks=attacks,
                  parameters=parameters(dict(zip(SOURCES,ctl["moves"],strict=True))),extra=extra,
                  auxiliary_materials={1:(run/"encoded-tail/enemy.mrl").read_bytes()},
                  names=["アンジャナフ"]+[None]*6+["蠻顎龍","蛮颚龙"])
    # An rModel and the rMaterialList it resolves share an extensionless name.
    # Keep the independent tail MRL in the same private ARC as the main MRL.
    return monster,payload


def build(run,dest,trace=False,bake=True,pack=True):
    folder=extract(run)
    if not (run/"motions.json").is_file():analyze(folder,run)
    from sample import prepare
    need=sorted({k for row in SOURCES.values()for k in row.split('+')}|{'6.1','6.2','6.3','6.21','6.22','6.23','6.24'})
    if any(not (run/'baked'/k).exists()for k in need):prepare(run,need)
    model,mt,c=read_inputs(folder)
    if model.mat_names[2:5]!=["Ch_EM100_Mt__body","Ch_EM100_Mt__10","Ch_EM100_Mt__damage"]:
        raise ValueError("Unexpected source material palette")
    rig=add_joints(model.rig)
    import stats
    rules=stats.emit(folder,run)
    prog=Compiler(folder).compile().emit(run/"gen")
    attacks=Table(folder,model,c)
    ctl,clips,evidence=compile_moves(run,rig,attacks,bake,trace,mt,rules)
    ctl["rewards"]=materials.bonuses()
    if bake:convert(run,folder,model,rig,clips)
    mod=run/dest/"runtime_mods"/MOD_ID
    rom=mod/"romfs/nativeNX"
    if pack:
        quest=challenge.build(rom)
        monster,payload=archive(run,ctl,rig,c,attacks)
        write(rom/ASSETS.relative,payload)
    else:
        batch=json.loads((mod/"content.json").read_bytes())
        quest=batch['quests'][0]
        monster=batch['monsters'][0]
        monster['controller']=ctl
    quest_icon.attach(run/"ice",rom,monster,quest)
    batch=dict(monsters=[monster],quests=[quest],items=materials.items())
    content=json.dumps(batch,separators=(',',':'),ensure_ascii=False).encode()
    if len(content)>65536:raise ValueError("Oversize content")
    write(mod/"content.json",content)
    VERSION = "0.9"
    write(mod/"mod.ini",(f"[mod]\nid = anjanath-lab\nname = Anjanath - Iceborne (private)\nversion = {VERSION}\napi = 1\ngame = 1.4.0\n"
                         "kind = native\nnative = anjanath.dll\nnative_windows_x86_64 = anjanath.dll\n"
                         "native_android_aarch64 = libanjanath.so\n").encode())
    evidence.update(think=prog,world_zones=WORLD,parts=PARTS,part_rate=PART_SCALE,hp=TARGET_HP,
                    joints=len(rig.parents),draws=DRAWS,body_count=(len(body(c))-60)//44)
    write(run/"profile.json",json.dumps(evidence,ensure_ascii=False,indent=1).encode())
    print(f"{len(SOURCES)} moves, {len(attacks.rows)} HDE attacks, {len(evidence['audio'])} audio keys, {len(content)} bytes JSON",flush=True)
    return mod


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("run",type=Path)
    p.add_argument("--reuse",action="store_true")
    p.add_argument("--graph",action="store_true")
    p.add_argument("--release",action="store_true")
    a=p.parse_args()
    run=check(a.run)
    build(run,"delivery" if a.release else "candidate",not a.release,not (a.reuse or a.graph),not a.graph)
