"""em100/00 private throat materials for the GU renderer. No scene or VFX operations."""
import numpy as np
from PIL import Image
from scipy.ndimage import maximum_filter

import sources
import appearance as app
from appearance import tw
from monster_ir import Part
import timeline
from core.formats.timl.reader import read_timl_file
from action_profile import array,cf

# Keep the indexes of the twelve body/coat inputs, original draw groups,
# breakage materials and detached tail untouched. Source maps are not visible meshes.
SLOTS=('heat','blaze')
DONORS=tuple((key.title(),len(app.SUFFIXES)+i,False) for i,key in enumerate(SLOTS))
THROAT=len(app.MATERIALS)
MATERIALS=app.MATERIALS+[('Throat',0,False),*DONORS]


def material_keys(mod, motion):
    table=read_timl_file(mod/'em100_00.timl')
    data=[]
    for entry in table.data_entries:
        block,=entry.types
        if timeline.TIMELINE_PARAMETER_LABELS[block.timeline_parameter_hash]!='nDraw::EM100_Mt':
            raise ValueError('Expected em100 throat material')
        mid,color,light=block.transforms
        if mid.keyframes[0].value!=10 or color.data_type!=3 or light.data_type!=2:
            raise ValueError('Unexpected TIML material input')
        def read(track):
            return [(k.frame_timing,k.value) for k in track.keyframes]
        data.append(dict(id=entry.id,end=entry.animation_length,color=read(color),light=read(light)))
    trigger=motion['2.44']['extra']['MatAnimPlayer']
    if (trigger['MatID A']!=[[0.,10]] or trigger['AnimNo A']!=[[0.,1]]
            or trigger['mTrigger'][-1]!=[33.,1] or [d['end'] for d in data]!=[200.,100.]):
        raise ValueError('Changed charge cue')
    loop,peak=data
    code=f'enum {{ THROAT={THROAT}, HEAT_SOURCE={THROAT+1}, BLAZE_SOURCE={THROAT+2}, HEAT_CUE=33 }};\n'
    code+=array('HeatRGB','heat_rgb',[cf(t)+',{'+','.join(map(cf,rgb[:3]))+'}' for t,rgb in loop['color']])
    code+=array('HeatGain','heat_gain',[cf(t)+','+cf(v) for t,v in loop['light']])
    code+=f'static const float heat_period={cf(loop["end"])}, blaze_length={cf(peak["end"])};\n'
    return code,data


def throat_partitions(parts,mod):
    # Preserve triangle winding, tangent space, skinning and shared vertices.
    # The throat batch covers emissive UV islands plus the bordering ring.
    # Weight itself stays per texel; this partition only scopes the light.
    em=app.image_mip(mod,'em',0)[:,:,0]
    field=maximum_filter(em,9,mode='wrap')
    out=[]
    for part in parts:
        # Only the shared head/neck, resting snout and intact/broken jaw
        # sample the mask. Atlas padding also borders the lids and tail.
        if part.material!=0 or part.group not in (0,2,8,13):
            out.append(part)
            continue
        uv=part.vertices['uv']
        def sample(points):
            x,y=np.floor(points*field.shape[::-1]).astype('int32').T
            return field[y%field.shape[0],x%field.shape[1]]>0
        tri=part.faces
        hot=sample(uv)[tri].any(axis=1)|sample(uv[tri].mean(axis=1))
        if not hot.any():
            out.append(part)
            continue
        border=np.zeros(len(uv),dtype=bool)
        border[tri[hot]]=True
        hot|=border[tri].any(axis=1)
        for idx,faces in ((0,tri[~hot]),(THROAT,tri[hot])):
            if len(faces):
                unique,order=np.unique(faces.reshape(-1),return_inverse=True)
                out.append(Part(idx,part.vertices[unique],order.reshape(-1,3).astype('<u2'),part.group))
    if sum(len(p.faces) for p in parts)!=sum(len(p.faces) for p in out):
        raise ValueError('surface partition lost triangles')
    groups={p.group for p in out if p.material==THROAT}
    if groups!={0,2,8,13}:
        raise ValueError(('check heat UV alignment',groups))
    return out


def heat_maps(mod,keys):
    """Keep every cold BC1 block bit-for-bit. GU has no separate EM shader:
    compress the warm diffuse response in linear light using the original mask.
    """
    fmt=0x13
    textures=[bytearray() for _ in keys]
    offsets=[]
    base=app.mip_data((mod/'em100_00_bml.tex').read_bytes())
    for level,(w,h,encoding,packed) in enumerate(base):
        if encoding!=23 or w!=h or w!=max(1,4096>>level):
            raise ValueError('expected 4K BC1 base')
        offsets.append(len(textures[0]))
        mask=app.image_mip(mod,'em',max(level-1,0))[:,:,0]
        if mask.shape!=(h,w):
            mask=np.asarray(Image.fromarray(mask).resize((w,h),Image.Resampling.BILINEAR))
        n=(w+3)//4
        blocks=np.frombuffer(packed,dtype='u1').reshape(n,n,8)
        if w<4:
            mask=np.pad(mask,((0,4-h),(0,4-w)),mode='edge')
        alpha=mask.reshape(n,4,n,4).transpose(0,2,1,3)
        use=alpha.max(axis=(2,3))>0
        count=int(use.sum())
        if count:
            # Decode only the sparse set of occupied blocks.
            image=Image.frombytes('RGBA',(4,count*4),blocks[use].tobytes(),'bcn',1)
            rgba=np.array(image)
            linear=(rgba[:,:,:3].astype('f4')/255.)**2.2
            a=alpha[use].reshape(-1,4,1).astype('f4')/255.
        for dst,key in zip(textures,keys,strict=True):
            buf=blocks.copy()
            if count:
                color=np.array(key['color'][0][1][:3],dtype='f4')/255.
                strength=key['light'][0][1]
                # Artistic exposure for GU's LDR diffuse response. Do not
                # tint pixels where the original emissive mask is zero.
                scatter=1.-np.exp(-a*color**1.35*(strength*.097))
                warm=linear+(1.-linear)*scatter
                rgba[:,:,:3]=np.rint(warm**(1/2.2)*255).astype('u1')
                buf[use]=tw.encode_blocks(rgba,fmt).reshape(-1,8)
            dst.extend(tw.swizzle_mip(buf,w,h,4,4,8))
    return [tw._pack_tex(4096,4096,len(offsets),fmt,offsets,bytes(b),8,0,2,1,1) for b in textures]
