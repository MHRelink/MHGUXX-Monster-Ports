"""Align authored first-phase variants for GU's two simultaneous motion layers."""
from pathlib import Path
import json
import numpy as np
from monster_ir import Clip


def align(clip, before, after):
    if before == after:
        return clip
    # Preserve exact endpoints. Correct the quaternion hemisphere before
    # interpolating between consecutive, already sampled 60 Hz rotations.
    q = np.linspace(0, before, after+1)
    left = q.astype(np.int32)
    right = np.minimum(left+1, before)
    t = (q-left)[:,None].astype('f4')
    out = {}
    for key, values in clip.tracks.items():
        a, b = values[left], values[right]
        if key[1] == 0:
            b = np.where((a*b).sum(1,keepdims=True)<0, -b, b)
        first = a + (b-a)*t
        if key[1] == 0:
            norm = np.linalg.norm(first,axis=1,keepdims=True)
            assert np.min(norm) > .9, key
            first /= norm
        out[key] = np.concatenate((first,values[before+1:])).astype('f4')
    return Clip(clip.end+after-before,out)


def synchronize(run, clips, nodes, proof, timeline, chunks, metadata):
    by = {m['name']:m for m in proof}
    group = {}
    seen = {}
    for v in json.loads((run/'bindings.json').read_bytes()):
        for col in range(4):
            names = list(dict.fromkeys(v['bound'][col::4]))
            a = by[names[0]]
            phase = chunks[metadata[a['id']][1]]
            if not phase[6]:
                continue
            assert phase[7] == len(names), (names,phase)
            first = {tuple(by[n]['clips'][0]):n for n in names}
            ctrl, keys = timeline.trees[names[0],tuple(a['clips'][0])]
            if ctrl['source']=='Angle':
                keys = sorted(keys,key=lambda k:abs(timeline.originals[k][1][-1,3]))
            assert set(first)==set(keys)
            ordered = tuple(first[k] for k in keys)
            group[ordered]=True
            for name in ordered:
                assert seen.setdefault(name,ordered)==ordered
    header=['static const PoseClock pose_clocks[N_MOVES]={']
    logs=['variants\tlast_samples\taligned_last\tprimary_first\tactive_hits']
    for names in group:
        rows = [by[n] for n in names]
        # Every motion in a tree shares everything after the first phase.
        assert len({str(m['clips'][1:]) for m in rows})==1
        assert len({m['first'] for m in rows})==1
        spans = [chunks[metadata[m['id']][1]][3] for m in rows]
        assert all(s>0 for s in spans)
        assert len({m['last_sample']-s for m,s in zip(rows,spans)})==1
        common=max(spans)
        assert not rows[0]['first'] or len(set(spans))==1
        ids=[m['id'] for m in rows]
        logs.append('\t'.join(map(str,('|'.join(names),','.join(map(str,spans)),common,rows[0]['first'],
                          sum(any(h['start']<=s for h in m['hits']) for m,s in zip(rows,spans))))))
        for m,old in zip(rows,spans):
            i=m['id']
            j,k=divmod(m['clip'],256)
            clips[j][k]=align(clips[j][k],old,common)
            node=nodes[i]
            def stamp(x):
                return x+common-old if x>old else round(x*common/old)
            assert node['id']==i and 'end' not in node and 'sustain' not in node
            for h in node.get('hits',[]):
                h['start'],h['stop']=stamp(h['start']),stamp(h['stop'])
                assert h['stop']>h['start']
            m.update(pose=ids,entry_last_source=old,entry_last_gu=common,
                     gu_start=list(map(stamp,m['start'])),gu_end=clips[j][k].end)
            header.append('[%d]={{%s},%d,%d,%d},'%(i,','.join(map(str,ids)),len(ids),old,common))
    header.append('};')
    (run/'pose_clocks.tsv').write_text('\n'.join(logs)+'\n',encoding='utf8')
    print('Pose layers',len(group),'trees',len(seen),'variants')
    return header
