"""Read a local Switch EPVC, motion tracks, EFX dependencies and shell USERs."""
from collections import defaultdict, Counter
from pathlib import Path
import csv, json, sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path[:0]=[str(HERE.parent),str(ROOT/'06_tools')]
from source import sb, BANKS, check
from data import parse
from sequence import enabled
from pose import NAMES, attachment
from sunbreak_fx import UvsFile, Scene, read_efx, document_data, MESH_VERSION

EPVC='vfx/provider/epv_em/epv_em133/epvc_0004_em133_00_0000.pfb.17'
# Keyed by actual emitter IDs, independent of damage-table rows.
SHELLS={0:(8,'upper_crackunit'),1:(301,'blessmoonsault_bless'),
        4:(8,'blessmoonsault_ground'),7:(8,'spreadingfrostbless_unita'),
        8:(8,'armhammer_grounduplift'),10:(2,'spreadingfrostbless_front'),
        11:(301,'omnidirectionalfrostbless')}
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,ensure_ascii=False,default=str),'utf8')
def read(p):
    return json.loads(p.read_bytes())

class Inputs:
    def __init__(self,run):
        self.root=run/'effectsrc'
        self.blobs={}
    def fetch(self,paths):
        names=set(paths)-self.blobs.keys()
        assert all(p==p.lower() and p.startswith(('vfx/','enemy/','item/','systems/')) and '..' not in p and ':' not in p for p in names)
        missing=sorted(k for k in names if not (self.root/k).is_file())
        if missing:
            for k,raw in sb.read_dump(sb.DUMP,missing).items():
                sb.write(self.root/k,raw)
        for k in names:self.blobs[k]=(self.root/k).read_bytes()
    def rsz(self,k):
        self.fetch([k])
        return parse(self.root/k)
    def scenes(self,paths):
        self.fetch(paths)
        docs={}
        depend=set()
        for p in paths:
            cache=self.root/(p+'.json')
            if not cache.is_file():write(cache,document_data(read_efx(self.blobs[p],p)))
            doc=read(cache)
            assert doc['version']==2818730,(p,doc['version'])
            docs[p]=doc
            for e in doc['entries']:
                for a in e['attributes']:
                    f=a['fields']
                    if a['type']=='TypeMesh' and f['MeshPath']:
                        depend.add(f['MeshPath'].lower()+'.'+str(MESH_VERSION))
                    if a['type']=='UVSequence' and f['UVSPath']:
                        depend.add(f['UVSPath'].lower()+'.7')
        self.fetch(depend)
        seqs={}
        for path in sorted(depend):
            if path.endswith('.uvs.7'):
                seqs[path]=UvsFile()
                seqs[path].read(self.blobs[path],7)
        self.fetch({t.path.lower()+'.28' for seq in seqs.values() for t in seq.textures if t.path})
        return {k:Scene(k,v,self.blobs,seqs) for k,v in docs.items()}

def vec(r):
    return [r[k] for k in 'xyz']

def providers(source):
    pc=source.rsz(EPVC)
    paths={v['ID']:pc[str(v['Data'])][1]['v1'].lower()+'.17' for k,v in pc.values()
           if k.endswith('.StandardDataSetting')}
    source.fetch(paths.values())
    result=defaultdict(list)
    for cid,path in paths.items():
        doc=source.rsz(path)
        root,=[v for c,v in doc.values() if c.endswith('.EPVStandardData')]
        for ref in root['Elements']:
            c,r=doc[str(ref)]
            assert c.endswith('EPVStandardData.Element')
            tag=str(cid)+'-'+str(r['ID'])
            # Element ID is not unique. Body fog and spine fog are distinct.
            lookup=lambda prop:[doc[str(i)][1] for i in r[prop]]
            row=dict(r)
            for k in ('GroupNameParameters','GroupInfoList','ExternParameters'):row[k]=lookup(k)
            row['Source']=path
            row['ElementIndex']=ref
            result[tag].append(row)
    return result

