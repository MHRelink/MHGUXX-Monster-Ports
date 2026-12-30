"""Bank-local positioning for em100. Resolve inherited Wwise parameters per Sound object."""
import math


def get(n,key,default=None):
    f=next((p for p in n.iter("field") if p.get("name")==key),None)
    if f is None:
        if default is not None:return default
        raise ValueError(f"Missing {key} under {n.get('name')}")
    return float(f.get("value"))


class Spatial:
    def __init__(self,nodes):
        self.nodes=nodes
        self.points=[]
        self.profiles=[]
        self.indices={}
        self.sounds={}

    def for_sound(self,uid):
        # Wwise actions may skip over mixer nodes. Resolve the physical
        # ancestry, not the event/playlist call stack or the shared WEM.
        seen=set()
        current=uid
        while current and current in self.nodes:
            if current in seen:raise ValueError("Circular Wwise positioning parent")
            seen.add(current)
            node=self.nodes[current]
            if get(node,"bPositioningInfoOverrideParent",0):
                if get(node,"eSpatializationMode",0)!=1 or not get(node,"cbIs3DPositioningAvailable",0):
                    raise ValueError("Non-positional source in em100 combat graph")
                profile=int(get(node,"uAttenuationID"))
                if profile not in self.indices:
                    self.indices[profile]=len(self.profiles)
                    self.profiles.append(self.compile(self.nodes[profile]))
                self.sounds[uid]=profile
                return self.indices[profile]
            current=int(get(node,"DirectParentID",0))
        raise ValueError(f"Missing positioning parent of {uid}")

    def compile(self,n):
        if n.get("name")!="CAkAttenuation":raise ValueError("Bad Wwise attenuation ID")
        tables=[t for t in n.iter("object") if t.get("name")=="CAkConversionTable"]
        if len(tables)!=get(n,"NumCurves"):raise ValueError("Bad Wwise attenuation table")
        def curve(slot,scaling):
            index=int(get(n,f"curveToUse[{slot}]"))
            if index<0 and slot:return 0,0
            if index<0 or index>=len(tables):raise ValueError("Missing distance curve")
            t=tables[index]
            points=[(get(p,'From'),get(p,'To'),int(get(p,'Interp'))) for p in t.iter('object')
                    if p.get('name')=='AkRTPCGraphPoint']
            if (get(t,"eScaling")!=scaling or len(points)!=get(t,"ulSize") or not points or
                any(not (math.isfinite(x) and math.isfinite(y) and 0<=i<=9) for x,y,i in points) or
                any(b[0]<a[0] for a,b in zip(points,points[1:])) or
                any(not (-1<=y<=1 if scaling==2 else 0<=y<=100) for _,y,_ in points)):
                raise ValueError(f"Unsupported Wwise curve {slot}")
            start=len(self.points)
            self.points.extend(points)
            if len(self.points)>65535:raise ValueError("Too many acoustic points")
            return start,len(points)
        # Dry dB, spread, focus, low-pass, high-pass. Routing checks that
        # the two optional user sends use the same attenuation as dry.
        direct=curve(0,2)
        spread=curve(5,0)
        focus=curve(6,0)
        lp=curve(3,0)
        hp=curve(4,0)
        cone=(0.,0.,0.,0.,0.)
        if get(n,"bIsConeEnabled"):
            cone=tuple(get(n,k)for k in ("fInsideDegrees","fOutsideDegrees","fOutsideVolume","LoPass","HiPass"))
            if not (0<=cone[0]<cone[1]<=360 and -96<=cone[2]<=0):raise ValueError("Source cone")
        return *direct,*spread,*focus,*lp,*hp,*cone

    def report(self):
        return {"sources":len(self.sounds),"profiles":len(self.profiles),
                "points":len(self.points),"cones":sum(r[11]>0 for r in self.profiles),
                "spread":sum(r[3]>0 for r in self.profiles),"focus":sum(r[5]>0 for r in self.profiles)}
