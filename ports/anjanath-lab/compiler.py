"""Compile em100's original combat THKs into a bounded, resumable decision graph.

The graph contains only checked indexes and data. No imported executable code.
Call, return, reset, repeat, predicates, weighted branches and parameters retain
their source order. Combat entry and exit banks are selected by the game adapter.
"""
from sources import *
from think import read
from collections import Counter


BANKS = (0,1,3,7,8,9,10,11,36,37,55)
RET,CALL,REPEAT,RESET,ACTION,RANDOM,FIN = range(0,-7,-1)


def parse_list(items):
    it=iter(items)
    def group(stops):
        seq=[]
        for s in it:
            tag=s.branch or s.chance
            if tag in stops:
                return seq,s
            if tag in (2,64):
                options=[]
                is_if=tag==2
                stop=(4,8)if is_if else(128,192,1)
                while True:
                    block,end=group(stop)
                    if end is None:
                        raise ValueError("unterminated conditional")
                    options.append((s,block))
                    if end.branch==(8 if is_if else 1):
                        break
                    s=end
                seq.append(("if" if is_if else "rng", options))
                if end.flow or end.fn not in (0,2) or end.action or end.ext!=-1 or end.local!=-1:
                    seq.append(("line",end))
            elif tag in (0,16):
                seq.append(("line",s))
            else:
                raise ValueError(f"orphan branch {s.text()}")
        return seq,None
    return group(())[0]


class Compiler:
    def __init__(self,folder):
        self.banks={b:read(folder,b) for b in BANKS}
        self.code=[]
        self.params=[]
        self.rng=[]
        self.offsets={}
        self.global_nodes={uid:i for i,(uid,_)in enumerate(self.banks[55])if uid}
        self.actions=set()
        self.conds=Counter()

    def add(self,*ins):
        self.code.append(list(ins))
        return len(self.code)-1

    def line(self,s,then,no,conditional=True):
        if s.flow not in (0,4,8,128):
            raise ValueError(s.text())
        if s.flow:
            then=self.add({4:REPEAT,8:RET,128:RESET}[s.flow],0,0,0)
        if s.branch==16:
            then=self.add(FIN,0,0,0)
        if s.ext!=-1 or s.local!=-1:
            if s.ext!=-1:
                if s.ext!=55 or s.local!=-1:
                    raise ValueError(s.text())
                ref=(55,self.global_nodes[s.foreign])
            else:
                ref=self.bank,s.local
            then=self.add(CALL,ref,0,then)
        if s.action:
            if s.args not in self.params:
                self.params.append(s.args)
            self.actions.add(s.action)
            then=self.add(ACTION,s.action,self.params.index(s.args),then)
        if conditional and s.fn not in (0,2):
            self.conds[s.fn]+=1
            then=self.add(s.fn,s.a,s.b,then,no)
        return then

    def block(self,body,after):
        for kind,v in reversed(body):
            if kind=="line":
                after=self.line(v,after,after)
            elif kind=="if":
                alt=after
                for test,block in reversed(v):
                    alt=self.line(test,self.block(block,after),alt)
                after=alt
            else:
                entries=[]
                for test,block in v:
                    if test.a<0 or test.fn not in (0,2):
                        raise ValueError(test.text())
                    if test.a:
                        dest=self.line(test,self.block(block,after),after,False)
                        entries.append((test.a,dest))
                n=sum(x[0]for x in entries)
                if n==0: continue
                after=self.add(RANDOM,len(self.rng),len(entries),n)
                self.rng.extend(entries)
        return after

    def compile(self):
        for b,nodes in self.banks.items():
            self.bank=b
            for i,(uid,lines) in enumerate(nodes):
                ret=self.add(RET,0,0,0)
                self.offsets[b,i]=self.block(parse_list(lines),ret)
        for row in self.code:
            if row[0]==CALL:
                row[1]=self.offsets[row[1]]
            if len(row)==4: row.append(0)
        if len(self.code)>65535 or any(r[0]<-6 or r[0]>32767 or not all(-32768<=x<=32767 for x in r[1:3])for r in self.code):
            raise ValueError("THK exceeds compact program")
        return self

    def emit(self,dest):
        def rows(typ,name,data):
            return f"static const {typ} {name}[] = {{\n"+"".join("{"+",".join(map(str,v))+"},\n"for v in data)+"};\n"
        out="// Generated privately from the local base-variant em100 THKs.\n"
        out+=f"#ifdef ANJA_DEBUG\n#define DEBUG_CATCH_NODE {self.offsets[0,72]}\n#endif\n"
        out+=rows("Operation","program",self.code)
        out+=rows("Weight","weights",self.rng)
        out+=rows("ActionParams","parameters",self.params)
        out+="static const uint16_t entrypoints[56] = {"+",".join(f"[{k}]={self.offsets[k,0]}"for k in BANKS)+"};\n"
        out+="static const uint8_t declared_actions[] = {"+",".join(map(str,sorted(self.actions)))+"};\n"
        write(dest/"program.inc",out.encode('ascii'))
        return dict(segments=sum(len(x)for nodes in self.banks.values()for _,x in nodes),
                    nodes={b:len(n)for b,n in self.banks.items()},instructions=len(self.code),
                    weighted_choices=len(self.rng),predicates={hex(k):v for k,v in self.conds.items()},
                    actions=sorted(self.actions))


if __name__=="__main__":
    run=Path(sys.argv[1])
    print(Compiler(run/"ice"/PREFIX).compile().emit(run/"gen"))