def landings(source):
    # EPVE uses an independent element namespace. In particular, its 200
    # and 201 differ from the ordinary 500-200 and 500-201 providers.
    pc=source.rsz(EPVC)
    data,=[v['Data'] for k,v in pc.values() if k.endswith('.ExpertDataSetting')]
    path=pc[str(data)][1]['v1'].lower()+'.17'
    tree=source.rsz(path)
    cfg,=[v for c,v in tree.values() if c.endswith('.EPVExpertAutoIsLandingData')]
    entries={}
    for idx in cfg['Elements']:
        kind,element=tree[str(idx)]
        assert kind.endswith('.AutoIsLandingElement')
        e=dict(element)
        for k in ('GroupNameParameters','GroupInfoList','ExternParameters'):
            e[k]=[tree[str(i)][1]for i in element[k]]
        tag='auto-'+str(e['ID'])
        assert tag not in entries and e['IsLanding'] and e['RelationType']==0
        assert e['NoHitAction']==0 and not e['TimerForceRequest']
        e.update(Source=path,ElementIndex=idx)
        entries[tag]=[e]
    assert 'auto-0' not in entries
    return entries

def effects(source):
    stems={i:f'enemy/em133/00/shell/emshell{bank:03}/user_data/effect/{stem}_effect.user.2'
           for i,(bank,stem) in SHELLS.items()}
    source.fetch(stems.values())
    rows={}
    for i,p in stems.items():
        doc=source.rsz(p)
        ref,=[r['_mainEffectList'] for c,r in doc.values() if '_mainEffectList' in r]
        elements=[doc[str(j)][1] for j in ref]
        item,=[r for r in elements if r['_enable'] and r['_containerID']==250]
        rows[i]=f"250-{item['_elementID']}"
    return rows

def motion(run):
    # Include the actual appended subgraph mask as well as the unfiltered plan.
    selectors=defaultdict(lambda:{0:0})
    for node in read(run/'moves.json'):
        for src in node['clips']:selectors[tuple(src)]
    with (run/'tracks.tsv').open(encoding='utf8') as f:
        for row in csv.DictReader(f,delimiter='\t'):
            k=(int(row['bank']),int(row['slot']))
            selectors[k][int(row['key'])]=int(row['mask'])
    tracks={n:read(run/f'bank{n}.json')for n in BANKS}
    seen=set()
    stats=Counter()
    for (bank,slot),options in sorted(selectors.items()):
        for key,mask in options.items():
            cues=[]
            for track in tracks[bank][str(slot)].get('VFXRangeTrack',[]):
                props=track['EffectId']
                # Page 3 holds state selectors independent of an ActionSpec.
                # Keep the lower index from the end-of-ice return as well.
                conditional=(bank==2 and slot in (671,676) and props[0][1] in
                             ('50-300','50-301','50-302','50-303') or
                             bank==4 and slot in (119,120) and props[0][1]=='50-304')
                if not conditional and not enabled(track,mask):continue
                for idx,(begin,tag,op) in enumerate(props):
                    if op!=1:continue
                    assert idx+1<len(props),(bank,slot,track)
                    end,stop,close=props[idx+1]
                    assert stop==tag and close==3 and begin<=end,(bank,slot,track)
                    def value(prop,default):
                        return next((v for f,v,_ in reversed(track.get(prop,[])) if f<=begin),default)
                    def coords(name,default):
                        return [value(name+'.'+a,default) for a in 'xyz']
                    req=dict(begin=begin,end=end,tag=tag,offset=coords('Offset',0.),
                             scale=coords('Scale',1.),rot=coords('Rotation',0.),
                             name=value('JointName',''))
                    if req not in cues:cues.append(req)
                    seen.add((bank,slot,tag,begin,end))
                    stats[tag]+=1
            for track in tracks[bank][str(slot)].get('EPVExpertAutoIsLandingRangeTrack',[]):
                if not enabled(track,mask):continue
                (begin,num,op),(end,last,close)=track['ElementId']
                assert (op,close)==(1,3) and num==last and begin<end
                # Three empty placeholders in the two head-sweep clips.
                # Their actual contact keys live on 0-123 instead.
                if not num:
                    assert bank==2 and slot in (173,193)
                    continue
                for prop,keys in track.items():
                    if prop in ('ElementId','@filters'):continue
                    assert keys[0][0]<=begin and len({v for _,v,_ in keys})==1,(bank,slot,prop)
                def xyz(name,base):
                    return [track.get(name+'.'+axis,[(0,base,1)])[0][1] for axis in 'xyz']
                tag='auto-'+str(num)
                req=dict(begin=begin,end=end,tag=tag,name=track.get('JointName',[(0,'',1)])[0][1],
                         offset=xyz('Offset',0.),scale=xyz('Scale',1.),rot=xyz('Rotation',0.))
                if req not in cues:cues.append(req)
                seen.add((bank,slot,tag,begin,end));stats[tag]+=1
            for ro in tracks[bank][str(slot)].get('Em133_00_CreateEmShell001Track',[]):
                if not enabled(ro,mask):continue
                prefix='_ShellTrackBaseParam._JointInfo.'
                for j,(t,kind,op) in enumerate(ro['_ShellID']):
                    if kind not in ('Roar','AwakeningRoar','TransformRoar'):continue
                    # Use the shell's provider at the authored joint. The normal
                    # roar has a shared track at the same time, with the same group.
                    tag='250-101' if kind=='AwakeningRoar' else '250-100'
                    end=next((v['end'] for v in cues if v['tag']=='500-101' and v['begin']==t),t+10)
                    cues=[v for v in cues if not (v['tag']=='500-101' and v['begin']==t)]
                    req=dict(begin=t,end=end,tag=tag,name=ro[prefix+'JointName'][j][1],
                             offset=[ro[prefix+'_Offset.'+a][j][1]for a in 'xyz'],
                             scale=[1.,1.,1.],rot=[0.,0.,0.])
                    if req not in cues:cues.append(req)
                    seen.add((bank,slot,tag,t,end));stats[tag]+=1
            yield dict(bank=bank,slot=slot,key=key,mask=mask,cues=sorted(cues,key=lambda a:a['begin']))
    print('active MOT slots',len(selectors),'unique ranges',len(seen),'requested',len(stats))

