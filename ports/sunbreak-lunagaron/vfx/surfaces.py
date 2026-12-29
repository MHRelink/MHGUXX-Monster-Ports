"""Convert the supplied Switch UV sequences and first-LOD MESH subgroups.

The immutable scene image is one atlas. Pages exist solely to keep each mod
asset_read below its host limit. Runtime paths never depend on the dump.
"""
from catalog_fx import sb,write,check
from resolve_fx import Effects
from sunbreak_fx import MeshFile,MESH_VERSION
from sunbreak_fx.textures import astc_decoder,unpack_effect_texture,crop
from pathlib import Path
import sys,struct,math
import numpy as np
from PIL import Image

SIDE=2048
PADDING=2

def mdf2(raw):
    if raw[:4]!=b'MDF\0' or struct.unpack_from('<H',raw,6)[0]!=1:
        raise ValueError('Expected Switch MDF2 single material')
    def name(at):
        pos=struct.unpack_from('<Q',raw,at)[0]
        assert 0<pos<len(raw) and not pos%2
        end=next(i for i in range(pos,min(pos+512,len(raw)-1),2) if raw[i:i+2]==b'\0\0')
        return raw[pos:end].decode('utf-16-le')
    np_,nt=struct.unpack_from('<II',raw,32)
    props,maps=struct.unpack_from('<QQ',raw,56)
    return ([name(props+i*24) for i in range(np_)],
            {name(maps+32*i):name(maps+32*i+16) for i in range(nt)})

