"""em100/00 long hair and short coat. Only use the local body's fur field.

The source has two independent paths. The long clumps have their own skinned
cards. The shorter coat lives on the Body material, which binds noise_LIN
and a per-texel velocity field. GU has no matching shell stage, so bake a
small subset of the original triangles at increasing depths and reuse one
coverage texture across those draws. No per-frame work or screen-space noise.
"""
from pathlib import Path
from monster_ir import Part
import numpy as np
import struct

# Position along the hair, coverage cutoff in the material and colour gain.
LAYERS=((.13,68,.70),(.27,90,.77),(.44,110,.83),(.62,134,.87),(.81,157,.90),(1.,181,.94))


def load_noise(mod):
    raw=(mod.parents[3]/'assets/default_tex/noise_lin.tex').read_bytes()
    if raw[:4]!=b'TEX\0' or struct.unpack_from('<4I',raw,24)!=(256,256,1,7) or struct.unpack_from('<Q',raw,184)[0]!=256:
        raise ValueError('Unexpected em100 tFurMap layout')
    a=np.frombuffer(raw,'u1',256*256*4,256).reshape(256,256,4)
    if not np.array_equal(a[:,:,0],a[:,:,1]) or not np.array_equal(a[:,:,1],a[:,:,2]):
        raise ValueError('Expected grayscale noise')
    return a[:,:,0].astype('f4')


def sample(image,uv):
    """Bilinear, texel-centred, wrap U for the mirrored body islands."""
    h,w=image.shape[:2]
    xy=uv*np.array((w,h),dtype='f4')-.5
    a=np.floor(xy).astype(np.int32)
    t=xy-a
    x,y=a[...,0]%w,a[...,1]%h
    x1,y1=(x+1)%w,(y+1)%h
    u,v=t[...,0:1],t[...,1:2]
    return ((image[y,x]*(1.-u)+image[y,x1]*u)*(1.-v)
            +(image[y1,x]*(1.-u)+image[y1,x1]*u)*v).astype('f4')


def unit(v):
    return v/np.maximum(np.linalg.norm(v,axis=1,keepdims=True),1.e-6)


def append_shells(parts,fm,first_material,tail=False):
    if fm.shape!=(1024,1024,4) or fm.dtype!=np.uint8:
        raise ValueError('Expected the original full-resolution FM')
    out=list(parts)
    touched=set()
    for section in parts:
        if section.material!=0:continue
        v,f=section.vertices,section.faces
        # Test the face centres and three edge midpoints too, otherwise the
        # fur ends in patches on large triangles near the edge of the field.
        coords=v['uv'][f]
        active=sample(fm,v['uv'])[:,2][f].max(1)>3.
        for uv in [coords.mean(1),*((coords[:,j]+coords[:,(j+1)%3])*.5 for j in range(3))]:
            active|=sample(fm,uv)[:,2]>3.
        if not np.any(active):continue
        if section.group not in (0,7,11):raise ValueError('Unexpected tuft on nose, sail or an undamaged part')
        idx,indices=np.unique(f[active].ravel(),return_inverse=True)
        base=v[idx]
        # Keep the body bone indices, weights and tangent handedness. Tail
        # copies have their own skeleton. Never bind to a live body's tip.
        field=sample(fm,base['uv'])
        n=unit(base['n'])
        t=base['t'][:,:3]
        t=unit(t-n*(t*n).sum(1,keepdims=True))
        bitangent=np.cross(n,t)*base['t'][:,3:]
        flow=field[:,:2]/127.5-1.
        bend=t*flow[:,0:1]+bitangent*flow[:,1:2]
        length=field[:,2:3]/255.
        # The atlas is continuous across welded seam vertices, including
        # the extra U wrap on the left side. At its boundary taper to skin.
        lift=length*(6.2+2.45*np.linalg.norm(flow,axis=1,keepdims=True))
        for layer,(depth,_,_) in enumerate(LAYERS):
            shell=base.copy()
            shell['p']+=depth*lift*(n*(1.-.36*depth)+bend*(.88+1.05*depth))
            shell['n']=unit(n+.17*depth*bend)
            out.append(Part(first_material+layer,shell,indices.astype('<u2').reshape(-1,3),section.group))
        touched.add(section.group)
    if touched!=({0} if tail else {0,7,11}):
        raise ValueError(('Unexpected FM coverage',touched))
    # A split in monster_ir.merged would shift all later draw-mask bits.
    for g in touched:
        if sum(len(p.vertices)for p in out if p.group==g)>65535:
            raise ValueError(('Shells exceed one local vertex group',g))
    return out