def scan(run):
    work=run/'fx'
    work.mkdir(exist_ok=True)
    src=Inputs(run)
    elements={**providers(src),**landings(src)}
    jobs=list(motion(run))
    shell=effects(src)
    requested={r['tag'] for t in jobs for r in t['cues']}
    # 4/164,165 contains an obsolete 150-10. No provider matches that ID.
    # Never replace it with an unrelated attack, or use the grapple/EX branch.
    assert requested-elements.keys()=={'150-10'},requested-elements.keys()
    selected=(requested & elements.keys()) | set(shell.values())
    selected.update(['150-60','150-61','150-500','1050-900','1050-901','250-100','250-101'])
    selected.update('1000-'+str(i) for i in range(1000,1007))
    # The two ordinary awakening poses 4/162,163 have the same 73..308
    # interval as the unresolved 4/164,165 reference and the same adjacent
    # 30..129 and 150..279 muzzle cues. Reuse just that frost layer.
    for slot in (162,163,164,165):
        group,=[p for p in jobs if p['bank']==4 and p['slot']==slot and not p['key']]
        assert {(c['tag'],c['begin'],c['end']) for c in group['cues']} >= {
            ('50-11',30,129),('50-10',150,279),('50-299' if slot<164 else '150-10',73,308)}
    selected.update('1050-'+str(i) for i in (1000,1010,1015,1025))
    chosen={k:elements[k] for k in sorted(selected,key=lambda s:tuple(map(int,s.replace('auto-', '65535-').split('-'))))}
    paths=sorted({p.lower()+'.2818730'for items in chosen.values()for r in items for p in r['v0']})
    write(work/'motions.json',jobs)
    write(work/'providers.json',chosen)
    write(work/'shells.json',shell)
    write(work/'paths.json',paths)
    print('programs',len(chosen),'files',len(paths),'shells',shell)
    scenes=src.scenes(paths)
    for sc in scenes.values():
        for bone in sc.document['bones']:attachment(bone['name'])
    for items in chosen.values():
        for r in items:attachment(r['JointName'])
    print('dependencies',Counter(k.split('.')[-2]for k in src.blobs))
    print('draw types',Counter(k for z in scenes.values()for _,a in z.layers()for k in a if k.startswith('Type')))
    print('max groups',max(len(z.document['groups'])for z in scenes.values()))
    print('max layers',max(len(z.document['entries'])for z in scenes.values()))
    return scenes

if __name__=='__main__':scan(check(sys.argv[1]))
