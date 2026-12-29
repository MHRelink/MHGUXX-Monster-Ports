"""Compile em100 COL endpoints, original motion windows and joint layers for Relink actions v1."""
from collections import defaultdict, Counter
from itertools import combinations
import json
import numpy as np
from scipy.spatial.transform import Rotation

import sources
import moves
import physiology as ph
from iceborne import Contacts
from monster_ir import Rig


def cf(n):
    n=float(n)
    if not np.isfinite(n):
        raise ValueError('non-finite source sample')
    s=format(n,'.8g')
    return s+('f' if '.' in s or 'e' in s else '.f')


def array(ctype, name, rows):
    return 'static const '+ctype+' '+name+'[]={\n'+''.join('    {'+s+'},\n' for s in rows)+'};\n'


def native_only(move, row):
    # The grab relies on GU's open-channel confirmation. The landing quake
    # is ground relative, roars need GU earplug logic. Riding/status loops
    # can be REACTION ticks on which the action API denies new attacks.
    return (move.startswith('RIDE_') or move=='PARALYSIS' or row['shell'] in (9,10)
            or row['nodes'] in ([47],[65]))


class Anchors:
    """A COL endpoint is a point in a moving joint's local axes, not a world offset.

    Store the offset as the bind translation of an unweighted child, so even
    transitional blends and airborne poses come from GU's actual matrices.
    Collinear interior points are exact convex combinations on the same bone.
    """
    def __init__(self, base, points):
        parents=list(base.parents)
        bones=list(base.local)
        self.controls=[]
        self.points=[]
        self.ids={}
        known={(j,ph.ZERO):i for i,j in enumerate(moves.WATCH)}
        groups=defaultdict(set)
        for j,p in points:
            groups[j].add(p)
            if j in moves.WATCH:
                groups[j].add(ph.ZERO)
        for j,pts in sorted(groups.items()):
            interior={}
            for a,b in combinations(sorted(pts),2):
                d=np.subtract(b,a)
                den=np.dot(d,d)
                for p in pts-{a,b}:
                    t=float(np.dot(np.subtract(p,a),d)/den)
                    if 0<t<1 and np.max(np.abs(a+d*t-p))<1.e-5:
                        if den>interior.get(p,(-1,))[0]:
                            interior[p]=(den,a,b,t)
            for p in sorted(pts-interior.keys()):
                if (j,p) not in known:
                    bone=j
                    if any(p):
                        local=np.eye(4,dtype='f4')
                        local[:3,3]=p
                        bone=len(bones)
                        bones.append(local)
                        parents.append(j)
                    known[j,p]=len(moves.WATCH)+len(self.controls)
                    self.controls.append(bone)
            for p in sorted(pts):
                _,a,b,t=interior.get(p,(0,p,p,0))
                if (j,p) not in points:
                    continue
                self.ids[j,p]=len(self.points)
                self.points.append((known[j,a],known[j,b],t))
        if len(self.controls)>48 or len(bones)>255 or len(self.points)>255:
            raise ValueError('COL anchors exceed Relink observation limits')
        self.rig=Rig(parents,np.asarray(bones,dtype='<f4'),base.by_id)


