"""Private em100/00 model palette. Keep source mipmaps, alpha and tangent-space detail."""
from quest import GU, member_list, write
from pathlib import Path
import json
import struct
import zlib
import numpy as np
import coat
from PIL import Image
import texture_blocks as tw

SUFFIXES=("bm","eye","fur","damage","nm","eye_nm","fur_nm","damage_nm",
          "sp","eye_sp","fur_sp","damage_sp","nap","nap_nm")
MATERIALS=[("Body",0,False),("Eye",1,False),("Fur",2,True),("Break",3,True),
           ("Sail",0,False),("Cornea",1,False),("Mouth",0,False),("Claw",0,False)]
FIRST_COAT=len(MATERIALS)
MATERIALS.extend((f"Nap{i}",12,True) for i in range(len(coat.LAYERS)))
SOURCE=("bml","eye_bm","fur_bm","damage_bm","nm","eye_nm","fur_nm","damage_nm",
        "rmt","eye_rmt","fur_rmt","damage_rmt")
# DXGI BC1, BC7, BC5. Keep the compressed source blocks where the GPU
# format matches. Native NX BC7 is not portable across the two hosts.
FORMATS=(0x13,0x13,0x17,0x17,0x1f,0x1f,0x1f,0x1f,0x19,0x19,0x19,0x19)


