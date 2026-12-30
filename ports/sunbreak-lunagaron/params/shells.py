"""Export selected ordinary shell positions and timers. RCOL external ID != index."""
from data import parse
import math

def export(run,collider):
    # There are duplicate stems under 001 and 008. The 011 parent emits
    # the ground-placed 008 unit, with 0.3 seconds of life rather than 3.
    def rows(bank,name,kind='move'):
        path=run/'rsz/enemy/em133/00/shell'/f'emshell{bank:03}'/'user_data'/kind
        return parse(path/f'{name}_{kind}.user.2')
    def properties(bank,data):
        p,=[v for k,v in data.values() if k==f'snow.shell.EmShell{bank:03}MoveParamUserData']
        return p
    def number(value):return f'{value:.6f}f'
    def point(v,radius,center):
        p=v['_posOfs'];theta=math.radians(v['_AngleY'])
        return '{%d,%s,%s,%s},'%(round(v['_time']*60),number((p['x']+math.sin(theta)*center)*88),
                                  number((p['z']+math.cos(theta)*center)*88),number(radius))
    out=['// All coordinates below are GU world units.']
    info={}
    for key,bank,name in [(0,8,'upper_crackunit'),(1,301,'blessmoonsault_bless'),(4,8,'blessmoonsault_ground'),
            (7,8,'spreadingfrostbless_unita'),(8,8,'armhammer_grounduplift'),(10,2,'spreadingfrostbless_front'),
            (11,301,'omnidirectionalfrostbless')]:
        row=collider.request_sets[key].info
        ids=next(iter(rows(bank,name,'hit').values()))[1]['_hitDataIDList']
        assert ids==[row.field0],(name,ids,row.field0)
        shape=collider.groups[row.group_index].shapes[0].shape
        move=properties(bank,rows(bank,name))
        radius=88*move['_scale']*shape.radius
        out.append(f'#define RADIUS_{key} {number(radius)}')
        out.append(f'#define LIFETIME_{key} {number(move["_lifeTime"]*60)}')
        info[key]=shape,move,radius
    assert round(info[0][1]['_lifeTime']*60)==18
    out.append('#define HAMMER_Z '+number(info[8][1]['_posOfs']['z']*88))
    out.append('#define ICE_SPEED '+number(info[1][1]['_shootSpeedZ']*88/60))
    out.append('#define BEAM_SPEED '+number(info[10][1]['_speedZ']*88/60))
    out.append('#define BEAM_RANGE '+number(info[10][1]['_beamLengthLimit']*88))
    out.append('#define FROST_Y '+number(info[11][0].start[1]*info[11][1]['_scale']*88))
    assert not info[11][1]['_isScaling']
    for name,key in [('upper_crack_reverse',0),('upper_crack',0),('spreadingfrostbless',7),('spreadingfrostblessright',7)]:
        bank=11 if key==0 else 303
        data=rows(bank,name)
        out.append('static const Child '+name+'[] = {')
        for idx in properties(bank,data)['_shellCreateParam']:
            v=data[str(idx)][1]
            if v.get('_ShellId',5)==6:continue   # UnitA_Dummy
            out.append(point(v,info[key][2],info[key][0].center[2] if key==0 else 0))
        out.append('};')
    (run/'shells.inc').write_text('\n'.join(out)+'\n','utf8')
