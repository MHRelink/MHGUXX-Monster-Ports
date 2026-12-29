from source import *
from file_handlers.rsz.inspection import scalar
import json
def tracks(obj):
    if isinstance(obj,dict):
        if 'properties' in obj and 'name' in obj and 'Track' in obj['name']:
            yield obj
        else:
            for v in obj.values(): yield from tracks(v)
    if isinstance(obj,(list,tuple)):
        for v in obj: yield from tracks(v)
def keyed(properties,prefix=''):
    """MHR stores event-only ticks under base params, including grip release."""
    for p in properties:
        path=prefix+p['name']
        if p['keys']:
            yield path,[[k['frame'],k['value'],int(k['interpolation'])] for k in p['keys']]
        yield from keyed(p['children'],path+'.')

def sequence_tracks(raw,row):
    """Retain the per-slot condition pages. Track order is local to each wrapper."""
    table=struct.unpack_from('<Q',raw,24)[0]
    index=row['index']
    root=struct.unpack_from('<Q',raw,struct.unpack_from('<Q',raw,16)[0]+index*8)[0]
    for scope,base,links in (('sequences',root,root+struct.unpack_from('<Q',raw,root+48)[0]),
                              ('overrides',0,struct.unpack_from('<Q',raw,table+index*72)[0])):
        for seq in row[scope]:
            wrapper=base+struct.unpack_from('<Q',raw,links+8*seq['position'])[0]
            start=base+struct.unpack_from('<Q',raw,wrapper+16)[0]
            listing=seq.get('tree',{}).get('children',[])
            assert len(listing)==seq['tracks'],(index,scope,len(listing),seq['tracks'])
            for j,t in enumerate(listing):
                _,*pages=struct.unpack_from('<7I',raw,start+j*28)
                if 'Track' in t['name']:yield t,pages

def catalog(run):
    folder,model,mt,body,atk=load(run)
    data=atk.file.rsz
    records={}
    for i,rs in enumerate(atk.file.request_sets):
        f=scalar(dict(data.parsed_elements[data.object_table[i]]))
        records[rs.info.field0]=dict(request=rs.info.id,group=rs.info.group_index,data=f)
    (run/'hits.json').write_text(json.dumps(records,ensure_ascii=False),encoding='utf8')
    for i,g in enumerate(body.file.groups):
        if i>=5:
            for n in g.shapes:
                print('geom',i,str(n.info.primary_joint_name_str),getattr(n.info,'secondary_joint_name_str',''),round(n.shape.radius*100))
    for bank,ml in mt.banks.items():
        doc=sb.describe_motion_list(ml.data,f'motion bank {bank}',motion_ids=list(ml.motions),detail='dump')
        rows={}
        for row in doc['motions']:
            if not row.get('supported'):continue
            events={}
            for t,pages in sequence_tracks(ml.data,row):
                props=dict(keyed(t['properties']))
                if props and any(pages):props['@filters']=pages
                if props:events.setdefault(t['name'].split('.')[-1],[]).append(props)
            slot=row['motion_id']
            rows[slot]=events
        (run/f'bank{bank}.json').write_text(json.dumps(rows,ensure_ascii=False,default=str),encoding='utf8')
if __name__=='__main__':catalog(check(sys.argv[1]))
