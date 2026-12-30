"""Resolve one ordinary FSM route per input foot, target side and blend pose.

Retain the source tree ID even if two trees share a MOT. The three pose
samples select whole skeletons. Locomotion interpolates their root curves.
"""
from collections import defaultdict
from itertools import product
import json

def expand(run,plan,spec,over,kinds,inherited):
    lookup=defaultdict(list)
    for r in json.loads((run/'params/motions.json').read_bytes()):
        if r['reachable'] is False:continue
        for k in {(p['bank'],p['slot']) for p in r['clips']}:
            lookup[r['category'],r['action'],k].append(r)
    routes={}
    cuts={}
    combos={}
    selectors=[]
    def select(r,side,foot,level):
        # C/D correspond to the paired two-legged idles. A/B are four-legged.
        leaves=[]
        for c in r['clips']:
            path=c['branch'].split('/')
            # QuickTurn4Leg has additional invalid-stance fallback trees.
            # Its action entry guarantees an A/B gait; C/D use QuickTurn2Leg.
            if r['category']=='Move' and r['action']==5004 and path[-1] in ('C','D'):continue
            if ('Right' in path and not side) or ('Left' in path and side):continue
            if path[-1] in ('A','B','C','D') and (path[-1] in ('B','D'))!=bool(foot):continue
            node=(c['bank'],c['slot'],c.get('tree'))
            if node not in leaves:leaves.append(node)
        assert 1<=len(leaves)<=3,(r['action'],r['node'],side,foot,leaves)
        return leaves[round(level*.5*(len(leaves)-1))]
    for v in spec:
        cat,act=v['category'],v['action']
        primary=v['bound']
        coords={}
        for tag in dict.fromkeys(primary):
            phases=[]
            for key in plan[tag].keys:
                row,=lookup[kinds[cat],act,key]
                phases.append(row)
            coords[tag]=phases
        # LRSelectType 0 uses the target, 1 keeps the last selected arm and
        # 4 faces the navigation target. Idle-only motions never change the arm.
        source=next((r['lr_select'] for r in coords[primary[0]] if r['play_type'] in (2,3)),None)
        assert source in (0,1,4,None)
        selectors.append(1 if source==1 else 2 if source is None else 0)
        bound=[]
        for level,foot,side in product(range(3),range(2),range(2)):
            tag=primary[side+(2 if level==2 else 0)]
            chosen=[select(r,side,foot,level) for r in coords[tag]]
            keys=[(bank,slot)for bank,slot,_ in chosen]
            rules=[]
            for bank,slot,tree in chosen:
                trees=inherited[bank,slot] if tree is None else [tree]
                props=v['clips']
                matches=[props[key] for key in [f'{bank}:{slot}',*[f'50:{t}'for t in trees]] if key in props]
                assert not matches or all(p==matches[0] for p in matches)
                rules.append(matches[0] if matches else {})
            if v['ow']:assert any(rules),(act,tag,keys)
            else:assert not any(rules)
            signature=(cat,act,tuple(chosen),str(rules))
            name=combos.get(signature)
            if not name:
                for n in dict.fromkeys([tag,*primary]):
                    if plan[n].keys==keys and n not in routes and over.get(n,[{}]*len(keys))==rules:
                        name=n;break
                if not name:
                    label=('R' if side else 'L')+str(foot)+str(level)
                    name=f'{tag}_V{label}'
                    assert name not in plan,(name,act)
                    plan[name]=plan[tag]._replace(name=name,keys=keys,action=act)
                    if any(rules):over[name]=rules
                routes[name]=[t for i,j,t in chosen]
                combos[signature]=name
                cuts[name]=[(r['node'],r['phase'])for r in coords[tag]]
            bound.append(name)
        v['bound']=bound
        v['lr_select']=source
    (run/'pose_routes.json').write_text(json.dumps(dict(trees=routes,phases=cuts),indent=1),'utf8')
    return selectors
