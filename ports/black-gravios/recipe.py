"""Black Gravios. Private variant of the Gravios template for Relink ABI 17."""
from pathlib import Path
import re
import ray
import projectile
import struct
import zlib
import numpy as np
from PIL import Image
import texture2ddecoder
import texwrite
from model import convert
from motions import rebuild
from burst import heat_cue, idle_cue
from vent import bank as sound_bank
from quest import GU, ROOT, EXT, member_list, arc, write, emit_quest
from pub_quests import encode, tower_recipe
from fourth_gen import apply

MOD = 'black-gravios'
LIBRARY = 'black_gravios'
VERSION = '1.0.0'


def source(stem):
    data = ROOT / '04_assets/MH4G romfs/000400000011D700/data'
    with (data / (stem + '.arc')).open('rb') as f:
        magic, version, count, _ = struct.unpack('<4sHHI', f.read(12))
        if (magic, version) != (b'ARC\0', 19):
            raise ValueError(stem)
        for name, kind, length, size, offset in struct.iter_unpack('<64s4I', f.read(80*count)):
            f.seek(offset)
            raw = f.read(length)
            payload = raw if len(raw) == size & 0x1fffffff else zlib.decompress(raw)
            if len(payload) != size & 0x1fffffff:
                raise ValueError('Short ARC member')
            yield name.partition(b'\0')[0].decode(), payload


