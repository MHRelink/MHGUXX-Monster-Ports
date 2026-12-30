"""Compile the action extension using the fresh local base stage."""
from pathlib import Path
import argparse,json,shutil,subprocess

from sources import PREFIX, MOD_ID, SPECIES, check
from iceborne import Model
from monster_ir import emit_ir
from species_pack import SpeciesAssets,MODEL
from quest import arc,member_list,write
import action_profile as actions
import thermal
import appearance
import build
VERSION="0.9"

RELATIVE=Path(f'romfs/nativeNX/arc/enemy/em{SPECIES:03}_00.arc')
MRL,TEX=0x2749C8A8,0x241F5DEB


def bake(run,ref):
    source=ref/'delivery/runtime_mods'/MOD_ID
    old=ref
    stage=run/'delivery/runtime_mods'/MOD_ID
    if ref!=run/'base':raise ValueError('Use the fresh base inside this run')
    common=[p.relative_to(source) for p in source.rglob('*') if p.is_file()]
    if not {RELATIVE,Path('content.json'),Path('mod.ini'),Path('fire/atlas0.rgba'),Path('fire/atlas1.rgba'),Path('audio/00.pcm')}.issubset(common):
        raise ValueError('Incomplete fresh baseline')
    for n in common:
        if (source/n).resolve()!=source/n or n.suffix.lower() not in ('.json','.ini','.arc','.ext','.gmd','.qdl','.rgba','.pcm','.tex'):
            raise ValueError('Unexpected base file: '+str(n))
    folder=ref/'ice'/PREFIX
    mod=folder/'mod'
    if folder.resolve()!=folder or ref==run:
        raise ValueError('Use a separate local decoded reference')
    if any((run/p).exists() for p in ('delivery','candidate','action-profile.json','gen/actions.inc')):
        raise FileExistsError('Use a fresh guem run')
    audio=json.loads((old/'audio-report.json').read_bytes())
    if (audio['requests'],audio['samples'],audio['timeline'])!=(123,267,2607):
        raise ValueError('Expected complete v0.9 audio routing')
    data=json.loads((source/'content.json').read_bytes())
    model=Model(mod/'em100_00.mod3')
    profile=json.loads((old/'profile.json').read_bytes())
    motion=json.loads((ref/'motions.json').read_bytes())
    controller=data['monsters'][0]['controller']
    if len(controller['moves'])!=174 or controller['attack_rows']!=49 or sum(len(x.get('hits',[])) for x in controller['moves'])!=199:
        raise ValueError('Unexpected base controller')
    code,report,rig=actions.compile_hits(folder,model,data,profile)
    if (report['dynamic'],report['native'])!=(183,26):raise ValueError('Unexpected contact counts')
    code+=actions.compile_layers(ref,rig,profile,motion)
    thermal_code,keys=thermal.material_keys(mod,motion)
    report['thermal']=keys
    code+=thermal_code
    graph=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode()
    if len(graph)>65536:
        raise ValueError('Extended manifest too long')
    print('Windows:',report['dynamic'],'dynamic,',report['native'],'native,',len(rig.parents),'joints',flush=True)
    materials=thermal.MATERIALS
    raw=appearance.model_coat(mod,model.parts(build.select),False)
    parts=thermal.throat_partitions(raw,mod)
    report['heat_triangles']=sum(len(p.faces) for p in parts if p.material==thermal.THROAT)
    geom=run/'encoded-action'
    emit_ir(run/'ir-action',rig,parts,{},materials,0xffffffff,{})
    writer=run/'writer-build/release/relink-monster-writer.exe'
    subprocess.run([writer,run/'ir-action',geom,'--geometry-only'],check=True)
    assets=SpeciesAssets(SPECIES,appearance.SUFFIXES+thermal.SLOTS)
    mrl=appearance.palette(assets.textures,heat_maps=thermal.DONORS)
    maps=thermal.heat_maps(mod,keys)
    replace={MODEL:(geom/'enemy.mod').read_bytes(),MRL:mrl}
    members=[]
    # This is a new private species ARC. Preserve the original motion bank,
    # HDE rows, breakable tail, quest rewards and audio pages from v0.9.
    for name,kind,payload in member_list(source/RELATIVE):
        if name==assets.model and kind in replace:
            if kind==MRL:
                members.extend((n,TEX,tex) for n,tex in zip(assets.textures[len(appearance.SUFFIXES):],maps,strict=True))
            payload=replace.pop(kind)
        members.append((name,kind,payload))
    if replace:
        raise ValueError('Missing body model / material list')
    blob=arc(members)
    report['arc_bytes']=len(blob)
    report['materials']=[m[0] for m in materials]
    ini=(source/'mod.ini').read_text('utf8')
    if ini.splitlines().count('version = 0.9')!=1:
        raise ValueError('v0.9 expected')
    for name in common:
        if Path(name)==RELATIVE:
            continue
        target=stage/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/name,target)
    write(stage/RELATIVE,blob)
    write(stage/'actions.json',graph)
    write(stage/'mod.ini',ini.encode())
    for name in ('profile.json','audio-report.json'):
        shutil.copyfile(old/name,run/name)
    for name in ('moves.inc','program.inc','values.inc','banks.inc','mixer.inc','flame.inc'):
        path=run/'gen'/name
        path.parent.mkdir(exist_ok=True)
        if path.exists():
            raise FileExistsError(path)
        shutil.copyfile(old/'gen'/name,path)
    write(run/'gen/actions.inc',code.encode())
    write(run/'action-profile.json',json.dumps(report,indent=2,ensure_ascii=False).encode())
    print('em180_00',len(blob),'bytes.',len(graph),'manifest bytes.',report['heat_triangles'],'throat triangles.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('run')
    parser.add_argument('decoded',type=Path)
    a=parser.parse_args()
    bake(check(a.run),a.decoded.resolve())
