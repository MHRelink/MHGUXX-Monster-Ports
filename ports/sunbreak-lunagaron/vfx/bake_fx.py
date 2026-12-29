"""Compile the selected em133 EPV / EFX program into immutable native data."""
from catalog_fx import check,read,write,attachment,vec
from resolve_fx import Effects
from surfaces import Atlas
from pathlib import Path
import math,sys,argparse
from collections import Counter

SIZES=('Scalar','X','Y','Z')
ZERO=[0.,0.]
ONE=[1.,0.]
ZERO3=[0.,0.,0.]
ONE3=[1.,1.,1.]
AXES='XYZ'
def tagnum(s):
    # 65535 is private to this bank and distinguishes EPVE from EPVS.
    c,i=map(int,s.replace('auto-', '65535-').split('-'))
    assert 0<=i<10000
    return c*10000+i

def literal(x):
    if isinstance(x,dict):return '{'+','.join('.'+k+'='+literal(v)for k,v in x.items())+'}'
    if isinstance(x,(tuple,list)):return '{'+','.join(map(literal,x))+'}'
    if isinstance(x,bool):return str(int(x))
    if isinstance(x,int):return str(x)+('u' if x>2147483647 else '')
    if isinstance(x,str):return x
    assert math.isfinite(x)
    if abs(x)<1e-9:return '0'
    s=format(x,'.8g')
    return s+'f' if '.' in s or 'e' in s else s

def pack_rgba(ch):
    return sum((min(255,max(0,int(round(z))))<<(8*i)) for i,z in enumerate(ch))
def vec3(t,p,s=ZERO):return [t.get(p+k,s) for k in AXES]
def radians(angles):return list(map(math.radians,angles))

def geometry(data):
    verts,idx,groups=[],[],[]
    for points,indices in data['parts']:
        assert max(indices)<len(points)<=65535
        groups.append((len(verts),len(points),len(idx),len(indices)))
        for v in points:verts.append((v[:3],v[3:6],*v[6:]))
        idx.extend(indices)
    yield 'ReTile lx_tiles',[dict(u=u,v=v,w=w,h=h) for u,v,w,h in data['tiles']]
    yield 'LxVertex lx_vertices',verts
    yield 'uint16_t lx_indices',idx
    yield 'LxGeometry lx_geometry',groups
    yield 'uint8_t lx_field[][1024]',data['waves']

def shape(v):
    q=v.data;kind=v.kind
    d=[ONE,ONE,ONE,ONE];angles=[ZERO]*3
    # Switch 2818730 has one fewer common float before Rotation than
    # the generic inspection labels. Recover contiguous base/spread pairs,
    # as in the original +24/+32/+40/+48 sprite payload.
    if kind in ('TypeBillboard3D','TypeGpuBillboard'):
        angles[2]=[q['EdgeBlendRange'],q['Rotation'][0]]
        d[0]=[q['Rotation'][1],q['SizeScalar'][0]]
        if kind=='TypeBillboard3D':
            d[1]=[q['SizeScalar'][1],q['SizeX'][0]]
            d[2]=[q['SizeX'][1],q['SizeY'][0]]
        else:
            d[1]=q['SizeX']; d[2]=q['SizeY']
    elif kind=='TypeMesh':
        angles=vec3(q,'Rotation')
        d=[q['ScaleMultiplier'],*vec3(q,'Scale',ONE)]
    elif kind in ('TypeRibbonFollow','TypeRibbonLength'):
        d[0]=[q['AlphaRate'],q['SizeScalar'][0]]
        d[1]=[q['SizeScalar'][1],q['Width'][0]]
    elif kind=='TypeRibbonChain':
        d[0]=[q['unkn2_3'],q['unkn2_4']]
        d[1]=[q['unkn2_5'],q['unkn2_6']]
    elif kind=='TypeGpuRibbonFollow':
        d[0]=q['SizeScalar']
    elif kind=='TypePolygon':
        angles=vec3(q,'Rotation');d[:3]=[q['SizeScalar'],q['Width'],q['Height']]
    elif kind=='TypeGpuPolygon':
        angles=vec3(q,'Rotation')
        d[0]=[q['RotationZ'][1],q['SizeScalar'][0]]
        d[1]=[q['SizeScalar'][1],q['Width'][0]]
        d[2]=[q['Width'][1],q['Height'][0]]
    elif kind=='TypeLightning3D':
        d[0]=[q['unkn2_4'],0]
    elif kind=='TypeNodeBillboard':
        d[0]=q['ParticleSize']
    else:raise ValueError(v)
    return d,angles