def diffuse(ctr, gu):
    w = (struct.unpack_from('<I', ctr, 8)[0] >> 6) & 8191
    if ctr[13] != 12 or w not in (256, 512):
        raise ValueError('Expected ETC1A4')
    blocks = ctr[16 + 4*(ctr[8]&63):]
    rgb = bytearray()
    for y in range(w//4):
        for x in range(w//4):
            at = 64*((y//2)*(w//8) + x//2) + 16*(2*(y%2)+x%2)
            rgb.extend(blocks[at+8:at+16][::-1])
    img = Image.frombytes('RGBA', (w,w), texture2ddecoder.decode_etc1(bytes(rgb),w,w), 'raw','BGRA')
    native = texwrite.decode_tex(texwrite.parse_tex(gu))
    img = img.resize(native.size,Image.Resampling.LANCZOS)
    img.putalpha(native.getchannel('A'))
    return texwrite.encode_like(gu,img)


def scripts(data, group):
    n, offset = struct.unpack_from('<II',data,16+16*group)
    for i in range(n):
        size, start = struct.unpack_from('<II',data,offset+16*i)
        yield data[start:start+size]


def choose(match):
    branches, fallback = match[1].split(b'\x46\x02')
    for branch in branches.split(b'\x46\x01')[1:]:
        if branch[0] == 41:
            return branch[1:]
    return fallback


def commands(ctr, native):
    # Keep native environment entry points and GU-only scripts. Resolve the
    # CTR Gravios-family selector against the original species before packing.
    output = bytearray(native[:16]) + bytearray(21*16)
    resolved = 0
    for group in range(21):
        gu = list(scripts(native, group))
        old = list(scripts(ctr, group))
        table = len(output)
        struct.pack_into('<II',output,16+16*group,len(gu),table)
        output.extend(bytes(len(gu)*16))
        for i, script in enumerate(gu):
            if i < len(old) and not (group == 0 and i in (0,1,4)) and group != 20:
                script, n = re.subn(b'\x46\x00(?=\x46\x01)(.*?)\x46\xff',choose,old[i],flags=re.S)
                resolved += n
                if b'\x46\x00\x46\x01' in script or b'\x91\x00' in script:
                    raise ValueError(('unresolved 4G selector',group,i))
            struct.pack_into('<II',output,table+i*16,len(script),len(output))
            output.extend(script)
            output.extend(bytes(-len(output)%16))
    if resolved != 23:
        raise ValueError(('unexpected selector count',resolved))
    return bytes(output)


def tune(native):
    tables = {n.split('\\')[-1]: v for n,v in source('em_data') if v[:4]==b'etd\0'}
    base, variant = tables['em040'], tables['em041']
    result = bytearray(native)
    if struct.unpack_from('<I', native,56)[0] != 4400 or struct.unpack_from('<I', variant,16)[0]!=4600:
        raise ValueError('Gravios HP table')
    result[56:60]=variant[16:20]
    for start, dest, size in [(160,60,80),(244,142,80),(324,222,80),(740,856,12)]:
        if (base[start:start+size] if start != 740 else bytes.fromhex('96001217101510150d110d11')) != native[dest:dest+size]:
            raise ValueError(('Gravios table layout',start))
        result[dest:dest+size] = variant[start:start+size]
    return bytes(result)


def build(out, run):
    write(out/'INSTALL.md',Path(__file__).with_name('INSTALL.md').read_bytes())
    rom = out/'romfs/nativeNX'
    q = emit_quest(rom,261,12000261,'Black Gravios','黑铠龙',arena=True)
    path = rom/'loc/arc/quest/q12000261.arc'
    write(path,arc([(n,k,v[:19]+bytes([5])+v[20:] if k==EXT else v) for n,k,v in member_list(path)]))
    q = tower_recipe(rom,q,MOD)
    ctr = list(source('em041'))
    write(out/"vent.pcm",sound_bank(ctr))
    models = {n.endswith("_tail"):v for n,v in ctr if n.startswith("enemy") and v[:3]==b"MOD"}
    textures = {n[-4]:v for n,v in ctr if n.startswith('enemy') and n.endswith('_BM')}
    cmd, = (v for n,v in ctr if v.startswith(b'EMC\0'))
    clips = {int(n[-1]):v for n,v in ctr if v[:3]==b'LMT' and n[-1].isdigit()}
    bindings = {}
    members = []
    stock=list(member_list(GU/'arc/enemy/em005_00.arc'))
    members.extend(projectile.assets(ctr,stock))
    for name, kind, payload in stock:
        if payload[:3]==b"PEL":members.append((name,kind,payload))
        tag = payload[:3]
        slot = None
        if name.startswith('enemy\\em005\\em005_00\\mod\\'):
            if tag == b'MRL':
                payload = payload.replace(b'em005_00',b'em005_01')
            if tag == b'XFS':
                slot = 3
            if tag == b'MOD':
                slot = 1 if name.endswith('_tail') else 0
                payload = convert(models[bool(slot)],payload,bool(slot))
            if name.endswith(('_01_BM','_02_BM')):
                payload = diffuse(textures[name[-4]],payload)
            name = name.replace('em005_00','em005_01')
        elif tag == b'LMT' and re.search(r'em005_00_[0-4]$',name):
            bank = int(name[-1])
            slot = 4+bank
            payload = rebuild(clips[bank],payload,bank)
        elif tag == b'PEL' and name.endswith('em005_00c'):
            slot=16
        elif tag == b'PEL' and name.endswith('em005_00u'):
            payload,slot=ray.bind(payload,ctr,projectile.FX,projectile.FX_ALT),17
        elif tag == b'PSL' and name.endswith('em005_00_0'):
            payload, slot = idle_cue(payload), 18
        elif tag == b'PSL' and name.endswith('em005_00_2'):
            payload, slot = heat_cue(payload,clips[2]), 20
        elif tag == b'DTT':
            payload, slot = tune(payload), 33
        elif tag == b'EMC':
            payload, slot = commands(cmd,payload), 37
        if slot is not None:
            if slot in bindings:
                raise ValueError(('duplicate slot',slot,name))
            name = name.replace('em005_00','em005_01')
            bindings[slot] = name
        members.append((name,kind,payload))
    members.extend(ray.assets(source,ctr,stock))
    members.append(projectile.private_shell(stock))
    # Shared resources can be cached in either encounter order.
    original={(n.casefold(),k):v for n,k,v in stock}
    for name,kind,payload in members:
        key=name.casefold(),kind
        if key in original and payload!=original[key]:
            raise ValueError(('Modified shared Gravios resource',name,kind))
    if set(bindings) != {0,1,3,4,5,6,7,8,16,17,18,20,33,37}:
        raise ValueError(bindings)
    write(rom/'arc/enemy/em005_01.arc',arc(members))
    monster = dict(id=261,template=5,name='Black Gravios',
                   names=['グラビモス亜種','Black Gravios','Gravios noir','Schwarzer Gravios',
                          'Gravios nero','Gravios negro',None,'黑鎧龍','黑铠龙'],
                   resources=[dict(slot=s,path=n) for s,n in sorted(bindings.items())])
    write(out/'content.json',encode(apply(rom,monster,q)))