def material(mesh,blob):
    names,standard=mdf2(blob)
    paths=[p.lower()+'.28' for p in mesh['texPaths']]
    # Texture overrides and constants occupy separate records. Some MESH
    # materials only override the normal; fetch their actual MDF albedo.
    slot=standard.get('BaseMap',standard.get('BaseAlphaMap',standard.get('BaseDielectricMap',''))).lower()
    assert slot
    opaque=not slot.endswith('nullwhite.tex')
    if opaque:
        tex=next((p for p in paths if '_alb' in p),slot+'.28')
    else:
        tex=next((p for p in paths if '_alba.' in p),None)
        if not tex:tex=next((p for p in paths if '_alb.' in p),None)
        if not tex:raise ValueError((slot,mesh['MaterialPath']))
    anim=next((p for p in paths if '_msk4.' in p),None)
    properties={}
    for p in mesh['properties']:
        i=p['mdfPropertyIndex']
        if i<0:continue
        block=bytes(p['rawValue'])
        properties[names[i]]=list(struct.unpack('<%df'%(len(block)//4),block))
    return tex,opaque,anim,properties

def parts(raw):
    m=MeshFile()
    m.read(raw,file_version=MESH_VERSION)
    out=[]
    for group in m.meshes[0].lods[0].mesh_groups:
        for sub in group.submeshes:
            assert not sub.is_quad and sub.indices_count%3==0
            buf=m.mesh_buffer.buffer_payloads[sub.buffer_index]
            count=sub.vert_count
            span=slice(sub.verts_index_offset,sub.verts_index_offset+count)
            rows=lambda data,n:np.asarray(data,dtype=np.float32).reshape(-1,n)[span]
            pos=rows(buf.positions,3)
            uv=rows(buf.uv0,2)
            normal=rows(buf.normals,3)
            color=rows(buf.colors,4)[:,3:4]/255 if buf.colors else np.ones((count,1))
            idx=np.array(buf.faces[sub.faces_index_offset:sub.faces_index_offset+sub.indices_count],np.int32)
            assert idx.size==sub.indices_count and 0<=idx.min() and idx.max()<count
            verts=np.column_stack((pos,normal,uv,color))
            assert np.isfinite(verts).all()
            out.append((verts,idx.reshape(-1,3)))
    return out

def simplify(verts,triangles,target):
    # Same source outlines at reduced density for a swarm of ice fragments,
    # plus a less expensive inner mist when several shells overlap.
    if len(verts)<=target:return verts,triangles
    weights=verts[:,:3]
    scale=np.maximum(np.ptp(weights,axis=0),.001)
    points=(weights-weights.min(axis=0))/scale
    best=None
    for n in range(2,19):
        key=(points*(n-.0001)).astype(int)
        if target>=48:
            # Preserve the seam of a wrapped dome.
            key=np.column_stack((key,np.rint(verts[:,6:8]*.75).astype(int)))
        _,maps=np.unique(key,return_inverse=True,axis=0)
        maps=maps.reshape(-1)
        num=maps.max()+1
        if num<5:continue
        t=maps[triangles]
        t=t[(t[:,0]!=t[:,1]) & (t[:,1]!=t[:,2]) & (t[:,0]!=t[:,2])]
        _,indices=np.unique(np.sort(t,axis=1),axis=0,return_index=True)
        t=t[np.sort(indices)]
        if len(t)<4:continue
        score=abs(num-target)+max(0,len(t)-target*2)*.5
        if best is None or score<best[0]:best=score,maps,t
        if num>=target*1.7:break
    if best is None:return verts,triangles
    _,maps,t=best
    v=np.array([np.bincount(maps,w) for w in verts.T]).T/np.bincount(maps)[:,None]
    v[:,3:6]/=np.maximum(1e-5,np.linalg.norm(v[:,3:6],axis=1))[:,None]
    return v,t

def rgba(surface):
    return Image.fromarray((np.clip(surface,0,1)*255+.5).astype(np.uint8))

def bitmap(img,use):
    # Normalize the scalar mask of unlit cutout and normal-pass textures
    # without recolouring soil. Colour and exposure stay in the layer table.
    x=np.asarray(img,dtype=np.float32)/255
    rgb=x[:,:,:3]
    a=x[:,:,3]
    if use=='solid':
        a=np.ones_like(a)
    elif use=='skin':
        if np.min(a)>.98 and np.ptp(rgb)>.25:a=rgb.mean(axis=2)
        rgb=.72+.28*rgb
    else:
        if use=='highlight':
            rgb=np.ones_like(rgb)
        else:
            luma=rgb.mean(axis=2)
            shoulder=np.clip(luma/(np.percentile(luma,95)+.0001),0,1)
            rgb=(.58+.42*np.sqrt(shoulder))[:,:,None]+(rgb-luma[:,:,None])*.24
        # The last pattern of a dissipating cloud may be fully transparent.
    return rgba(np.dstack((rgb,a)))

class Atlas:
    def __init__(self,fx):
        self.fx=fx
        self.images=[]
        self.entries={}
        self.materials={}
        self.parts=[]
        self.tiles=[]
        self.waves=[]
        self.meta=[]
        self.loaded={}
    def image(self,p,dec):
        if p not in self.loaded:
            src=self.fx.sources
            fmt=struct.unpack_from('<I',src.blobs[p],16)[0]
            self.loaded[p]=(sb.texture(src.root/p) if fmt in (71,72,80,98,99)
                            else unpack_effect_texture(src.blobs[p],dec))
        return self.loaded[p]
    def sheet(self,sequence,use,dec):
        key=sequence,use
        if key not in self.entries:
            sq=next(iter(self.fx.scenes.values())).sequences[sequence]
            assert len(sq.sequences)==1
            first=len(self.images)
            for p in sq.sequences[0].patterns:
                path=sq.textures[p.texture_index].path.lower()+'.28'
                tile=crop(self.image(path,dec),p)
                self.images.append(bitmap(tile,use))
            if not any(im.getchannel(3).getbbox() for im in self.images[first:]):
                raise ValueError(('Empty UV sequence',sequence))
            self.entries[key]=first,len(self.images)-first
        return self.entries[key]
    def mesh_sheet(self,p,solid,dec):
        key=p,solid
        if key not in self.entries:
            src=bitmap(self.image(p,dec),'solid' if solid else 'skin')
            # A repeating UV period in the immutable host atlas. No clamped
            # edge through a moving band, no lookup into a neighbour layer.
            repeat=1 if solid or '_alb.' in p else 6
            if repeat>1:
                src=src.resize((84,84),Image.Resampling.LANCZOS)
                src=Image.fromarray(np.tile(np.asarray(src),(repeat,repeat,1)))
            self.entries[key]=(len(self.images),repeat)
            self.images.append(src)
        return self.entries[key]
    def build(self):
        fx=self.fx
        src=fx.sources
        sys.path.insert(0,str(fx.run/'py'))
        meshes=[r for r in fx.layers if r.kind=='TypeMesh']
        mat=lambda r:r.data['MaterialPath'].lower()+'.23'
        src.fetch([mat(r) for r in meshes])
        mats={r.id:material(r.data,src.blobs[mat(r)]) for r in meshes}
        src.fetch([p for tex,_,anim,_ in mats.values() for p in (tex,anim) if p])
        geom={}
        anims={}
        with astc_decoder(fx.dest) as dec:
            for r in fx.layers:
                if r.kind!='TypeMesh':
                    uv=r.f['UVSequence']
                    p=uv['UVSPath'].lower()+'.7'
                    assert uv['SequenceNo']==[0,1]
                    use='highlight' if 'Distortion'in r.f or r.kind in ('TypeLightning3D','TypeNodeBillboard','TypeGpuBillboard') else 'mask'
                    first,n=self.sheet(p,use,dec)
                    # PatternNo limits random starting indices, not the entire
                    # playback. MOT examples use [23,28] on 32 and [0,1] for
                    # animated clouds beginning on the first frame.
                    a,b=uv['PatternNo']
                    assert 0<=a<b<=n,(r.id,a,b,n)
                    self.materials[r.id]=dict(tile=first,count=n,st=a,end=b,speed=uv['PlaySpeed'],flags=uv['Flags'])
                    continue
                m=r.data
                path=m['MeshPath'].lower()+'.'+str(MESH_VERSION)
                if path not in geom:
                    groups=parts(src.blobs[path])
                    geom[path]=(len(self.parts),len(groups))
                    for v,t in groups:
                        lo=simplify(v,t,(22 if 'debris' in path or 'gm029_016' in path or '_cm_00_' in path else 82))
                        self.parts.extend([(v,t),lo])
                start,capacity=geom[path]
                assert capacity>=m['MaxPartsNum']
                tex,solid,anim,props=mats[r.id]
                tile,rep=self.mesh_sheet(tex,solid,dec)
                if anim and anim not in anims:
                    field=self.image(anim,dec).getchannel(0).resize((32,32),Image.Resampling.BILINEAR)
                    self.waves.append(np.asarray(field).ravel().tolist())
                    anims[anim]=len(self.waves)
                self.materials[r.id]=dict(tile=tile,repeat=rep,mesh=start,solid=solid,
                    props=props,anim=anims.get(anim,0),map=tex)
        self.pack()
        self.loaded.clear()
        self.images.clear()
        self.save()
        return self
    def layout(self,factor):
        # Each UV frame has its own 2-texel guard, including animated smoke.
        sizes=[(max(4,round(i.width*factor)),max(4,round(i.height*factor)))for i in self.images]
        shelves=[]
        rects=[None]*len(sizes)
        for k in sorted(range(len(sizes)),key=lambda i:(-sizes[i][1],-sizes[i][0])):
            w,h=sizes[k]; W=w+PADDING*2; H=h+PADDING*2
            fit=[(row[2]-H,SIDE-W-row[0],n)for n,row in enumerate(shelves) if H<=row[2] and W<=SIDE-row[0]]
            if fit:j=min(fit)[2]
            else:
                y=0 if not shelves else shelves[-1][1]+shelves[-1][2]
                if y+H>SIDE or W>SIDE:return None
                j=len(shelves);shelves.append([0,y,H])
            x,y,_=shelves[j];shelves[j][0]+=W
            rects[k]=(x+PADDING,y+PADDING,w,h)
        return rects
    def pack(self):
        for pct in range(100,20,-1):
            rects=self.layout(pct/100)
            if rects:break
        assert rects
        self.image_bytes=np.zeros((SIDE,SIDE,4),dtype=np.uint8)
        for img,(x,y,w,h) in zip(self.images,rects):
            self.tiles.append(((x+.5)/SIDE,(y+.5)/SIDE,(w-1)/SIDE,(h-1)/SIDE))
            m=np.asarray(img.resize((w,h),Image.Resampling.LANCZOS))
            self.image_bytes[y-2:y+h+2,x-2:x+w+2]=np.pad(m,((2,2),(2,2),(0,0)),mode='edge')
        print('atlas',len(rects),'tiles',pct,'% of Switch UV resolution;',len(self.parts)//2,'mesh parts')
        self.pct=pct
    def save(self):
        dst=self.fx.run/'candidate/runtime_mods/sunbreak-lunagaron/vfx'
        dst.mkdir(exist_ok=True)
        for i,part in enumerate(np.split(self.image_bytes,2)):
            (dst/f'luna{i:02}.rgba').write_bytes(part.tobytes())
        del self.image_bytes
        write(self.fx.dest/'surfaces.json',dict(materials=self.materials,
              tiles=self.tiles,percent=self.pct,waves=self.waves,
              parts=[[v.tolist(),t.flatten().tolist()]for v,t in self.parts]))
        print('source triangles',sum(len(t)for _,t in self.parts[::2]),'low-detail',sum(len(t)for _,t in self.parts[1::2]))