def mesh_material(m,r):
    p=m['props'];q=r.data
    part,stop=q['PartsStartNo']
    assert isinstance(part,int) and 0<=part<stop<=q['MaxPartsNum'] and stop==part+1
    rep=m['repeat']
    uv=p.get('UV_Speed_Scale_Blend',p.get('UV_Speed_Scale',p.get('UVSpeed',[0,0,1,1])))
    if 'UVSpeed'in p:uv=[*uv[:2],p['U_scale'][2],p['V_scale'][2]]
    anim=p.get('use_VertexAnim',[int('VertexAnim_Rate'in p)])[0]
    rate=p.get('VertexAnim_Rate',[0,0,1,1])[2]
    # On the Switch frost materials the active value of each scalar
    # override is the third component. Preserve the vertex mask and the
    # two separate Fresnel colours used by the shards.
    def rgba(name):
        return pack_rgba([c*255 for c in p[name]]) if name in p else 0
    inner=rgba('RimEmissiveColor_inside')
    outer=rgba('RimEmissiveColor_outside')
    lo=p.get('VertexAlphaRate_Min',ZERO3)[2]
    hi=p.get('VertexAlphaRate_Max',ONE3)[2]
    alpha=p.get('BaseParam_AlphaPow_Param',ONE3)[2]
    assert 0<=lo<=hi<=1 and 0<=alpha<=1, (m['mesh'],lo,hi,alpha)
    # Only modulate the surface with its authored noise field, never its attachment.
    return dict(first=m['mesh'],part=part,parts=q['MaxPartsNum'],solid=m['solid'],
                repeat=rep,field=m['anim'],animate=q['PlayType'] if q['MaxPartsNum']>1 else 0,
                u_speed=uv[0],v_speed=uv[1],u_scale=uv[2],v_scale=uv[3],
                amp=min(.085,abs(rate)*.032)*anim,rate=q['PlaySpeed'][0],
                inner=inner,outer=outer,edge_power=p['EmissiveParam'][2] if outer else 1,
                vertex_lo=lo,vertex_hi=hi,base_alpha=alpha)

def node_params(q):
    area=[]
    for j in range(4):
        k='Area'+str(j)
        area.append([q[k+'Position'],q[k+'Size'],q[k+'Color'],q[k+'BlendParam'][0]])
    return dict(total=q['MaxParticles'],stretch=q['Stretch'],size=q['ParticleSize'],
                long_size=q['StretchSize'],speed=q['Speed'],area=area)