def mip_data(data):
    w,h,layers,fmt=struct.unpack_from("<4I",data,24)
    start=struct.unpack_from("<Q",data,184)[0]
    count,rem=divmod(start-184,8)
    if (data[:4]!=b"TEX\0" or layers!=1 or rem or count!=max(w,h).bit_length()
        or fmt not in (22,23,26,30,31) or w>4096 or h>4096):
        raise ValueError(f"Unexpected Iceborne TEX {w}x{h} {layers=} {fmt=} {count=}")
    offsets=struct.unpack_from(f"<{count}Q",data,184)+(len(data),)
    for a,b in zip(offsets,offsets[1:]):
        stride=8 if fmt in (22,23) else 16
        if b-a!=((w+3)//4)*((h+3)//4)*stride:
            raise ValueError(f"Incomplete {fmt=} mip {w}x{h}")
        yield w,h,fmt,data[a:b]
        w,h=max(1,w//2),max(1,h//2)


def image_mip(mod,src,level):
    w,h,fmt,pixels=list(mip_data((mod/f"em100_00_{src}.tex").read_bytes()))[level]
    return np.asarray(Image.frombytes("RGBA",(w,h),pixels,"bcn",1 if fmt in (22,23) else 7))


def model_coat(mod,parts,tail):
    return coat.append_shells(parts,image_mip(mod,'fm',0),FIRST_COAT,tail)


# GU consumes a diffuse multiplier, a floor for the Fresnel response,
# a direct-light specular RGB/power, and a *diffuse* fill (multiplied by BM).
# Each entry is local to this species. No change to environment or player.
# Iceborne's separate lobes are approximated with per-draw exponents.
LIGHTS={
    'Body':  ((1.,.988,.986),.235,(.47,.424,.414,29.),(.058,.044,.044)),
    'Mouth': ((1.,.985,.99), .38, (.72,.685,.67,62.), (.061,.037,.034)),
    'Claw':  ((.99,.99,1.),  .39, (.61,.58,.53,43.),  (.037,.035,.033)),
    'Sail':  ((1.,.97,.96),  .19, (.38,.35,.35,19.),  (.145,.078,.054)),
    'Eye':   ((1.,.985,.96), .16, (.29,.27,.26,37.),  (.31,.233,.15)),
    'Fur':   ((.99,1.,1.),  .145, (.42,.41,.455,19.),(.054,.054,.064)),
    'Break': ((1.,.99,.98),  .29, (.48,.425,.418,30.),(.079,.049,.037)),
    'Nap':   ((.97,.985,1.), .13, (.33,.314,.36,11.), (.04,.038,.049)),
}


def apply_light(block,offset,name):
    mult,edge,lobe,fill=LIGHTS['Nap' if name.startswith('Nap') else name]
    struct.pack_into('<3f',block,offset+4,*mult)
    struct.pack_into('<f',block,offset+160,edge)
    struct.pack_into('<4f',block,offset+176,*lobe)
    struct.pack_into('<3f',block,offset+192,*fill)


def iris(rgba,mask,sphere):
    """Use the authored pupil cutout and the eye's radial FakeEye input.
    Keep specular motion on the separate lens, never paint a fixed glint.
    """
    if rgba.shape!=mask.shape or sphere.shape!=mask.shape:
        raise ValueError('Expected matching FakeEye mipmaps')
    aperture=mask[...,0:1].astype('f4')/255.
    radial=sphere[...,0:1].astype('f4')/255.
    warm=np.array((1.,38.80176/50.,27.36525/50.),dtype='f4')
    rgb=rgba[...,:3].astype('f4')*(.93+.12*radial)*(.55+.45*aperture)
    rgb+=warm*aperture*radial**1.35*22.
    result=rgba.copy()
    result[...,:3]=np.clip(np.rint(rgb),0,255)
    return result


def specular(rgba,slot):
    """Map Iceborne roughness to GU's single specular intensity channel.
    Do not interpret the translucency or AO channels as reflectivity.
    """
    r=rgba[:,:,0].astype("f4")/255.
    # A smooth, bounded response prevents clipping the wet jaws and the
    # sunward side of the legs. Rough fibres keep a soft grazing lobe.
    low,span,power=((5,157,2.02),(19,82,2.),(28,88,1.5),(7,118,1.8))[slot-8]
    return np.rint(low+span*np.power(1-r,power)).astype("u1")


def scaled(field,shape):
    """Resample individual linear channels, without any colour transform."""
    w,h=shape
    return np.stack([np.asarray(Image.fromarray(np.ascontiguousarray(t,dtype='f4')).resize(
                       (w,h),Image.Resampling.BILINEAR))
                     for t in field.transpose(2,0,1)],axis=2)


def skin_relief(mod,level,pixels,w,h):
    """Fold the paired AddNormal fields into the base BC5 only under CMM.

    The top two tiles are live. The lower half is unused data, not normals.
    GU does not drive these two wrinkle fields independently. Use a light
    neutral blend of both under the four authored region masks. Keep original
    compressed blocks everywhere else and leave small/distant mips alone.
    """
    source=np.frombuffer(pixels,'u1').reshape(h//4,w//4,16)
    aw,ah,fmt,data=list(mip_data((mod/'em100_00_add_nm.tex').read_bytes()))[level]
    if fmt!=26 or (aw*2,ah*2)!=(w,h):raise ValueError('Unexpected AddNormal tiles')
    atlas=np.asarray(Image.frombytes('RGB',(aw,ah),data,'bcn',5))[:ah//2,:,:2].astype('f4')
    mask=image_mip(mod,'cmm',level)
    if mask.shape!=(ah//2,ah//2,4):raise ValueError('Unexpected AddNormal region masks')
    # Preserve the original anatomical islands and a little more relief
    # under the throat and shoulder. Alpha is an independent mask.
    coverage=(mask.astype('f4')*np.array([.35,.38,.52,.37],dtype='f4')).max(2,keepdims=True)/255.
    first,second=np.split(atlas,2,axis=1)
    detail=(first*.68+second*.32-np.array((126.,129.),'f4'))*scaled(coverage,(aw//2,ah//2))
    detail=scaled(detail,(w,h))*max(0.,1.-level*.17)
    # Select 4x4 blocks rather than re-quantizing an entire 4K normal map.
    d=detail.reshape(h//4,4,w//4,4,2).transpose(0,2,1,3,4)
    use=np.max(np.abs(d),axis=(2,3,4))>1.
    if not use.any():return source
    image=np.asarray(Image.frombytes('RGB',(w,h),pixels,'bcn',5))
    base=image.reshape(h//4,4,w//4,4,3).transpose(0,2,1,3,4)[use][...,:2].astype('f4')-127.5
    z=np.sqrt(np.clip(127.5**2-np.sum(base**2,axis=-1,keepdims=True),0.,127.5**2))
    blend=base+d[use]*z/127.5
    blend*=126./np.maximum(126.,np.linalg.norm(blend,axis=-1,keepdims=True))
    rgba=np.empty((*blend.shape[:-1],4),dtype='u1')
    rgba[...,:2]=np.rint(blend+127.5)
    rgba[...,2:]=255
    output=source.copy()
    output[use]=tw.encode_blocks(rgba.reshape(-1,4,4),0x1f).reshape(-1,16)
    return output


def long_textures(mod):
    """Repack the three matched long hair maps in one pass. Redouble U
    detail for near views without increasing the total GPU texture budget."""
    slots={2:(0x17,1024),6:(0x1f,512),10:(0x19,512)}
    mips={i:list(mip_data((mod/f"em100_00_{SOURCE[i]}.tex").read_bytes())) for i in slots}
    offsets={i:[]for i in slots}
    payload={i:bytearray() for i in slots}
    for level in range(12):
        data={}
        for i in slots:
            w,h,f,raw=mips[i][min(level,len(mips[i])-1)]
            if (i==6 and f!=26) or (i!=6 and f not in (22,23,30,31)):
                raise ValueError('Unexpected Anjanath long hair input')
            data[i]=np.asarray(Image.frombytes('RGB' if i==6 else 'RGBA',(w,h),raw,
                                               'bcn',5 if i==6 else 1 if f in (22,23) else 7))
        layers=coat.long_hair(data[2],data[6],specular(data[10],10),level)
        for i,(fmt,_) in slots.items():
            image=layers[i]
            h,w=image.shape[:2]
            bpb=tw.FORMATS[fmt][3]
            blocks=tw.encode_blocks(image,fmt)
            offsets[i].append(len(payload[i]))
            payload[i].extend(tw.swizzle_mip(blocks,w,h,4,4,bpb))
    result={}
    for i,(fmt,height)in slots.items():
        blob=tw._pack_tex(2048,height,len(offsets[i]),fmt,offsets[i],bytes(payload[i]),8,0,2,1,1)
        result[i]=blob,dict(source=SOURCE[i]+' + aligned strands',width=2048,height=height,
                            levels=len(offsets[i]),format=tw.FORMATS[fmt][0],bytes=len(blob))
    return result


def texture(mod,slot):
    if slot in (2,6,10):return long_textures(mod)[slot]
    if slot in (12,13):
        noise=coat.load_noise(mod)
        native=0x17 if slot==12 else 0x1f
        payload=bytearray()
        offsets=[]
        for level in range(12):
            base=image_mip(mod,'bml',level+1)
            fm=image_mip(mod,'fm',max(level-1,0))
            pix=coat.shell_mip(base,fm,noise,level,normal=(slot==13))
            size=len(base)
            blocks=tw.encode_blocks(pix,native)
            offsets.append(len(payload))
            payload.extend(tw.swizzle_mip(blocks,size,size,4,4,16))
        blob=tw._pack_tex(2048,2048,len(offsets),native,offsets,bytes(payload),8,0,2,1,1)
        return blob,dict(source='fm + noise_LIN'+(' + bml' if slot==12 else ''),width=2048,height=2048,
                         levels=len(offsets),format=tw.FORMATS[native][0],bytes=len(blob))
    if slot==1:
        sphere=list(mip_data((mod.parents[3]/'assets/default_tex/sphere_bm.tex').read_bytes()))
    native=FORMATS[slot]
    _,bw,bh,bpb=tw.FORMATS[native]
    payload=bytearray()
    offsets=[]
    for level,(w,h,fmt,pixels) in enumerate(mip_data((mod/f"em100_00_{SOURCE[slot]}.tex").read_bytes())):
        if not level:
            width,height=w,h
        offsets.append(len(payload))
        if slot==1:
            sw,sh,sf,falloff=sphere[level]
            if fmt!=23 or (w,h)!=(sw,sh) or sf not in (22,23):
                raise ValueError('Unexpected FakeEye textures')
            eye=np.asarray(Image.frombytes("RGBA",(w,h),pixels,"bcn",1))
            radial=np.asarray(Image.frombytes("RGBA",(w,h),falloff,"bcn",1))
            blocks=tw.encode_blocks(iris(eye,image_mip(mod,'eye_em',level),radial),native)
        elif slot==4 and level<5:
            if fmt!=26:raise ValueError('Expected BC5 skin normals')
            blocks=skin_relief(mod,level,pixels,w,h)
        elif (native,fmt) in ((0x13,23),(0x1f,26)):
            blocks=np.frombuffer(pixels,"u1").reshape((h+3)//4,(w+3)//4,bpb)
        else:
            if fmt not in (22,30,31):
                raise ValueError(f"Invalid {fmt=} for {SOURCE[slot]}")
            rgba=np.asarray(Image.frombytes("RGBA",(w,h),pixels,"bcn",1 if fmt==22 else 7))
            if native==0x17:
                blocks=tw.encode_blocks(rgba,native)
            elif native==0x19:
                intensity=specular(rgba,slot)
                blocks=tw.encode_blocks(np.broadcast_to(intensity[:,:,None],(h,w,4)),native)
            else:
                raise ValueError(native)
        payload.extend(tw.swizzle_mip(blocks,w,h,bw,bh,bpb))
    blob=tw._pack_tex(width,height,len(offsets),native,offsets,bytes(payload),8,0,2,1,1)
    note={1:' + eye_em + sphere_BM',4:' + add_NM + CMM'}.get(slot,'')
    return blob,dict(source=SOURCE[slot]+note,width=width,height=height,levels=len(offsets),
                     format=tw.FORMATS[native][0],bytes=len(blob))


def template(em,pass_flags):
    # Both templates have light, tangent-normal, specular and shadow passes.
    m=next(data for path,kind,data in member_list(GU/f"arc/enemy/em{em:03d}_00.arc")
           if path.startswith("enemy\\") and kind==0x2749c8a8)
    magic,v,_,_,shader,_,rows=struct.unpack_from("<7I",m)
    r=struct.unpack_from("<15I",m,rows)
    if (magic!=0x4c524d or v!=34 or shader!=0xb2d34c60 or r[0]!=0x5fb0ebe4 or
        r[2]!=832 or r[7]!=pass_flags or r[12] or r[14] or r[13]+r[2]>len(m)):
        raise ValueError(f"Unsupported GU material em{em:03d}")
    return r,m[r[13]:r[13]+r[2]]


def palette(paths, *, heat_maps=()):
    templates=[template(43,0x8c800000),template(1,0x8d901400)]
    materials=MATERIALS
    if heat_maps:
        # Geometry using the original EM mask gets its own Body constants.
        # The extra same-model maps are sampled only on opted-in draws.
        materials=MATERIALS+[('Throat',0,False)]+list(heat_maps)
    if len(paths)!=len(SUFFIXES)+len(heat_maps) or any(len(s.encode("ascii"))>=64 for s in paths):
        raise ValueError("MRL texture path mismatch")
    rows=28+76*len(paths)
    out=bytearray(struct.pack("<7I",0x4c524d,34,len(materials),len(paths),0xb2d34c60,28,rows))
    for path in paths:
        out.extend(struct.pack("<3I64s",0x241f5deb,0,0,path.encode("ascii")))
    out.extend(bytes(60*len(materials)))
    for i,(name,slot,cut) in enumerate(materials):
        row0,block0=templates[cut]
        row,block=list(row0),bytearray(block0)
        # Engine resource identifier, matches the material name in rModel.
        row[1]=~zlib.crc32(name.encode("ascii"))&0xffffffff
        base=slot
        if i>=len(MATERIALS):
            name='Body'
            slot=0
        if name in ("Fur","Break","Sail"):
            row[5]=0x923331d0  # RSMeshCN, thin shells and hair cards
        values={0xcd06f371:base+1,0x22660374:slot+5,0x0ed1b385:slot+9}
        if slot==12:values={0xcd06f371:13,0x22660374:14,0x0ed1b385:11}
        params={}
        for p in range(0,12*(row[6]&4095),12):
            op,arg,semantic=struct.unpack_from("<3I",block,p)
            if op&15==3:
                struct.pack_into("<I",block,p+4,values.pop(semantic))
            elif op&15==1:
                params[semantic]=arg
        if values or params!={0x6c801214:384,0x7b2c216d:512}:
            raise ValueError("Unexpected GU material inputs")
        if slot==12:
            _,cutoff,gain=coat.LAYERS[i-FIRST_COAT]
            row[7]=(row[7]&0xffff00ff)|(cutoff<<8)
        else:gain=(.985,1.,.975,.94)[slot]
        if name!="Cornea":apply_light(block,params[0x7b2c216d],name)
        struct.pack_into("<3f",block,params[0x6c801214],gain,gain,gain)
        if name=="Fur":
            # Keep narrow cards defined as their original alpha mips change.
            row[7]=0x8d906000
        if name=="Cornea":
            # Ch_FakeSphere__1 is a thin clear shell. A specular-only pass
            # avoids replacing the iris with a second opaque surface. Use
            # the neutral edge of eye_NM so the lens has a smooth normal.
            row[3],row[4],row[7]=0xd3b1d18e,0x7d2f61bb,0x8f900000
            cb=params[0x6c801214]
            struct.pack_into("<4f",block,cb,0.,0.,0.,.65)
            struct.pack_into("<8f",block,cb+32,0.,0.,0.,.025,0.,0.,0.,.025)
            struct.pack_into("<4f",block,params[0x7b2c216d]+44*4,1.,1.,1.,68.)
        out.extend(bytes(-len(out)%16))
        row[13]=len(out)
        struct.pack_into("<15I",out,rows+60*i,*row)
        out.extend(block)
    return bytes(out)


def make(folder,run,assets):
    report=[]
    mrl=palette(assets.textures)
    for suffix in ("","-tail"):
        write(run/("encoded"+suffix)/"enemy.mrl",mrl)
    hair=long_textures(folder/"mod")
    for i in range(len(SUFFIXES)):
        blob,meta=hair[i] if i in hair else texture(folder/"mod",i)
        write(run/"encoded"/f"{i}.tex",blob)
        report.append(meta)
    write(run/"appearance.json",json.dumps(report,indent=1).encode())
    print(f"{len(MATERIALS)} materials, {len(report)} maps, {sum(v['bytes'] for v in report):,} bytes")