def compile_hits(folder,model,graph,profile):
    ctrl=graph['monsters'][0]['controller']
    rows=profile['rows']
    c=Contacts(folder/'collision/em100.col',model)
    shells=ph.effects(folder,model)
    ref=profile['source']
    if ctrl['watch_joints']!=moves.WATCH or len(ref)!=len(ctrl['moves']) or len(rows)!=ctrl['attack_rows']:
        raise ValueError('version mismatch between source timeline, rig and controller')
    used=set()
    events=[]
    ranges=[]
    changes=[]
    count=Counter()
    native=Counter()
    max_shapes=0
    # The original two-channel script skipped the short 06 mouth contacts
    # during a warning and the start of a full breath. The source shell COL
    # is elemental only. Attach it to the charge gate, never to a cold jaw.
    leak,=[r for r in rows if r['shell']==6]
    if leak['source']['power'] or leak['source']['elemental']!=5:
        raise ValueError('Changed mouth heat row')
    added=[]
    for index,(move,descriptor) in enumerate(zip(ctrl['moves'],ref)):
        name=descriptor['name']
        if index!=move['id'] or descriptor['id']!=index or move.get('hits',[])!=descriptor['hits']:
            raise ValueError(('legacy windows changed',name))
        keep=[]
        dynamic=[]
        for h in move.pop('hits',[]):
            row=rows[h['row']]
            if native_only(name,row):
                keep.append(h)
                native[row['name']]+=1
            else:
                dynamic.append(h)
        if name=='FIRE_SIGN' or name.startswith('FLAME_'):
            for mid,at,kind,stop in profile['shells']:
                if mid==index and kind==6 and not any(
                        h['row']==leak['row'] and h['start']==at for h in dynamic):
                    dynamic.append(dict(row=leak['row'],start=at,stop=stop,channel=1,exclude_mask=8))
                    added.append([index,at,stop])
        if keep:
            move['hits']=keep
        first=len(events)
        # Preserve the weak-first order for PR40 hosts, which prepend
        # contacts. PR43 also carries an explicit rank on each attack.
        # Intact and cut forms of the same swing share a hit latch.
        latches={}
        dynamic.sort(key=lambda x:(x['start'],rows[x['row']]['power']))
        for h in dynamic:
            row=rows[h['row']]
            kind=row['shell'] or 0
            req=h.get('require_mask',0)
            exc=h.get('exclude_mask',0)
            key=(h['start'],h['stop'],h.get('channel',0))
            latch=latches.setdefault(key,len(latches))
            if latch>=16 or not 0<=h['start']<h['stop']<=descriptor['frames']:
                raise ValueError((name,h))
            if kind and [index,h['start'],kind,h['stop']] not in profile['shells']:
                raise ValueError(('shell clock',index,kind,h))
            events.append((h['row'],h['start'],h['stop'],req,exc,latch))
            count[str(kind) if kind else 'body']+=1
            used.add(h['row'])
        for gates in (0,1,8,9):
            for hit in dynamic:
                n=sum(rows[h['row']]['volumes'] for h in dynamic
                      if h['start']<=hit['start']<h['stop'] and not gates&h.get('exclude_mask',0)
                      and (gates&h.get('require_mask',0))==h.get('require_mask',0))
                max_shapes=max(n,max_shapes)
        ranges.append((first,len(events)-first))
        if keep or dynamic:
            changes.append(dict(id=index,name=name,dynamic=dynamic,native=keep))
    if max_shapes>8 or len(events)>254:
        raise ValueError('more than one half of the slot pool can turn over in one tick')
    # Build only shapes actually used by the action path. Physical spheres
    # keep the same two endpoints. Breath sections use the live nozzle axis.
    primitives=[]
    descriptors=[]
    points=set()
    for i,r in enumerate(rows):
        start=len(primitives)
        shell=r['shell'] or 0
        if i in used:
            if shell:
                for vol in ph.shell_geometry(shell,shells[shell][0]):
                    primitives.append((None,None,vol.radius))
            else:
                for node in r['nodes']:
                    for vol in ph.volumes(c,c.by_node[node][1]):
                        a=vol.first,vol.start
                        b=(vol.second,vol.stop) if vol.second is not None else a
                        points.update((a,b))
                        primitives.append((a,b,vol.radius))
            if len(primitives)-start!=r['volumes'] or i!=r['row']:
                raise ValueError(('shape count',i))
        # HDE uses em100 physical + elemental power. Reserve rank 1 for
        # non-damaging wind and do not modify the underlying damage packet.
        power=r['source']['power']+r['source']['elemental']
        if power!=r['power'] or not 0<=power<255:
            raise ValueError(('unexpected em100 attack power',i,power))
        descriptors.append((start,len(primitives)-start,shell,power+1))
    if len(primitives)>255:
        raise ValueError('too many COL primitives')
    anchors=Anchors(moves.add_joints(model.rig),points)
    ctrl['actions']=True
    ctrl['observations']={'joints':anchors.controls}
    def nums(items):
        return [','.join(map(str,row)) for row in items]
    code=array('CollisionPoint','col_points',[f'{a},{b},{cf(t)}' for a,b,t in anchors.points])
    code+=array('CollisionShape','col_volumes',[
        f'{anchors.ids.get(a,0)},{anchors.ids.get(b,0)},{cf(radius)}' for a,b,radius in primitives])
    code+=array('CollisionRow','col_rows',nums(descriptors))
    code+=array('CollisionKey','col_keys',nums(events))
    code+=array('CollisionSpan','col_spans',nums(ranges))
    summary=dict(dynamic=len(events),native=sum(native.values()),by_type=dict(count),
                 native_types=dict(native),points=len(points),extra_joints=anchors.controls,
                 model_joints=len(anchors.rig.parents),max_shapes=max_shapes,volumes=len(primitives),
                 new_leaks=added,windows=changes)
    if len(added)!=10 or len(events)+summary['native']!=209:
        raise ValueError('Recheck the v0.7 hit and shell tables')
    return code,summary,anchors.rig


