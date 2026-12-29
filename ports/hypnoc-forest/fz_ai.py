"""Read the reviewed PC em074, em078 and em082 field programs and convert its attack records. Never load the DLLs."""
from hashlib import sha256
from struct import pack, unpack_from, pack_into

SD = '69b65205b1f23a6989395cd811c414d410fe43d7acd3c33a565e2c564ad184f4'
HD = '95c580195f4080d2e9582c8c9df36abeb280476e088b6366583c5f138da8f301'


PROGRAMS = {
    # directory index, script, length, threshold pointer, expected microprogram hash
    74:(18,0x1743d38,388,0x18d0c50,'0e52f3aa14fbd37dede0cb846c1916774589fbba5e9a11fd2d9c7434d9889193'),
    78:(19,0x1743ec8,388,0x18d0c50,'4319c116ff431aea77d4ecbad396a9a2c510ad51c0d217095221850ac81b255a'),
    82:(20,0x1747120,610,0x18d0df0,'65b91bce1f348fb24597d5263a7daea7629692d802c73a6f744527f2270124a9'),
}


def selector(data, slots):
    pos = 0
    def expect(*values):
        nonlocal pos
        assert data[pos:pos+len(values)] == bytes(values), hex(pos)
        pos += len(values)
    weights = {}
    for state, name in enumerate(('angry', 'calm')):
        expect(0x35,state,0x83,0,4)
        weights[name] = []
        for band in range(1,6):
            expect(0x83,band,0x80,0)
            cases = data[pos]; pos += 1
            row = []
            for i in range(1,cases+1):
                expect(0x80,i)
                n = data[pos]; pos += 1
                expect(0x82,3)
                slot = data[pos]; pos += 1
                assert slot < slots and 1 <= n <= 32
                row.append([slot,n])
            assert sum(n for _,n in row)==32
            weights[name].append(row)
            expect(0x80,255)
        expect(0x83,255)
    expect(0x35,2,255,1)
    assert pos == len(data)
    return weights


