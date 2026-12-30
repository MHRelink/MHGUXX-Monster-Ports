"""Export the Switch monster's MOTFSM2 play nodes, retaining branch keys and trees."""
from pathlib import Path
import json
import sys

if __package__:
    from .inputs import REGISTRY, inputs, enums
else:
    from inputs import REGISTRY, inputs, enums
from file_handlers.motfsm.graph_model import MotfsmGraph
from file_handlers.motfsm.motfsm_file import MotfsmFile
from file_handlers.motion.mhr.codec import MHR_MOTION_FORMAT_CODEC

FSM = "enemy/em133/common/motion_fsm/em133.motfsm2.43"
TREE = "enemy/em133/00/mot/em133_00_tree.motlist.528"


def branches(info, prefix=()):
    """EnemyPlayMotion indirect MotID, MultiMotID, direction and sequence references."""
    fields = {f.name: f for f in info.fields}
    if "_BankID" in fields:
        yield "/".join(prefix), fields["_BankID"].value, fields["_MotionID"].value
        return
    for key, field in fields.items():
        if field.is_array:
            for j, child in enumerate(field.children):
                yield from branches(child.resolve(), prefix + (str(j),))
        elif field.reference and field.value:
            label = key.lstrip("_").removesuffix("Info")
            part = () if key in ("_Id", "_MotInfo") else (label,)
            yield from branches(field.resolve(), prefix + part)


def catalog(run):
    local = inputs(run, [FSM, TREE])
    tree = MHR_MOTION_FORMAT_CODEC.parse(local[TREE].read_bytes(), label=local[TREE].name)
    trees = {entry.motion_id: entry.payload.value for entry in tree.slots if entry.payload}
    doc = MotfsmFile()
    doc.set_rsz_type_info_path(str(REGISTRY))
    doc.read(local[FSM].read_bytes())
    graph=MotfsmGraph(doc)
    nodes=graph.nodes
    opts=json.loads((run/'brain/action_option_data.json').read_bytes())
    options={(v['_ActCategory'],info['_ActionNo']):info['_OptionFlag']
             for typ,v in opts.values() if typ.endswith('.ActionCategoryInfo')
             for j in v['_ActionInfoList'] for info in (opts[str(j)][1],)}
    by_parent={}
    for i,child in enumerate(nodes):
        if child.parent!=0xffffffff and child.name=='Init':
            by_parent[doc.references.parent_index(child)]=i
    cats={'Normal':0,'Move':1,'Attack':4,'Damage':9}
    routes={}
    flags={'EnemyCatchOptionFlag','EnemyJumpOptionFlag','EnemyMoveOptionFlag','EnemyThreeMotionLoopTimerFlag'}
    def route(parent,cat,number):
        if parent in routes:return routes[parent]
        seen=set()
        opts=options.get((cats.get(cat),number),0)
        queue=[by_parent[parent]] if parent in by_parent else []
        while queue:
            i=queue.pop()
            if i in seen:continue
            seen.add(i)
            for e in graph.outgoing.get(i,[]):
                if e.kind!='state' or e.target is None:continue
                condition=doc.references.object_instance('conditions',e.condition)
                if condition is None:
                    queue.append(e.target);break
                kind=condition.class_name.split('.')[-1]
                if kind in flags or kind.endswith('.CatchFlag>') or kind=='CatchFlag>':
                    props={f.name:f.value for f in condition.fields}
                    if bool(opts&props['FlagType'])!=props['v2_Condition']:continue
                    queue.append(e.target);break
                queue.append(e.target)
        routes[parent]=seen
        return seen
    def transitions(index):
        for edge in graph.outgoing.get(index,[]):
            if edge.kind!='state':continue
            c=doc.references.object_instance('conditions',edge.condition)
            if c is None:yield dict(to=edge.target,condition='Next');continue
            fields={f.name:f.value for f in c.fields if not f.name.startswith(('v0_','v1_'))}
            for f in c.fields:
                if f.reference and f.value:
                    sub=f.resolve()
                    if len(sub.fields)==1 and sub.fields[0].name=='_hash':
                        fields[f.name]=sub.fields[0].value
            yield dict(to=edge.target,condition=c.class_name.split('.')[-1],fields=fields)
    types = enums()
    result = []
    for index, node in enumerate(nodes):
        path, owner = [], node
        while owner.parent != 0xffffffff:
            path.append(owner.name)
            owner = nodes[doc.references.parent_index(owner)]
        path.reverse()
        controls=[]
        for ref in node.actions:
            a=doc.references.action(ref.id_hash,ref.ex_id)
            if not a or 'EnemyCalcBlendRatioFrom' not in a.class_name:continue
            props={v.name:v.value for v in a.fields}
            if not props.get('v0_Enabled'):continue
            controls.append(dict(source=a.class_name.split('RatioFrom')[-1],
                values={k:v for k,v in props.items() if k in
                  ('_maxAngL','_maxAngR','_distanceType','_distMin','_distMax')}))
        for ref in node.actions:
            a = doc.references.action(ref.id_hash, ref.ex_id)
            if not a or not a.class_name.endswith(".EnemyPlayMotion"):
                continue
            f = {v.name: v for v in a.fields}
            if not f["v0_Enabled"].value:
                continue
            kind, name, *phase = path
            symbols = types.get(f"snow.enemy.em133.Em133Define.Em{kind}No", [])
            number = next((s["value"] for s in symbols if s["name"] == name), None)
            direct = (f["v3_BankID"].value, f["v4_MotionID"].value)
            play = f["_PlayType"].value
            # For PlayType=0 left/right fields may still hold stale values.
            refs = branches(f["_MotInfo"].resolve()) if play else [("", *direct)]
            clips = []
            for choice, bank, slot in refs:
                if slot in (0, 0xffffffff):
                    continue
                if bank == 50:
                    item = trees[slot]
                    for leaf in item.motion_references:
                        clips.append(dict(branch=choice, bank=leaf.bank_id,
                                          slot=leaf.motion_id, tree=slot, blend=item.name))
                else:
                    clips.append(dict(branch=choice, bank=bank, slot=slot))
            parent=doc.references.parent_index(node)
            available=route(parent,kind,number)
            result.append(dict(category=kind, action=number, name=name, phase="/".join(phase),
                               node=index, play_type=play, lr_select=f["_LrSelectType"].value,
                               direct=direct, clips=clips, controls=controls,
                               reachable=index in available if available else None,options=options.get((cats.get(kind),number)),
                               exit=list(transitions(index)),
                               speed=f["v5_Speed"].value, mirror=f["v7_Mirror"].value,
                               loop=f["_IsLoop"].value,
                               start=f["_StartFrame"].value if f["_EnableSetStartFrame"].value else None,
                               end=f["_EndFrame"].value if f["_EnableSetEndFrame"].value else None))
    return result


def emit(run):
    result = catalog(run)
    cache = Path(run) / "params"
    (cache / "motions.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), "utf8")
    with (cache / "motions.txt").open("w", encoding="utf8") as out:
        for r in result:
            labels = []
            for clip in r["clips"]:
                branch = clip["branch"]
                prefix = f"{branch}:" if branch else ""
                if "tree" in clip:
                    prefix += f"T{clip['tree']}:"
                labels.append(f"{prefix}{clip['bank']}/{clip['slot']}")
            print(r["node"], r["category"], r["action"], r["name"], r["phase"],
                  *labels, file=out)
    return result


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from source import check
    print(len(emit(check(sys.argv[1]))), "EnemyPlayMotion nodes")
