"""Bake em100 EFX/UVS emitters and a local GU-compatible flame atlas."""
from sources import *
from ice_inputs import FIRE_ASSETS
import numpy as np
from iceborne import texture
from PIL import Image
import struct
from efx_format.efxfile import EFXFile
from efx_format.uvs import UVSFile

# Atlas rectangles. Keep the important two flame sequences at 128px/frame.
SHEETS={0:(0,0,1024),1:(1024,0,1024),2:(0,1024,512),3:(512,1024,512),
        4:(1024,1024,512),6:(1536,1024,512),7:(0,1536,512),9:(512,1536,512)}
W,H=2048,2048


def blend(raw,smoke):
    # RGBFire stores channel masks, not a color sprite. Bake the heat ramp
    # into straight alpha for GU. Source UV and lifetime are evaluated in game.
    ar=np.asarray(raw,dtype='f')/255.
    r,g,b,a=ar.transpose(2,0,1)
    if smoke:
        light=np.clip(.44*r+.16*g+.19*b,0,1)
        out=(.38+light,.32+.92*light,.29+.89*light,np.clip(a*1.15,0,1))
    else:
        heat=np.clip(.97*g+.17*r+.25*b,0,1)
        glow=np.maximum(.12*r,np.sqrt(heat))
        alpha=np.clip((a*.67+heat*1.15)*glow*2.05,0,1)
        out=(np.clip(.68+heat*1.9,0,1),.078+.91*heat**.87,.018+.77*heat**3.6,alpha)
    return (np.clip(np.stack(out,axis=-1),0,1)*255+.5).astype('u1')


def bake(run,dest='candidate'):
    root=run/'ice'
    d=root/'vfx/efx/em/em100'
    fire=UVSFile.parse((root/'vfx/uvs/cm/cm_fire_901.uvs').read_bytes())
    smoke=UVSFile.parse((root/'vfx/uvs/cm/cm_smoke_900.uvs').read_bytes())
    atlas=np.zeros((H,W,4),'u1')
    groups={}
    tiles=[]
    for i,(x,y,w)in SHEETS.items():
        u=smoke if i==9 else fire
        g=u.groups[i if i!=9 else 3]
        path=u.strings[g.path_indices[0]].path.replace("\\","/").lower()+".tex"
        if path not in FIRE_ASSETS:raise ValueError(path)
        raw=texture(root/path,(w,w))
        atlas[y:y+w,x:x+w,:]=blend(raw,i==9)
        groups[i]=(len(tiles),len(g.frames))
        for f in g.frames:
            x0,y0=f.uv0;x1,y1=f.uv1
            tiles.append(((x+x0*w+1)/W,(y+y0*w+1)/H,((x1-x0)*w-2)/W,((y1-y0)*w-2)/H))
    def num(x):return f'{x:.6f}f'if type(x) is float else str(x)
    code='static const Rect flame_tiles[]={\n'+''.join('{'+','.join(map(num,t))+'},\n'for t in tiles)+'};\n'
    code+='static const Flip flames[10]={'+','.join(f'[{k}]={{{i},{n}}}' for k,(i,n) in groups.items())+'};\n'
    emitters=[]
    trace=[]
    for bank in (0,200):
        f=EFXFile.parse((d/f'em100_{bank:03d}.efx').read_bytes())
        if f.main_opaque:raise ValueError(bank)
        for idx,block in enumerate(f.main):
            name=f.labels[idx+len(f.play)]
            if name not in ('fire0','fire1','fire2','fire3','smk10','smk2','smk1'):continue
            a={b.name:b.decode()for b in block.attr_blocks}
            s=a['SPAWN'];l=a['LIFE'];b=a['BILLBOARD3D'];uv=a['UVSEQUENCE']
            sh=a['EMITTERSHAPE3D'];v=a['VELOCITY3D'];scale=a['SCALEANIM']
            sheet=uv['sequenceNo']
            if name.startswith('smk'):
                if sheet!=3:continue
                sheet=9
            if sheet not in groups:raise ValueError((name,'UVS group',sheet))
            fields=[bank,sheet,s['maxParticles'],s['spawnNum'],s['intervalFrame'],s['spawnFrame'],
                    s['emitterDelayFrame'],l['fadeInDuration'],l['duration'],l['fadeOutDuration'],
                    uv['patternNo'],uv['patternNoJitter'],uv['playSpeed'],
                    *sh['rangeXYZ'][:4],v['speed'],v['speedJitter'],v['speedCoef'],
                    v['offsetY'],b['width'],b['height'],b['scale'],b['scaleJitter'],
                    b['rotation'],b['rotationJitter'],scale['initialScaleSpeed'],
                    scale['initialScaleSpeedJitter'],scale['initialScaleAccel']]
            emitters.append(fields)
            trace.append(dict(bank=bank,emitter=name,parameters=fields))
    code+='static const FireEmitter jets[]={\n'+''.join('{'+','.join(map(num,t))+'},\n'for t in emitters)+'};\n'
    write(run/'gen/flame.inc',code.encode())
    write(run/'efx-report.json',json.dumps(trace,indent=1).encode())
    out=run/dest/"runtime_mods/anjanath-lab/fire"
    for i,area in enumerate(np.split(atlas,2)):
        write(out/f"atlas{i}.rgba",area.tobytes())
    print(f"{len(tiles)} UV frames, {len(emitters)} source emitters, {W} x {H}")
    for t in trace:
        print(t["bank"],t["emitter"],t["parameters"][:10])


if __name__=="__main__":
    bake(Path(sys.argv[1]),'delivery'if '--release'in sys.argv else 'candidate')