def widen(a,w):
    """Double the cross-fibre resolution without blurring along the length."""
    if w==a.shape[1]:return a.copy()
    x=(np.arange(w,dtype='f4')+.5)*(a.shape[1]/w)-.5
    i=np.floor(x).astype('i4')
    u=(x-i).astype('f4')[None,:,None]
    return np.rint(a[:,i%a.shape[1]]*(1.-u)+a[:,(i+1)%a.shape[1]]*u).astype('u1')


def clumps(rgba,level):
    """Subtexel edge traces for both sets of long cards. The bottom strip of
    this specific atlas, starting below 718/1024, holds the stiff quills."""
    from scipy.ndimage import gaussian_filter1d
    h,w=rgba.shape[:2]
    for lo,hi in [(0,359),(365,718)]:
        first,last=round(h*lo/1024),round(h*hi/1024)
        # The base mask has a little compression noise. Smooth the measured
        # boundaries lengthwise only, retaining individual tips and curls.
        field=gaussian_filter1d(rgba[first:last,:,3].astype('f4'),max(.65,1.5/(2**level)),axis=0)
        for y,row in enumerate(field,first):
            on=np.diff(np.pad((row>=58).astype('i1'),1))
            for left,right in zip(np.flatnonzero(on==1),np.flatnonzero(on==-1),strict=True):
                if right-left<3:continue
                l=left-(row[left]-58.)/(row[left]-row[left-1]) if left else 0.
                r=right-1+(row[right-1]-58.)/(row[right-1]-row[right]) if right<w else w-1.
                # Anchor phase to the atlas island, never to a pixel or frame.
                phase=(left+right>w)*2.47+(first>0)*.82
                v=(y-first+.5)/(last-first)
                u=(np.arange(left,right,dtype='f4')-l)/(r-l)
                edge=np.minimum(u,1.-u)
                sweep=np.sin(v*3.4+phase)
                warp=u+.036*sweep+.024*np.sin(v*5.7+phase+u*6.)
                # The coarse lobes remain readable down the mip chain. Fine
                # hairs part along unequal lines and taper toward the root.
                phi=warp*31.4+phase+.84*np.sin(u*6.28+v*3.3)
                psi=warp*86.2-2.7*v+phase+1.9*np.sin(7.*u+phase+v)
                ridge=np.sin(phi)+.48*np.sin(psi)
                valley=np.maximum(0.,np.cos(phi))**5
                gap=np.maximum(0.,np.cos(psi))**4
                resolve=np.clip((r-l-7.)/25.,0.,1.)
                fine=resolve*(1.,.75,.34,.08)[level]
                cleft=valley*(.96-.2*v)
                wisps=gap*fine*(.94-.32*v)*(.78+.22*np.cos(2.5*v+u*13.))
                cut=np.maximum(cleft,wisps)
                edgefade=np.minimum(1.,edge*6.)
                yield y,slice(left,right),v,edgefade,ridge,cut,fine*np.sin(psi*1.77+v)


