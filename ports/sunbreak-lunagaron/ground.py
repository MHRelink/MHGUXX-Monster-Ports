"""Compile Sunbreak ground checks without baking a full fall loop into recovery."""
import json
import numpy as np
from monster_ir import Clip


def checks(run):
    rows=json.loads((run/'params/motions.json').read_bytes())
    ground,descent={},{}
    for r in rows:
        if r['category']!='Attack' or r['reachable'] is False:
            continue
        for exit in r['exit']:
            fields=exit['fields']
            if exit['condition']=='EnemyGroundCheck':
                assert fields['_EnableSafeLanding']
                table,value=ground,round(fields['_downLineLength']*88)
            elif exit['condition']=='Em133FallingGroundAdjustCheck':
                table,value=descent,round(fields['_CheckStartFrame'])
            else:
                continue
            for c in r['clips']:
                table[r['action'],c['bank'],c['slot']]=value
    return ground,descent


class Flight:
    def __init__(self,run,events,root):
        self.ground,self.descent=checks(run)
        from params.tuning import decode
        self.tune=decode((run/'params/em133_actiontune_data.user.2').read_bytes())
        self.events=events
        self.root=root
        self.values=[0.]
        self.phases=[]
        self.lines=['name\tair_motion\tfall_motion\tfrom\tcheck_after\tprobe\tpeak\tlanding']

    def lift(self,m,cache):
        # In GU a moving actor carries the bones, receiver and attack volumes
        # together. Subtract exactly the vertical component sent to the actor.
        air,fall=m.keys[-2:]
        clip,path=cache[air]
        k=self.root,1
        event=self.events[air[0]][str(air[1])]['EnemyFlyDieDamageStanceSetTrack'][0]
        start=int(event['_RangeTrackBaseParam._AdjustRange'][0][0])
        adjust=self.descent.get((m.action,*air),65535)
        down=self.ground[m.action,*fall]
        y=clip.tracks[k][:,1].copy()
        y[:start]=0
        y[start:]=np.maximum(y[start:],0)
        assert len(y)>start and np.isfinite(y).all()
        tracks=clip.tracks.copy()
        tracks[k]=tracks[k].copy()
        tracks[k][:,1]-=y
        cache=cache.copy()
        cache[air]=(Clip(clip.end,tracks),path)
        # During the original ground loop the root displacement is relative
        # to the end of the airborne motion. Keep only the local body offset.
        end,travel=cache[fall]
        if m.action==43:
            h=end.tracks[k][:,1].copy()
            lower=end.tracks.copy()
            lower[k]=lower[k].copy()
            lower[k][:,1]=0
            cache[fall]=(Clip(end.end,lower),travel)
        else:
            h=y[-1]+travel[:,1]
            # Flat MOT loops use the action's falling speed and acceleration.
            # A lower destination must not leave the model floating in place.
            if np.ptp(h)<.01:
                args=self.tune[4,m.action].get(1,{})
                v=args.get(3732848501,args.get(3748627462))
                gravity=args.get(337593221,args.get(3403465771))
                if v is None:
                    assert m.action==5030
                    # Scratch has no gravity settings. Continue the measured
                    # downward motion until GU finds the floor.
                    v=min(-1.,(y[-1]-y[-2])*60/88)
                    gravity=0
                seconds=np.arange(len(h))/60.
                h=y[-1]+88*(seconds*v+.5*gravity*seconds**2)
        if m.action==43:
            # Do not treat a descending spline as a flat fall at its apex.
            probe_begin=max(0,len(h)-1-next((i for i,z in enumerate(h[::-1]) if z>down),0))
        else:
            probe_begin=0
        frames={}
        for key,values,first,check,probe in [(air,y,start,adjust,0),(fall,h,0,probe_begin,down)]:
            frames[key]=(len(self.values),first,check,probe)
            self.values.extend(values)
        self.lines.append('\t'.join(map(str,(m.name,air,fall,start,adjust,down,round(max(max(y),max(h)),2),round(float(h[0]),2)))))
        return cache,frames

    def append(self,entry):
        self.phases.append(entry or (0,0,0,0))

    def finish(self,run):
        (run/'flight.tsv').write_text('\n'.join(self.lines)+'\n',encoding='utf8')
        print('Ground exits',len(self.lines)-1,'samples',len(self.values))
        return ['static const Lift lifts[]={',
                *['{%d,%d,%d,%d},'%r for r in self.phases],'};',
                'static const float heights[]={',
                *[','.join(f'{v:.5f}f' for v in self.values[i:i+12])+','for i in range(0,len(self.values),12)],'};']