def read(folder, checked, species=74):
    index, expected, size, threshold, digest = PROGRAMS[species]
    slots = 21 if species==82 else 12
    b = checked(folder/'mhfo.dll',SD)
    hd = checked(folder/'mhfo-hd.dll',HD)
    def u32(p): return unpack_from('<I',b,p)[0]
    def half(p): return unpack_from('<H',b,p)[0]
    pe = u32(60)
    assert b[pe:pe+4]==b'PE\0\0' and half(pe+24)==267
    base = u32(pe+52)
    sections = [unpack_from('<III',b,pe+24+half(pe+20)+40*i+12) for i in range(half(pe+6))]
    def ptr(p):
        r = u32(p)-base
        return next(file+r-rva for rva,n,file in sections if rva<=r<rva+n)
    def call(p,target):
        return b[p]==232 and p+5+unpack_from('<i',b,p+1)[0]==target
    def scalar(p): return unpack_from('<f',b,ptr(p))[0]
    def sample(p):
        assert b[p:p+2]==b'\xd9\x05' and scalar(p+2).is_integer()
        return int(scalar(p+2))
    def both(p,n):
        data = b[p:p+n]
        assert len(data)==n and data in hd, hex(p)
        return data

    # Map directory -> species -> field script and macro directory[3].
    maps = ptr(0x844cf6)
    desc = ptr(ptr(maps)+species*4)
    start = ptr(ptr(desc+4)+index*4)
    macro = ptr(desc+18*4)
    dist = ptr(ptr(0x838091)+species*40)
    aim = ptr(0x100b147)
    turn = ptr(0x1006803)
    assert (maps,start,dist,aim,turn)==(0x1a5aa08,expected,threshold,0x174df50,0x174df18)
    assert (desc,macro)==((0x1a19d08,0x1a19be8) if species==82 else (0x1a197f0,0x1a196f8))
    assert ptr(0x1004f5b)==PROGRAMS[74][1] and ptr(0x100682c)==turn
    script=both(start,size)
    assert sha256(script).hexdigest()==digest
    limits = unpack_from('<4f',both(dist,16))
    assert limits==((450,1000,2000,3000) if species==82 else (450,1000,2700,5000))
    pitches = [unpack_from('<Hh',b,aim+i*4) for i in range(11)]
    assert both(aim,48)[-4:]==bytes(4) and all(d==700+100*i and abs(a)<=90 for i,(d,a) in enumerate(pitches))
    turning = unpack_from('<HHIII',both(turn,28),12)
    assert turning==(16384,3641,114,5,6)
    # Follow PC group dispatches. 3:25 and 3:32 first request the normal follow-up slot.
    tables = [0x1012b5c,0x1012ce4,0x1012e78,0x10131f8]
    def handler(g,s):
        p=ptr(tables[g]+4*(b[0x10132e4+s] if g==3 else s))
        return next(i+5+unpack_from('<i',b,i+1)[0] for i in range(p,p+14)
                    if b[i] in (232,233) and 0x1005000 <= i+5+unpack_from('<i',b,i+1)[0] < 0x1010000)
    # Immediate clip operands in state order, not physical branch order.
    sites = {(3,0):[0x100a156],(2,3):[0x1007809,0x1007918,0x1007a22],(3,2):[0x100a1b3,0x100a37f],
             (3,28):[0x100b417],(3,27):[0x100b38c],(3,26):[0x100b193],(0,16):[0x1005bbf],
             (3,10):[0x100a468],(3,18):[0x100a4b8],(2,12):[0x1008bc3,0x1008b73],
             (3,33):[0x100b56c],(3,34):[0x100c05f]}
    sites.update({(3,35):[0x100c0b2,0x100c0f7,0x100c13e],(3,36):[0x100c2f5],
                  (3,37):[0x100c499,0x100c65f,0x100c78a],(3,38):[0x100c90a,0x100c953,0x100c98e]})
    macros=[]
    for slot in range(slots):
        p=ptr(macro+4*slot); steps=[]; a=p
        while b[a]==5 and len(steps)<2:
            assert b[a+3]==0
            steps.append(tuple(b[a+1:a+3])); a+=4
        assert b[a:a+2]==b'\xff\x02' and steps[:-1] in ([],[(1,3)])
        both(p,a+2-p)
        g,s=steps[-1]; first=handler(g,s)
        if (g,s) in ((3,25),(3,32)):
            branch = 0x100b0c7 if s==25 else 0x100b4fb
            assert first<branch<first+256 and b[branch]==106
            s=b[branch+1]; assert s in (26,33)
        action=handler(g,s); clips=[]
        if 15<=slot<=18:
            # Direction is an argument to the shared 110 + direction routine.
            entry=ptr(tables[g]+4*s)
            assert g==1 and action==0x1006d30 and b[entry:entry+2]==bytes([106,slot-15])
            assert call(entry+2,action) and b[0x1006de7:0x1006de9]==bytes([131,193]) and call(0x1006dfd,0x834760)
            clips=[b[0x1006de9]+b[entry+1]]
        elif slot==20:
            # 3:39 is a proximity wait. The follow-up is a group 1 move 14..16,
            # whereas the separate 3:41 is entered after the leap.
            assert action==0x100c9d0 and u32(0x100ca01)==30 and scalar(0x100ca35)==1000
            assert u32(0x100ca54)==3 and b[0x100ca68]==14 and call(0x100ca86,0x1020240)
            assert b[0x102073c:0x102073e]==bytes([106,1]) and call(0x1020742,0x835670)
            clips=[1]
        else:
            for at in sites[g,s]:
                assert action<=at<action+0x500 and b[at]==106 and any(call(i,0x834760) for i in range(at+2,at+40))
                clips.append(b[at+1])
        if slot==12:
            assert b[0x100c0cc]==2
            clips.insert(1,clips[0])
        # Motion IDs must not alias ordinary side steps or idle in a different chain.
        ids={12:[123,223,124,51],19:[212,213,102],20:[220]}.get(slot,clips)
        macros.append(dict(offset=hex(p),steps=steps,handler=hex(first),motion_handler=hex(action),clips=clips,ids=ids))
    assert len({x['ids'][0] for x in macros})==slots
    extra={}
    if species==82:
        assert handler(3,41)==0x100cb70
        follow=[]
        for at in (0x100cbd2,0x100ccde,0x100cd04,0x100cd2a):
            assert b[at] in (106,104) and any(call(i,0x834760) for i in range(at+2,at+19))
            follow.append(b[at+1] if b[at]==106 else u32(at+1))
        assert follow==[126,128,129,51] and call(0x100c836,0x1020a80) and b[0x100c835]==41
        assert b[0x100c197]==36 and call(0x100c198,0x1020a80)
        extra=dict(follow=follow,dance_follow=macros[13]["clips"][0],side_ends=[scalar(0x100c949),scalar(0x100c984)],
                   wait=dict(frames=2*u32(0x100ca01),radius=scalar(0x100ca35),branches=[macros[j]["clips"][0] for j in (16,17,18)]),
                   takeoff=sample(0x100c4c1),target_limit=scalar(0x100c3db),land_branch=sample(0x100c7e5),
                   follow_distance=scalar(0x100c801),drop=scalar(0x100c659))
        assert extra['side_ends']==[72,76] and extra['takeoff']==60 and extra['drop']==-50
    # PC movement profiles 2, 5, 14: piecewise linear Y and forward position, in animation samples.
    tracks={}
    for clip,at in [(18,0x1007826),(40,0x100a1cd),(52,0x1008bdd)]:
        assert b[at]==0xb1
        k=b[at+1]; curve=[]
        y=ptr(ptr(0x1021937)+k*4); z=ptr(0x1021a17)+k*4
        z=ptr(z) if u32(z) else None
        for j in range(64):
            t,h=unpack_from('<ff',b,y+j*8)
            if j and t==0: break
            u,f=unpack_from('<ff',b,z+j*8) if z else (t,0)
            assert t==u and (not j or t>curve[-1][0])
            curve.append([t,h,f])
        assert 2<=len(curve)<64 and curve[0]==[0,0,0]
        both(y,8*(j+1))
        if z: both(z,8*(j+1))
        tracks[clip]=curve
    # 18 -> 11: fall by (floor - Y)/30 each PC tick. 40 uses gravity past the target.
    descent=scalar(0x100793f); gravity=scalar(0x100a239)
    assert abs(30*descent-1)<1e-6 and gravity==-10 and scalar(0x10078f8)==tracks[18][-1][1]==800
    # Crossings at PC animation events. The grouped callbacks at 102 and 106 share a strike.
    hits={}
    for clip,sites_ in {17:[0x1015502],19:[0x1015908],36:[0x1015b0e,0x1015b33],40:[0x1015d25],41:[0x1015d6c],
                      57:[0x101688d,0x10168b2,0x10168d7],102:[0x10172ac],106:[0x10181d7,0x1018244],
                      108:[0x1018d79,0x1018d9e,0x1018dc3,0x1018de8],109:[0x1018fb0]}.items():
        event=ptr(0x101f42c+4*b[0x101f584+clip-3])
        hits[clip]=[]
        for p in sites_:
            assert event<p<event+256 and call(p,0x123e0f0) and b[p-3:p:2]==b'\x6a\x53'
            begin={0x10172ac:event,0x1018244:0x10181df}.get(p,p-39)
            for a in range(begin,p-5):
                if b[a:a+2]==b'\xd9\x05': hits[clip].append([sample(a),b[p-2]])
        hits[clip].sort()
    # The argument 42 at 103 is a field type, not a melee row. Follow its separate dispatch.
    assert call(0x100bd96,0x11dd840) and b[0x100bd91:0x100bd95]==bytes([106,42,106,34])
    field_at=sample(0x100bd77)
    for kind,site in [(25,0x11dbd3e),(26,0x11dbec9)]:
        assert ptr(ptr(0x11d9d45)+4*b[ptr(0x11d9d3e)+kind])==site
    assert b[0x11dbec2:0x11dbec4]==bytes([106,41]) and call(0x11dc16d,0x11dd5b0)
    assert b[0x11dbf3b:0x11dbf3d]==bytes([106,43]) and call(0x11dbf47,0x11dd5b0)
    midpoint=scalar(0x11dbf06)
    assert midpoint==scalar(0x11dbf20)==0.5
    field=ptr(ptr(0x11de1f5)); field_geo=ptr(0x11ddf73)
    assert field==0x16c5f78 and field_geo==0x1a0ee68
    field_rows=[]
    for kind,p in [(41,0x11de1d0),(42,0x11de1f1),(43,0x11de20c)]:
        entry=ptr(ptr(0x11dde89)+4*b[ptr(0x11dde82)+kind])
        assert entry<=p<=entry+6 and b[p]==106 and b[p+1]==kind+1
        field_rows.append(b[p+1])
    both(field+40*42,120)
    shots={}
    for clip,frame,p in [(17,0x101550a,0x101560b),(17,0x1015613,0x1015714),(52,0x10165d5,0x10166e1),
                         (105,0x1017d46,0x1017e37),(105,0x1017e3f,0x1017f40),(105,0x1017f48,0x1018049),
                         (108,0x100b1eb,0x100b2fc)]:
        assert call(p,0x11c7ec0) and b[p-8]==106 and u32(p-4)==34
        yaw=0 if clip in (52,108) or p==0x1017e37 else unpack_from('<h',b,p-19)[0]
        pitch=0 if clip==108 else u32(p-14)
        shots.setdefault(clip,[]).append([sample(frame),b[p-7],yaw,pitch])
    assert [s[2:] for s in shots[17]+shots[105]]==[[11469,9102],[-12014,9102],[0,3641],[-12378,3641],[9648,3641]]
    assert shots[52]==[[100,26,0,8192]] and shots[108]==[[108,25,0,0]]
    assert len(hits[102])==4 and len(hits[106])==5
    rows=sorted({row for group in hits.values() for _,row in group})
    extra_rows=[]
    if species==82:
        # Standard field program: the extra event group gated by quest flag 16
        # (rows 71, 72 and 104) belongs to an alternate encounter, not this one.
        events={110:[0x101902d],111:[0x10190f6],112:[0x10191db],113:[0x10192b5],
                122:[0x1019ac6,0x1019aeb],123:[0x1019d7a,0x1019d9f],124:[0x101a13a,0x101a206],
                125:[0x101a24f],126:[0x101a4b2],128:[0x101a4e9],129:[0x101a61d]}
        for clip,targets in events.items():
            entry=ptr(0x101f42c+4*b[0x101f584+clip-3])
            hits[clip]=[]
            for at in targets:
                assert entry<=at<entry+0x480 and call(at,0x123e0f0) and b[at-3:at:2]==bytes([106,83])
                time=b.rfind(bytes([217,5]),max(entry,at-40),at)
                assert time>=entry and any(call(i,0x8e2910) for i in range(time+6,at))
                hits[clip].append([sample(time),b[at-2]])
        extra_rows=sorted({row for clip in events for _,row in hits[clip]})
        assert extra_rows==list(range(45,54))
    body=ptr(ptr(0x123e498)); geo=ptr(0x123e536)
    shell=ptr(ptr(0x11c94df)); spheres=ptr(0x11ca9eb); types=ptr(0x11c9353)
    assert (body,geo,shell,spheres,types)==(0x16b1560,0x1a0d3d0,0x16c7e60,0x1a0ef80,0x16c99f0)
    both(body,40*108); both(shell,40*52); both(types,54)
    shell_rows=[half(types+2*i) for i in (25,26)]
    assert len(rows)==14 and shell_rows==[50,51]
    records=[(body,geo,k) for k in rows]+[(shell,spheres,k) for k in shell_rows]+[(field,field_geo,k) for k in field_rows]
    # Slots 14..18 stay fixed so shared projectiles always address their own rows.
    records += [(body,geo,k) for k in extra_rows]
    hde=bytearray(b'HDE\0\x21\x01\x16\x20'+pack('<II',len(records),0)); groups=[]
    for bank,shapes,k in records:
        p=bank+40*k
        if bank==field:
            assert half(p) in (1,6,10) and half(p+10)==148 and half(p+16)==k-12
        elif bank==body and k in (45,46):
            assert half(p+10)==148 and half(p+4)==0 and half(p+6) in (18,26)
        else: assert half(p)<2 and half(p+10) in (82,146)
        assert half(p+6) in (1,2,18,26) and b[p+15]==1 and half(p+4)<=60
        row=bytearray(32)
        # The two zero-power ground waves share GU's knockback reaction.
        reaction = 18 if half(p+6)==26 else half(p+6)
        pack_into('<HHHB',row,0,0,half(p+2)&~1,half(p+4),reaction)
        row[8]=32 if b[p+10]&128 else 0; row[11]=b[p+14]; row[29]=b[p+33]
        row[16]=u32(p+20); row[24]=u32(p+24); row[31]=3 if half(p+4)>=35 else 0
        if bank==body and k in extra_rows:
            row[8] |= 16 if half(p+10)&6==4 else 0
            if half(p+4)>=55: row[31]=4
        q=ptr(shapes+4*half(p+16)); group=bytearray()
        while half(q)!=65535:
            joint,kind=unpack_from('<HH',b,q)
            assert len(group)<4*48 and (joint<44 if bank==body else joint==(127 if bank==field else 126)) and kind<=1 and half(q+8)==0
            group.extend(pack('<HHH6x',65535 if joint>=126 else joint,65535,kind)+b[q+12:q+28]+bytes(4)+b[q+28:q+40]+bytes(4))
            q+=40
        assert group
        if group not in groups: groups.append(group)
        row[25]=groups.index(group); hde.extend(row)
    hts=bytearray(b'HTS\0\x15\x10\x13\x20'+pack('<II',len(groups),0)+bytes(8*len(groups)))
    for i,group in enumerate(groups):
        pack_into('<II',hts,16+8*i,len(group)//48,len(hts)); hts.extend(group)
    radii=[unpack_from('<f',groups[hde[16+i*32+25]],12)[0] for i in range(len(rows),len(rows)+5)]
    durations=[half(field+40*k+2) for k in field_rows]
    assert radii==[150,300,260,250,350] and durations==[20,80,120] and field_at==100
    # Only the shared ground pursuit handler stops turning below this distance.
    assert all(call(p,0xfa47a0) for p in (0x100a430,0x100b1e6,0x100b3ed,0x100b70e))
    near=u32(0xfa47bc); assert near==200
    pursuit=[[clip,lo,scalar(hi) if hi else 65535,u32(rate)*180/65536,0 if clip==18 else near] for clip,lo,hi,rate in [
        (18,scalar(0x1007883),0x100788c,0x1007866),(102,0,0x100a424,0x100a42c),
        (106,0,0x100b3d4,0x100b3e9),(108,0,0x100b1c8,0x100b1e2),(103,0,None,0x100b708)]]
    assert [x[2] for x in pursuit]==[114,24,60,60,65535]
    if species==82:
        assert scalar(0x1006db2)==14 and scalar(0x1006dbb)==80
        for move,lower,upper,at in [(112,14,80,0x1006dc2),(113,14,80,0x1006dc2),
                                    (212,0,72,0x100c92c),(213,0,76,0x100c967)]:
            assert b[at-1]==191 and call(at+4,0xfa47a0)
            pursuit.append([move,lower,upper,u32(at)*180/65536,near])
    info=dict(pc=SD,hd=HD,source=f'em{species:03}',directory=hex(desc),script_index=index,selector=hex(start),selector_sha256=sha256(script).hexdigest(),
              thresholds=limits,weights=selector(script,slots),macros=macros,aim=pitches,turn=turning,tracks=tracks,pursuit=pursuit,descent=descent,gravity=gravity,
              hits=hits,shots=shots,rows=rows,extra_rows=extra_rows,extra=extra,shell_rows=shell_rows,field_rows=field_rows,field_at=field_at,radii=radii,
              body=hex(body),shell=hex(shell),field=hex(field),durations=durations,midpoint=midpoint,end108=scalar(0x100b32a))
    return info,bytes(hde),bytes(hts)
