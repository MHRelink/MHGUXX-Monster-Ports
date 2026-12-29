"""Player hold and slammed damage slots from the local Switch graph only."""
import json, sys
from source import ROOT, sb
import numpy as np


def compile_hold(run, sequence, catch, joint):
    cache = run/'hunter'
    cache.mkdir(exist_ok=True)
    graph_file = cache/'lsgraph.json'
    if not graph_file.is_file():
        sys.path.insert(0, str(ROOT/'01_plugins/mhw_ls_rebuild/runtime'))
        from source_flow import parse
        parse(cache)
    nodes = json.loads(graph_file.read_bytes())
    # These are the common root.hold and root.damage nodes in the player's
    # graph. No weapon-bank motion or weapon-specific resource is used.
    entries = [(994,1,108), (1001,1,111), (1021,6,1),
               (1221,1,116), (1222,1,117), (1224,1,118)]
    assert all(nodes[i][0].startswith('root.hold.' if i<1100 else 'root.damage.restraint_release_Slammed.')
               for i,_,_ in entries)
    assert any(t==367 and k=='HoldReleaseThrowType' and fields['_CheckType']==2
               for t,_,k,fields,*_ in nodes[1022][2])
    assert any(t==1222 and k=='IsGround' for t,_,k,*_ in nodes[1221][2])
    names = {1:'plc_damage_001.motlist.528', 6:'plc_mounting_006.motlist.528'}
    missing = ['player/mot/'+v for v in names.values() if not (cache/v).is_file()]
    if missing:
        for key, data in sb.read_dump(sb.DUMP, missing).items():
            (cache/key.split('/')[-1]).write_bytes(data)
    from build_animation_bank import BONE_MAP, convert
    banks = {bank:sb.MotionList((cache/file).read_bytes()) for bank,file in names.items()}
    bones = list(BONE_MAP)
    assert bones == [i for i in range(20) if i!=13]
    offsets = [sequence.observe(joint,*p) for p in ((0,0,0),(1,0,0),(0,1,0),(0,0,1))]
    assert max(offsets)<48
    assert [round(catch['_OffsetAngle.'+axis][0][1]) for axis in 'xyz']==[0,0,270]
    code = ['static const unsigned char hand_basis[]={'+','.join(map(str,offsets))+'};',
            'static const unsigned char human_bones[]={'+','.join(map(str,bones))+'};',
            'static const int16_t human_samples[][79]={']
    slices = []
    cursor = 0
    proof = ['graph_node\tstate\tbank\tslot\tsamples\tloop']
    for node,bank,slot in entries:
        state, actions, edges = nodes[node]
        p, = (v for k,v in actions if k=='PlayerPlayMotion2')
        assert (p['v3_BankID'],p['v4_MotionID'],p['v5_Speed']) == (bank,slot,1.)
        clip = convert(banks[bank],slot,fps=60)
        track = {(t['bone'],t['usage']):np.array(t['values']) for t in clip['tracks']}
        pos = track[0,1][:,:3]*100.
        assert np.all(np.isfinite(pos)) and abs(pos).max()<=24000
        quats = [track[j,0] for j in bones]
        assert all(abs(np.linalg.norm(q,axis=1)-1).max()<.001 for q in quats)
        rows = np.rint(np.column_stack([pos]+[q*32767 for q in quats])).astype('i4')
        assert rows.shape==(clip['frames'],79) and abs(rows).max()<=32767
        code.extend('{'+','.join(map(str,row))+'},' for row in rows)
        size = len(rows)
        slices.append((cursor,size-1,int(clip['loop'])))
        cursor += size
        proof.append(f"{node}\t{state}\t{bank}\t{slot}\t{size}\t{clip['loop']}")
    code+=['};','static const unsigned short human_parts[][3]={',
           *['{%d,%d,%d},'%s for s in slices],'};']
    (run/'hunter.inc').write_text('\n'.join(code)+'\n',encoding='ascii')
    (run/'hunter.tsv').write_text('\n'.join(proof)+'\n',encoding='utf8')