def curve(base,clip,joints):
    # Render actions right-multiply individual sampled matrices. Compute the
    # transform relative to the nearest *unaffected* ancestor, including the
    # movement of every affected parent. Do not rotate a child twice.
    parents=[p if p in joints else 255 for p in base.parents]
    local=Rig(parents,base.local,base.by_id)
    by_joint={}
    series=[]
    for j in joints:
        x=moves.matrix(local,clip.tracks,j,clip.end+1,by_joint)
        r=x[:,:3,:3].astype('f8')
        if not np.allclose(r.transpose(0,2,1)@r,np.eye(3),atol=.001):
            raise ValueError(('nonrigid layer',j))
        q=Rotation.from_matrix(r).as_quat()
        series.append(np.column_stack((q,x[:,:3,3])))
    return np.stack(series,axis=1)


def compile_layers(ref,rig,profile,motion):
    code=''
    for tag,joints,tracks in (
        ('nostril',[15,16,17,18,24,25,26,27],[('rise','6.21',36),('fall','6.22',37)]),
        ('fin',[*range(58,66),*range(115,119)],
            [('rise','6.1',48),('loop','6.2',150),('fall','6.3',30)])):
        code+='static const uint8_t '+tag+'_bones[]={'+','.join(map(str,joints))+'};\n'
        for name,key,end in tracks:
            c=moves.cached(ref,key)
            a=curve(rig,c,joints)
            if c.end!=end:
                raise ValueError((key,c.end))
            code+=array('LayerPose',tag+'_'+name,
                        ['{'+','.join(map(cf,v[:4]))+'},{'+','.join(map(cf,v[4:]))+'}'
                         for v in a.reshape(-1,7)])
    # MR breath has its own snout articulation in the second half.
    special=[]
    for m in profile['source']:
        keys=m['source']
        at=next((i for i,k in enumerate(keys) if k in ('6.268','6.269')),None)
        special.append(-1 if at is None else sum(motion[k]['frames'] for k in keys[:at]))
    code+='static const int16_t authored_nose[]={'+','.join(map(str,special))+'};\n'
    code+='static const uint8_t authored_fall[]={'+','.join(
        str(int(m['name'] in moves.ENDED)) for m in profile['source'])+'};\n'
    # The second clip of the regular breath changes state at local sample
    # 50. Its lead differs by facing. There is no equivalent key on MR 6.x.
    release=[]
    for m in profile['source']:
        off=0
        end=-1
        for k in m['source']:
            state=motion[k]['extra'].get('Em001Motion',{}).get('ブレスチャージ状態',[])
            for at,value in state:
                if value==5:
                    end=off+int(at)
            off+=motion[k]['frames']
        if (end>=0)!=m['name'].startswith('FLAME_'):
            raise ValueError(('charge release',m['name']))
        release.append(end)
    code+='static const int16_t charge_release[]={'+','.join(map(str,release))+'};\n'
    return code+quill_tracks(ref,profile)


def quill_tracks(ref,profile):
    """6.23/24 animate the tail cards. Their parents 94/95 never change.
    Only store exceptions to their resting rotations from the body bank.
    """
    joints=[*range(96,104),*range(107,115)]
    def track(k):
        c=moves.cached(ref,k)
        return np.stack([c.tracks[j,0] for j in joints],axis=1)
    up,down=track('6.23'),track('6.24')
    if len(up)!=9 or len(down)!=9:
        raise ValueError('unexpected quill layer')
    def equal(a,b):
        return np.max(1.-np.abs((a*b).sum(axis=2)))<1.e-6
    def packed(x):
        return np.rint(x.clip(-1,1)*32767).astype('<i2')
    poses=[packed(up),packed(down)]
    offsets={}
    spans=[]
    for m in profile['source']:
        t=0
        for k in m['source']:
            if k not in offsets:
                x=track(k)
                moving=not equal(x,x[0])
                offset=0
                if not equal(x,up[0]):
                    offset=sum(map(len,poses))
                    poses.append(packed(x if moving else x[:1]))
                offsets[k]=(offset,len(x),int(moving))
            offset,n,moving=offsets[k]
            if offset:
                spans.append((m['id'],t,t+n,offset,moving))
            t+=n
        if t!=m['frames']:
            raise ValueError(('quill timing',m['name']))
    code='static const uint8_t quill_bones[]={'+','.join(map(str,joints))+'};\n'
    code+=array('QuillSpan','quill_spans',[','.join(map(str,v)) for v in spans])
    code+='static const int16_t quill_poses[][4]={\n'
    for x in np.concatenate(poses):
        code+='    '+''.join('{'+','.join(map(str,q))+'},' for q in x)+'\n'
    return code+'};\n'
