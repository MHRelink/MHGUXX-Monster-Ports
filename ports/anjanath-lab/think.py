"""Iceborne THK v40 graph reader. Only the game's data is read, never executed.
Field order compared with the public Leviathon common/thk.py documentation.
"""
import struct
from dataclasses import dataclass
from collections import Counter
from pathlib import Path


@dataclass(frozen=True)
class Segment:
    chance: int
    flow: int
    branch: int
    fn: int
    a: int
    b: int
    ext: int
    foreign: int
    local: int
    action: int
    args: tuple
    misc: tuple

    def text(self):
        label = []
        if self.chance == 1:
            return "END"
        if self.branch:
            label.append({1:"]",2:"IF",4:"ELSE",8:"FI",16:"FIN"}.get(self.branch, f"?B{self.branch}"))
        if self.chance:
            label.append(("[%" if self.chance == 64 else "|%")+str(self.a))
        if self.fn not in (0,2):
            label.append(f"{self.fn:x}({self.a},{self.b})")
        if self.action:
            label.append(f"A{self.action}"+(str(self.args).replace(" ", "") if any(self.args) else ""))
        if self.local != -1:
            label.append("N"+str(self.local))
        if self.ext != -1:
            label.append(f"G{self.foreign}" if self.ext==55 else f"X{self.ext}.{self.foreign}")
        if self.flow:
            label.append({4:"loop",8:"ret",128:"reset"}.get(self.flow, f"?F{self.flow}"))
        if any(self.misc):
            label.append("attr("+",".join(f"{i}:{v}" for i,v in enumerate(self.misc) if v)+")")
        return " ".join(label)


def parse(path):
    b=path.read_bytes()
    sig,ver,num,_,palico,mon,top=struct.unpack_from("<4sHHIIQQ",b)
    if (sig,ver,palico,mon,top)!=(b"THK\0",40,0,0,32) or num>2048:
        raise ValueError("Expected em100 base species THK v40")
    nodes=[]
    for i in range(num):
        off,n,uid=struct.unpack_from("<QII",b,top+16*i)
        segs=[]
        for j in range(n):
            a=off+128*j
            flag,flow,branch,_=struct.unpack_from("4B",b,a)
            v=struct.unpack_from("<29i",b,a)
            segs.append(Segment(flag,flow,branch,v[2],v[3],v[8],v[10],v[11],v[12],
                                v[19],v[20:23]+v[24:26],v[4:8]+v[14:19]+v[23:24]+v[26:29]))
        if not segs or segs[-1].chance!=1:
            raise ValueError(f"Unexpected node end in {path} #{i}")
        nodes.append((uid,segs[:-1]))
    return nodes


def read(folder, bank):
    return parse(folder / f"data/em100_{bank:02d}.thk")


def summarize(folder, out):
    for bank in [0,1,3,7,8,9,10,11,13,15,18,20,29,36,37,55]:
        nodes=read(folder,bank)
        with (out/f"ai{bank}.txt").open("w",encoding="utf8") as w:
            for i,(uid,xs) in enumerate(nodes):
                print(f"N{i} G{uid} | " + "; ".join(x.text()for x in xs), file=w)


if __name__=="__main__":
    import sys
    out=Path(sys.argv[1])
    summarize(out/"ice/em/em100/00",out)