def long_hair(bm,nm,sp,level):
    """One groom for coverage, strand shading, relief and local gloss.
    Original BC5 normals and RMT remain the underlying shape and gloss.
    Work across the fibre rather than sharpening the silhouette uniformly.
    """
    width=max(1,2048>>level)
    h=max(1,1024>>level)
    hm=max(1,512>>level)
    if (bm.shape!=(h,max(1,1024>>level),4) or
        nm.shape!=(hm,max(1,1024>>level),3) or sp.shape!=(hm,hm)):
        raise ValueError('Unexpected em100 long hair layout')
    base=widen(bm,width)
    normal=np.full((hm,width,4),255,dtype='u1')
    normal[:,:,:2]=widen(nm[:,:,:2],width)
    gloss=widen(sp[:,:,None],width)[:,:,0]
    if level<4:
        weight=(1.,.74,.33,.12)[level]
        for y,sl,v,fade,ridge,cut,fine in clumps(base,level):
            px=base[y,sl]
            colour=1.018+.135*ridge+.106*fine-.28*cut-.165*v
            opacity=(.71+.29*fade)*(1.-cut)*(.86+.14*min(1.,v*3.))
            px[:,:3]=np.clip(np.rint(px[:,:3]*(1.+weight*(colour-1.))[:,None]),0,255)
            px[:,3]=np.clip(np.rint(px[:,3]*(1.+weight*(opacity-1.))),0,255)
            if y%2==0:continue
            # Break up the broad, flat lobe of a card, retaining the original
            # direction and preventing invalid normals near strong edges.
            nz=normal[y//2,sl,:2].astype('f4')-127.5
            delta=np.gradient(ridge+.68*fine-1.55*cut)
            nz[:,0]=nz[:,0]*(1.-.29*weight)-delta*(40.*weight)
            limit=125./np.maximum(125.,np.linalg.norm(nz,axis=-1))
            normal[y//2,sl,:2]=np.rint(nz*limit[:,None]+127.5)
            g=gloss[y//2,sl]
            g[:]=np.rint(np.clip(g*(1.+weight*(.44*ridge+.31*fine-.52*cut-.11*v)),0.,255.))
    return {2:base,6:normal,10:np.broadcast_to(gloss[:,:,None],normal.shape)}


def shell_mip(base,fm,noise,level,normal=False):
    """One common skin-space density map, mip-aware thinning on the outer coat."""
    size=len(base)
    if base.shape!=(size,size,4) or size>2048:raise ValueError('Unexpected fur underlay')
    if len(fm)!=size:fm=np.repeat(np.repeat(fm,2,axis=0),2,axis=1)
    rgba=np.empty_like(base)
    rgb=base[...,:3].astype('f4')*.56+np.array((26.,28.,35.),dtype='f4')
    rgba[:,:,:3]=np.rint(rgb)
    rgba[:,:,3]=0
    y,x=np.nonzero(fm[:,:,2]>0)
    if normal:rgba[:]=[128,128,255,255]
    if not len(x):return rgba
    flow=fm[y,x,:2].astype('f4')/127.5-1.
    # MOD3's handed bitangent points toward decreasing texture V. The noise
    # must follow the same groom as the displaced shell vertices. Integrate
    # along the fibre instead of thresholding a set of independent dots.
    uv=flow/np.maximum(.04,np.linalg.norm(flow,axis=1,keepdims=True))
    u,v=uv[:,0],-uv[:,1]
    width=max(1,12>>min(level,4))
    field=np.zeros(len(x),'f4')
    for j in range(-width,width+1):
        px=(x+np.rint(j*u).astype('i4'))%256
        py=(y+np.rint(j*v).astype('i4'))%256
        field+=(noise[py,px]-123.5)*(1.-abs(j)/(width+1))
    field/=np.sqrt(.67*(width+1))
    quiet=max(.08,1.-.27*level)
    if normal:
        # Derive a fibre cross-section in the tangent plane. U points along
        # the tangent. V goes against the MOD3 signed bitangent. Do not use
        # the reptilian scale relief to shade the short tips.
        height=np.zeros((size,size),'f4')
        height[y,x]=field*fm[y,x,2].astype('f4')/255.
        dx=height[y,(x+1)%size]-height[y,(x-1)%size]
        dy=height[(y+1)%size,x]-height[(y-1)%size,x]
        side=np.clip((v*dx-u*dy)*.36*quiet,-71.,71.)
        rgba[y,x,0]=np.rint(127.5+side*v)
        rgba[y,x,1]=np.rint(127.5+side*u)
        return rgba
    rgba[y,x,:3]=np.clip(np.rint(rgb[y,x]*(1.+field[:,None]*.00155*quiet)),0,255)
    # Soft mip edges fade the highest layers first. Hold the root silhouette
    # at a distance. Sharpen density only across the fibre, never along it.
    alpha=fm[y,x,2].astype('f4')*(117.+field*quiet)/255.
    rgba[y,x,3]=np.clip(np.rint(alpha),0,255)
    return rgba