def surface(v,mat):
    q=v.data;a=v.f
    kind=v.kind
    tint=q.get('Color',q.get('color0',q.get('color1',0xffffffff)))
    grade=a.get('ColorGrading',{})
    intensity=q.get('Intensity',0)
    power=max(q.get('ColorRate',q.get('unkn2_0',1)),.05)
    bright=a.get('ShaderSettings',{}).get('ColorBrightness',1)
    mode='LX_OVER'
    peak=grade.get('HighBrightnessIntensity',1)
    hot=grade.get('HighBrightnessColor',0xffffffff)
    cold=grade.get('LowBrightnessColor',0xffffffff)
    alpha=1.
    if kind=='TypeMesh':
        p=mat['props']
        if mat['solid']:
            mode='LX_SOLID'
            if 'Panorama_color' in p:tint=pack_rgba([c*255 for c in p['Panorama_color']])
        elif v.num==178 or v.index in range(13,23) and v.num in (182,183) or '_02_1000.' in q['MeshPath']:
            mode='LX_ADD'; power=p.get('EmissiveIntensity',[0,0,3])[2]
        elif 'EmissiveRimColor'in p:
            # The dark surface carries a separate bright ice edge.
            hot=pack_rgba([c*255 for c in p['EmissiveRimColor']])
            mode='LX_SOFT';power=p['EmissiveRimParam'][0]
        else:
            mode='LX_SOFT'
            power=p.get('EmissiveParam',[p.get('EmissiveIntensity',[0,0,1])[2]])[0]
    elif kind in ('TypeNodeBillboard','TypeGpuRibbonFollow','TypeGpuPolygon',
                  'TypeLightning3D','TypeGpuBillboard'):mode='LX_ADD'
    elif kind in ('TypeRibbonFollow','TypeRibbonLength','TypeRibbonChain'):
        mode='LX_SOFT' if 'Distortion' not in a else 'LX_OVER'
    elif kind=='TypePolygon':
        tint=q['ColorRange']; mode='LX_ADD'
    elif v.enemy and (v.num==180 and v.index<6 or '発光' in v.name or '光'==v.name[-1] or
                      'ダイヤモンド' in v.name or '白ヒモ' in v.name or 'キラ' in v.name):
        mode='LX_ADD'
    elif v.enemy and (power*bright>=3 or peak>8):mode='LX_SOFT'
    elif not v.enemy and (v.num in (5,31,33) or ('粒' in v.name and power>2)):mode='LX_ADD'
    if 'Distortion' in a:alpha*=.45
    if 'AlphaCorrection' in a:
        opt=a['AlphaCorrection']
        alpha*=1-.32*min(opt['LowPass'],opt['HighPass'])
    return dict(tint=tint,variation=q.get('ColorRange',tint),hot=hot,cold=cold,
                power=min(64,max(.05,(power+intensity)*max(bright,.1))),
                peak=peak,alpha=alpha,**{'pass':mode})

KINDS=dict(TypeBillboard3D='LX_SPRITE',TypeMesh='LX_MESH',TypeRibbonFollow='LX_RIBBON',
           TypeRibbonLength='LX_LINE',TypeGpuBillboard='LX_GLINT',TypeNodeBillboard='LX_NODE',
           TypeGpuRibbonFollow='LX_STREAK',TypePolygon='LX_POLY',TypeGpuPolygon='LX_GLINT',
           TypeRibbonChain='LX_CHAIN',TypeLightning3D='LX_LIGHTNING')

