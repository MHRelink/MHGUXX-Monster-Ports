"""Bind each MOT attack to the named physical profile. RCOL and MOT IDs are independent."""
from source import *
from file_handlers.rsz.inspection import scalar
from combat import Attacks, Volume, body_file
import json

# field0 is the external collision key, not the RSZ ordinal or geometry index.
# Keep only hunter contacts. The airborne-only rows use a separate GU gate.
SKIP={17,18,23,24,25,26,27,29,32,33,34,35,36,37,38,39,40,41,42,43,44,45,46,67,68,69,70,71,72,73,74,75,76}

def setup(run,model,attack,body,profile):
    key='enemy/em133/00/shell/collision/em133_00_shell_collider.rcol.20'
    path=run/'shell.rcol.20'
    if not path.exists():sb.write(path,sb.read_dump(sb.DUMP,[key])[key])
    shell=sb.Contacts(path,model,sb.TypeRegistry(str(sb.REGISTRY)))
    from params.shells import export
    export(run,shell.file)
    attack.units=body.units=88.
    tables=Attacks();index={}
    mapping={row.info.field0:row.info.id for row in attack.file.request_sets}
    assert len(mapping)==len(attack.file.request_sets)==74
    def add(src,ids):
        ids=tuple(sorted(set(ids)))
        if (src,ids) in index:return index[src,ids]
        fsrc=attack.file if src=='body' else shell.file
        volumes=[]
        for id in ids:
            rs=fsrc.request_sets[id]
            assert rs.info.id==id
            group=rs.info.group_index
            geom=fsrc.groups[group]
            if src=='body':
                volumes.extend(attack.group(group))
            else:
                radius=geom.shapes[0].shape.radius*88.
                volumes.append(Volume(7,None,radius,(0.,0.,0.),(0.,0.,0.)))
        # Prefer limb over peripheral contacts in the same GU strike.
        row_id=ids[0]
        rs=fsrc.request_sets[row_id]
        props=scalar(dict(fsrc.rsz.parsed_elements[rs.instance]))
        damage=props['_BaseDamage']+props['_BaseAttackElementValue']
        ice=props['_BaseAttackElement']==4
        roar=props['_DamageType']==16
        assert 0<=damage<=255 and (damage or roar)
        react={1:1,3:2,4:3,5:3,6:3,8:3,18:3,19:1}.get(props['_DamageType'],2)
        n=tables.add(rs.info.name,volumes,max(1,damage),react,min(props['_BasePiyoValue'],255),min(props['_Power'],255))
        row=tables.rows[n]
        row[12]=0x81 if ice else 1
        row[13]=(0 if props['_BaseDebuffValue']>=180 else 2 if props['_BaseDebuffValue']>0 else 64) if ice else 0
        row[26]=2;row[28]=6
        if props['_GuardableType']:row[8]=16
        if roar:
            row[2]=10;row[4]=0;row[6]=43;row[8]=16;row[12]=0
            row[26]=0;row[28]=9;row[29]=row[31]=0
        if props['_DamageType']==8:row[6]=31
        # Ordinary GU prone reaction, required for the local grip handoff.
        if src=='body' and ids==(20,):row[6]=2
        tables.metadata[-1].update(source=src,requests=ids,power=damage,element=props['_BaseAttackElement'],
                                   physical=props['_BaseDamage'],attribute=props['_BaseAttackElementValue'],
                                   blight=props['_BaseDebuffValue'])
        index[src,ids]=n
        return n
    for i in (0,1,2,3,4,7,8,9,10,11,12,13,14):add('shell',[i])
    groups=[(list(body.group(g)),z,p,0) for g,(z,p) in profile.BODY.items()]
    cam=body_file(groups)
    radius,=body.group(2)
    sensor=struct.pack('<8H7f',255,65535,0,0,0,0x12,0,0,radius.radius,0.,0.,0.,0.,0.,0.)
    blob=bytearray(cam[:-44]+sensor+cam[-44:])
    struct.pack_into('<I',blob,8,(len(blob)-60)//44)
    add.mapping=mapping
    add.data=tables.metadata
    return tables,add,cam,blob

def windows(add,bank,slot,ev,base):
    values=[]
    for track in ev.get('EnemyHitAttackTrack',[]):
        keys=track['_hitDataId']
        cont=track.get('_HidIdContinue',[])
        for i,(first,last) in enumerate(zip(keys[::2],keys[1::2])):
            a,id,_=first;b=last[0]
            rs=add.mapping[id]
            if id in SKIP:continue
            if id in (64,65,66):
                yield dict(start=base+int(a),stop=base+int(b),row=add('body',[rs]),channel=1,require_mask=16384)
                continue
            carry=bool(cont and cont[2*i][1])
            if carry:assert id==22 and base+a==0,(bank,slot,a,cont)
            values.append((int(a),int(b),id,rs,carry))
    for track in ev.get('Em133_00_CreateEmShell001Track',[]):
        for a,name,_ in track['_ShellID']:
            yield dict(start=base+int(a),stop=base+int(a)+6,row=add('shell',[{'Roar':2,'TransformRoar':12,'AwakeningRoar':3}[name]]))
    # Only simultaneous volumes occupy the same row. In particular 52 -> 62
    # retracts the claw tips, and 63 can start 23 frames before the thrust.
    groups=[]
    for a,z,key,index,carry in sorted(values):
        if not groups or a>=groups[-1][0]:
            groups.append([z,[]])
        group=groups[-1]
        group[0]=max(group[0],z)
        group[1].append((a,z,key,index,carry))
    for _,parts in groups:
        cuts=sorted({t for a,z,*_ in parts for t in (a,z)})
        strike=min(x[2] for x in parts)
        for a,z in zip(cuts,cuts[1:]):
            active=[index for start,end,_,index,_ in parts if start<=a<end]
            h=dict(start=base+a,stop=base+z,row=add('body',active))
            if len(cuts)>2 or strike==22:h['strike']=strike
            if any(x[4] for x in parts) and a==cuts[0]:h['carry']=True
            yield h
