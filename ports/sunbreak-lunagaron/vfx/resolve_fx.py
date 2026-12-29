"""Resolve the EPV group selection before converting Switch effects to GU scene data."""
from catalog_fx import Inputs,read,write,attachment,check
from pathlib import Path
from collections import Counter
from dataclasses import dataclass
import sys

@dataclass
class Layer:
    id:int
    path:str
    index:int
    name:str
    f:dict
    kind:str
    @property
    def data(self):
        return self.f[self.kind]
    @property
    def enemy(self):
        return 'efd_em133/' in self.path
    @property
    def num(self):
        return int(self.path.split('.')[-3][-4:])

def selected(doc,element):
    groups=doc['groups']
    if not groups:return set(range(len(doc['entries']))),'-'
    include={i for i in range(len(doc['entries']))} - {i for g in groups for i in g['indices']}
    levels=[t['GroupNameLv0'] for t in element['GroupNameParameters'] if t['Enable'] and t['GroupNameLv0']]
    # The local arena is dry ground. Never use the deep-water / lava / ice variants.
    if element['GroupInfoList'][0]['GroupTypeLv0'] in (1,2): levels.append('01_soil')
    key='&&&'.join(levels)
    rows=[g for g in groups if g['name']==key]
    if not rows:raise ValueError((element['v0'],key))
    for g in rows:include.update(g['indices'])
    return include,key

def ignore(name,f,kind):
    if not kind:return 'root'
    if kind=='TypeNoDraw' or name.lower().startswith(('dammy','dummy')):return 'control'
    # A combined-colour layer may also request distortion. Keep its visible
    # surface and omit the normal map and scene-colour sample in the shader.
    # The original impact sheet in 0182 (entry 36) has ゆがみ in its
    # name but uses Billboard3DTextureBlendCg and has no distortion stage.
    if 'Distortion' in f and any(x in name for x in
            ('ゆがみ','歪み','ディストーション/','ブラー','blur_impact')):return 'lens'
    return ''

class Effects:
    def __init__(self,run):
        self.run=run
        self.dest=run/'fx'
        self.sources=Inputs(run)
        self.scenes=self.sources.scenes(read(self.dest/'paths.json'))
        self.elements=read(self.dest/'providers.json')
        self.jobs=read(self.dest/'motions.json')
        self.shells={int(k):v for k,v in read(self.dest/'shells.json').items()}
        self.layers=[]
        self.refs={}
        self.excluded={}
        self.programs={}
        for tag,elements in self.elements.items():
            entries=[]
            for e in elements:
                path,=e['v0']
                path=path.lower()+'.2818730'
                doc=self.scenes[path].document
                indices,group=selected(doc,e)
                ids=[]
                for i in sorted(indices):
                    entry=doc['entries'][i]
                    f={a['type']:a['fields'] for a in entry['attributes']}
                    kinds=[k for k in f if k.startswith('Type') and k not in ('TypeMeshClip','TypeMeshExpression','TypeGpuBillboardExpression')]
                    assert len(kinds)<=1,(tag,i,kinds)
                    kind=kinds[0] if kinds else ''
                    name=entry['name']
                    reason=ignore(name,f,kind)
                    if reason:
                        self.excluded[path,i]=reason
                        continue
                    if (path,i) not in self.refs:
                        idx=len(self.layers)
                        self.refs[path,i]=idx
                        self.layers.append(Layer(idx,path,i,name,f,kind))
                        attachment(f['ParentOptions']['BoneName'])
                    ids.append(self.refs[path,i])
                if not ids:raise ValueError((tag,group,path))
                entries.append(dict(layer_ids=ids,group=group,element=e))
            self.programs[tag]=entries
    def report(self):
        info=dict(layers=[dict(id=v.id,file=Path(v.path).name,index=v.index,name=v.name,kind=v.kind)
                          for v in self.layers],groups={k:[(r['group'],r['layer_ids'])for r in ent]for k,ent in self.programs.items()},
                  excluded=[(Path(p).name,i,x)for (p,i),x in self.excluded.items()])
        write(self.dest/'layers.json',info)
        print('visible',len(self.layers),Counter(v.kind for v in self.layers))
        print('omitted',Counter(self.excluded.values()))