def layer(v,mat,meshes,nodes):
    t,a,q=v.kind,v.f,v.data
    sp=a['Spawn'];life=a['Life'];par=a['ParentOptions'];tr=a['Transform3D']
    es=a.get('EmitterShape3D',{});vr=a.get('Velocity3D',{});an=a.get('ScaleAnim',{});rot=a.get('RotateAnim',{})
    ang=a.get('AngularVelocity3D',{});blink=a.get('Blink',{});depth=a.get('FadeByDepth',{})
    dims,angles=shape(v)
    extra=0
    if t=='TypeMesh':
        extra=len(meshes);meshes.append(mesh_material(mat,v))
    if t=='TypeNodeBillboard':
        extra=len(nodes);nodes.append(node_params(q))
    ax=sum((i!=0)<<j for j,i in enumerate(par['RelationRot']))
    maximum=sp['MaxParticles']
    if t.startswith('TypeGpu'):maximum=q.get('instanceCount',q.get('unkn2',64) if t=='TypeGpuRibbonFollow' else 64)
    if t=='TypeNodeBillboard':maximum=1
    vel=vec3(vr,'DirectionVector')
    area=vec3(es,'Range')
    spin=vec3(rot,'RotationAdd');spin_coef=vec3(rot,'RotationCoef',ONE)
    if t in ('TypeBillboard3D','TypeGpuBillboard'):
        spin[2]=spin[0];spin_coef[2]=spin_coef[0]
    velocity_scale=[vr.get('Size',ONE3)[i] for i in range(3)]
    off=vr.get('Offset',ZERO3)
    assert max(dims[0])<1024 and sp['UseSpawnFrameInt']==0
    # The two lightning entries use different lengths and subdivision
    # counts for body paralysis and the small arcs around a stunned head.
    length=q.get('Length',q.get('StretchDistance',[.9]))[0]
    head=q.get('HeadScale',1)
    if t=='TypeLightning3D':
        length=q['unkn2_8']*.01
        head=q['unkn2_9']*.01
        extra=q['unkn2_11']
        assert extra==q['unkn2_12'] and 1<=extra<=16 and length>head>=0
    return dict(type=KINDS[t],num=v.num,index=v.index,ambient=not v.enemy,
        joint=attachment(par['BoneName']),shape=es.get('ShapeType',-1),local=par['ParticleUseLocal'],
        axes=ax,flags=life['Flags'],vel_type=vr.get('VelocityType',0),vel_flags=vr.get('Flags',0),
        delay=sp['EmitterDelayFrame'][0],loops=sp['LoopNum'][0],maximum=maximum,
        life=[life[k+'Frame']for k in ('Appear','Keep','Vanish')],emit=sp['EmitterDelayFrame'],
        interval=sp['IntervalFrame'],burst=sp['SpawnNum'],pos=tr['LocalPosition'],
        rot=tr['LocalRotation'],scale=tr['LocalScale'],extent=[j[0] for j in area],
        spread=[j[1] for j in area],shape_rot=es.get('LocalRotation',ZERO3),
        speed=vr.get('Speed',ZERO),drag=vr.get('SpeedCoef',ONE),gravity=vr.get('GravityRate',ZERO),
        inherit=par['ConstInheritRate'],direction=[j[0]for j in vel],deviation=[j[1]for j in vel],
        origin=off,weights=velocity_scale,vel_delay=a.get('Velocity3DDelayFrame',{}).get('frameDelay',0),
        lock=par['ConstFrame'][0],release=par['ConstReleaseFrame'][0],
        angles=angles,spin=spin,dims=dims,spin_rate=[j[0] for j in spin_coef],
        grow=[an.get('Size'+k+'Add',ZERO)[0] for k in SIZES],
        growth_rate=[an.get('Size'+k+('Coef' if k=='Scalar'else 'AddCoef'),ONE)[0]for k in SIZES],
        spin_delay=a.get('RotateAnimDelayFrame',{}).get('frameDelay',0),
        orbital=ang.get('Radius',ZERO),orbit_speed=ang.get('AddRotationAxisY',ZERO),
        near_in=depth.get('NearStart',0),near_out=depth.get('NearEnd',0),
        far_in=depth.get('FarStart',0),far_out=depth.get('FarEnd',0),
        blink_low=blink.get('MinRate',1),blink_high=blink.get('MaxRate',1),
        blink_rate=blink.get('HighFrequency',ZERO)[0],offset_u=q.get('Offset',ZERO)[0],
        offset_v=q.get('Offset',ZERO)[1],tile=mat['tile'],patterns=mat.get('count',1),
        start=mat.get('st',0),limit=mat.get('end',1),uv_flags=mat.get('flags',0),
        extra=extra,uv_rate=mat.get('speed',ZERO),
        length=length,head=head,tail=q.get('ScalePlace2',.45),
        repeat=q.get('Width',[0,1])[1] if t in ('TypeRibbonFollow','TypeRibbonLength') else 1,
        axis=[q.get('Direction'+k,[int(k=='Z')])[0]for k in AXES],**surface(v,mat))

