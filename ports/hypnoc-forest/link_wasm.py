"""Link the port's single Clang 18 wasm32 object when wasm-ld is unavailable.

This accepts just the static layout and relocation kinds used by main.c. It
keeps LLVM's function indices and segment ordering, reserves the first KiB,
omits zero-filled data and provides the stack, table and exported memory.
Use the SDK's usual wasm-ld for a general or multi-file build.
"""
from pathlib import Path

MAGIC=b'\0asm\x01\0\0\0'
BASE=1024
STACK=65536

class Reader:
    def __init__(self,data):
        self.data=data
        self.pos=0

    def take(self,n):
        assert 0<=n<=len(self.data)-self.pos
        self.pos+=n
        return self.data[self.pos-n:self.pos]

    def byte(self):
        return self.take(1)[0]

    def leb(self,signed=False):
        value=0
        for shift in range(0,35,7):
            byte=self.byte()
            value|=(byte&127)<<shift
            if byte<128:
                return value-(1<<(shift+7)) if signed and byte&64 else value
        raise ValueError('Invalid LEB')

    def blob(self):
        return self.take(self.leb())

    def done(self):
        return self.pos==len(self.data)

    def sections(self):
        while not self.done():
            tag=self.byte()
            yield tag,self.blob()

def num(n,signed=False):
    assert 0<=n<2**31
    if n<(64 if signed else 128):return bytes([n])
    return bytes([128+(n&127)])+num(n>>7,signed)

def padded(n):
    assert 0<=n<2**31
    return bytes([128+((n>>s)&127) for s in (0,7,14,21)]+[n>>28])

def blob(data):
    return num(len(data))+data

def constant(n):
    return b'\x41'+num(n,True)+b'\x0b'

def imports(data):
    r=Reader(data)
    funcs=[]
    env=set()
    for _ in range(r.leb()):
        start=r.pos
        module,name,kind=r.blob(),r.blob(),r.byte()
        if module==b'rm':
            assert kind==0 and name.startswith(b'rm_')
            r.leb()
            funcs.append(data[start:r.pos])
        elif module==b'env' and name not in env:
            env.add(name)
            if name==b'__linear_memory':
                assert kind==2 and r.byte()==0
                r.leb()
            elif name==b'__stack_pointer':
                assert kind==3 and r.take(2)==b'\x7f\1'
            elif name==b'__indirect_function_table':
                assert kind==1 and r.take(3)==b'\x70\0\0'
            else: raise ValueError(name)
        else: raise ValueError((module,name))
    assert r.done() and {b'__stack_pointer',b'__linear_memory'}<=env
    return num(len(funcs))+b''.join(funcs)

def memory(data):
    r=Reader(data)
    segments=[]
    offsets=[]
    top=BASE
    for _ in range(r.leb()):
        assert r.take(2)==b'\0\x41'
        addr=BASE+r.leb(True)
        assert r.byte()==11 and addr>=top
        raw=r.blob()
        offsets.append((addr,len(raw)))
        top=addr+len(raw)
        if any(raw): segments.append(b'\0'+constant(addr)+blob(raw))
    assert r.done()
    return offsets,num(len(segments))+b''.join(segments),((top+15)//16)*16+STACK

def symbols(data,offsets):
    r=Reader(data)
    assert r.leb()==2
    parts=dict(r.sections())
    assert set(parts)=={5,8}
    r=Reader(parts[8])
    result=[]
    for _ in range(r.leb()):
        kind,flags=r.byte(),r.leb()
        if kind==1:
            assert not flags&16
            r.blob()
            addr,length=offsets[r.leb()]
            delta,size=r.leb(),r.leb()
            assert delta+size<=length
            value=addr+delta
        elif kind in (0,2):
            value=r.leb()
            if not flags&16 or flags&64:r.blob()
            if kind==2:assert flags&16 and value==0
        else: raise ValueError(f'Unsupported symbol type {kind}')
        result.append((kind,value))
    assert r.done()
    return result

def relocate(data,syms,relocs,code_index):
    result=bytearray(data)
    r=Reader(relocs)
    assert r.leb()==code_index
    for _ in range(r.leb()):
        kind,offset,index=r.byte(),r.leb(),r.leb()
        target,value=syms[index]
        assert target=={0:0,3:1,4:1,7:2}[kind]
        if kind in (3,4):value+=r.leb(True)
        # LLVM also writes the provisional value to each five-byte slot.
        expected=value-BASE if target==1 else value
        assert result[offset:offset+5]==padded(expected)
        result[offset:offset+5]=padded(value)
    assert r.done()
    return bytes(result)

def link(src,dest):
    if not __debug__: raise ValueError('Run without -O')
    r=Reader(Path(src).read_bytes())
    assert r.take(8)==MAGIC
    sections={}
    custom={}
    for j,(tag,body) in enumerate(r.sections()):
        if tag==0:
            c=Reader(body)
            name=c.blob()
            assert name in (b'linking',b'reloc.CODE',b'producers',b'target_features') and name not in custom
            custom[name]=body[c.pos:]
        else:
            assert tag not in sections
            if tag==10:code_index=j
            sections[tag]=body
    assert set(sections)=={1,2,3,7,10,11,12}
    sections[2]=imports(sections[2])
    offsets,sections[11],stack=memory(sections[11])
    assert sections.pop(12)==num(len(offsets))
    syms=symbols(custom[b'linking'],offsets)
    sections[10]=relocate(sections[10],syms,custom[b'reloc.CODE'],code_index)
    sections[4]=b'\1\x70\1\1\1'
    sections[5]=b'\1\0'+num((stack+65535)//65536)
    sections[6]=b'\1\x7f\1'+constant(stack)
    assert sections[7][0]==3
    sections[7]=b'\4'+blob(b'memory')+b'\2\0'+sections[7][1:]
    Path(dest).write_bytes(MAGIC+b''.join(bytes([tag])+blob(body) for tag,body in sorted(sections.items())))