def schedules(fx):
    refs=[];programs=[];lookup={}
    for tag,rows in fx.programs.items():
        e=rows[0]['element']
        for other in rows[1:]:
            for k in ('JointName','Offset','Rotation','Scale','Color','IsLanding'):
                assert e[k]==other['element'][k],(tag,k)
        ls=[i for row in rows for i in row['layer_ids']]
        assert len(ls)==len(set(ls))
        lookup[tag]=len(programs)
        programs.append(dict(tag=tagnum(tag),first=len(refs),count=len(ls),joint=attachment(e['JointName']),
            ground=e['IsLanding'],detach=e['RelationType']==1,level=e['RelationRotationAxis'],
            offset=vec(e['Offset']),rotation=radians(vec(e['Rotation'])),scale=vec(e['Scale']),
            color=pack_rgba([e['Color'][c]for c in 'rgba']),
            search=e.get('SearchDistance',0),interval=e.get('IntervalFrame',0),
            jitter=e.get('IntervalFrameAmplitude',0)))
        refs.extend(ls)
    assert len(set(refs))==len(fx.layers)
    lookup['150-10']=lookup['50-299']
    cue=[];tracks=[]
    for j in sorted(fx.jobs,key=lambda q:(q['bank'],q['slot'],q['key'])):
        tracks.append([(j['bank']<<16)|j['slot'],j['key'],len(cue),len(j['cues'])])
        for r in j['cues']:
            cue.append(dict(start=r['begin'],end=r['end'],program=lookup[r['tag']],joint=attachment(r['name']),
                           offset=r['offset'],rotation=radians(r['rot']),scale=r['scale']))
    assert len(set((k[0],k[1])for k in tracks))==len(tracks)
    print(len(tracks),'schedules',len(cue),'requests',len(programs),'programs',len(refs),'references')
    yield 'uint16_t lx_refs',refs
    yield 'LxProgram lx_programs',programs
    yield 'LxCue lx_cues',cue
    yield 'LxSequence lx_sequences',tracks
    yield 'int lx_shell_program',[lookup[fx.shells[j]] if j in fx.shells else -1 for j in range(1+max(fx.shells))]

def bake(run):
    fx=Effects(run)
    fx.report()
    assert any(v.num==182 and v.index==36 and v.enemy and 'Distortion' not in v.f for v in fx.layers)
    Atlas(fx).build()
    data=read(fx.dest/'surfaces.json')
    assert len(data['materials'])==len(fx.layers), 'Unexpected effect layer set'
    parts=[];nodes=[]
    specs=[layer(r,data['materials'][str(r.id)],parts,nodes)for r in fx.layers]
    assert all(0<=v['tile']<len(data['tiles']) for v in specs)
    assert all(0<v['maximum']<=8192 and v['loops']<4096 for v in specs)
    for mesh in parts:
        assert 0<=mesh['part']<mesh['parts']
        assert mesh['first']+2*mesh['parts']<=len(data['parts'])
    write(fx.dest/'program.json',specs)
    def table(kind,values):
        assert len(values)>0
        stride=32 if isinstance(values[0],int) else 1
        text=',\n'.join(','.join(map(literal,values[i:i+stride])) for i in range(0,len(values),stride))
        return 'static const '+kind+('' if kind.endswith(']')else '[]')+'={\n'+text+'\n};\n'
    source='// Generated from the local Switch EPV/EFX set. Private build only.\n'
    for kind,rows in geometry(data):source+=table(kind,rows)
    source+=table('LxMesh lx_meshes',parts)+table('LxNode lx_nodes',nodes)+table('LxLayer lx_layers',specs)
    for kind,rows in schedules(fx):source+=table(kind,rows)
    print('passes',Counter(v['pass'] for v in specs))
    print('bank',len(source),'bytes')
    (fx.dest/'luna_fx.inc').write_text(source,'ascii',newline='\n')

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('run')
    bake(check(p.parse_args().run))
