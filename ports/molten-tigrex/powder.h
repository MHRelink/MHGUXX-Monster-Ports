/* MH4G 1.2 em080. Native mobile powder, shock wave and paired rock attacks. */
#ifndef MOLTEN_POWDER_H
#define MOLTEN_POWDER_H
#include <math.h>
#include "powder_factory.h"

typedef struct {
    uint32_t slot, shot, request, resource, owner;
    enum ShellKind kind;
} LiveCloud;
static LiveCloud clouds[12];

/* A GU shell pool entry is borrowed only. Never follow an old address after
 * the scene clears or if GU has already recycled that slot. */
static int cloud_valid(const RmHostApi *a,const LiveCloud *c) {
    if (!c->shot) return 0;
    uint32_t mgr=read32(a,0x1a92550);
    if (!mgr || read32(a,mgr+0x6d8c+4*c->slot)!=c->shot ||
        read32(a,c->shot)!=(radial_shell(c->kind)?0x19c0f94:0x19c0e18) ||
        read32(a,c->shot+0x136c)!=c->request ||
        read32(a,c->shot+0x1384)!=c->resource ||
        read32(a,c->request+12)!=c->owner) return 0;
    return read32(a,c->request+4)==(radial_shell(c->kind)?190u:189u) && !read32(a,c->request+8);
}

/* The contact belongs to the native projectile, not either of the two
 * direct melee channels. Require the exact receiver, reaction and packet. */
static int cloud_contact(const RmHostApi *a,uint32_t actor,uint32_t hunter,const uint8_t *p) {
    for (unsigned i=0;i<sizeof clouds/sizeof *clouds;i++) {
        const LiveCloud *c=clouds+i;
        if (!c->shot || c->kind==SHOCK || actor!=c->owner || !cloud_valid(a,c)) continue;
        uint32_t hit=c->shot+(radial_shell(c->kind)?0x1460:0x13a8);
        if (read32(a,hit+176)==hunter && read32(a,hit+12)==c->shot &&
            read32(a,hit+112)==actor && (read32(a,hit+16)&255)==2 &&
            (read32(a,hit+58)&255)==p[0x36] && (read32(a,hit+60)&255)==p[0x37] &&
            (read32(a,hit+74)&2) && (read32(a,hit+80)&65535)==10) return 1;
    }
    return 0;
}

static void retire_clouds(const RmHostApi *a,uint32_t actor) {
    for (unsigned i=0;i<sizeof clouds/sizeof *clouds;i++) {
        LiveCloud *c=clouds+i;
        if (!c->shot) continue;
        if (!cloud_valid(a,c)) {*c=(LiveCloud){0};continue;}
        if (c->owner==actor) continue;
        /* 5FA3A4 consumes a zero lifetime as the native end condition.
         * Cut only our projectile's active flag at death or zone exit.
         * GU owns all pool, effect and reference disposal. */
        const uint8_t off=0;
        const float done=0;
        a->guest_write_bytes(a,c->shot+0x13ad,&off,1);
        if(radial_shell(c->kind)) {
            /* Base01 uses two channels. 5FBD48 retires it when both
             * are off and 1614 has no independent duration left. */
            a->guest_write_bytes(a,c->shot+0x1465,&off,1);
            a->guest_write_bytes(a,c->shot+0x1614,&done,sizeof done);
        } else a->guest_write_bytes(a,c->shot+0x162c,&done,sizeof done);
        *c=(LiveCloud){0};
    }
}

typedef struct {
    uint16_t frame, heading;
    int16_t x, z;
} CloudCue;

/* 4G dispatch at 6FAC78 and 6FB65C. In particular, 7/68 and 7/75
 * reuse 522, but the former's 100-tick hold skips the initial ejections.
 * No ejection from 7/68..71 in the observed 11025 chain. */
static const CloudCue *cloud_schedule(uint16_t action,uint16_t clip) {
    static const CloudCue sweep[]={ {142,0x5000,200,-400},{180,0x7000,-500,-200},{0} };
    static const CloudCue bite[]={ {78,0x8000,-400,300},{88,0x8000,400,300},{0} };
    static const CloudCue double_bite[]={ {110,0x8000,400,400},{130,0x8000,-400,200},{0} };
    static const CloudCue roar[]={ {130,0x8000,400,400},{130,0x8000,-400,400},{0} };
    static const CloudCue forward[]={ {116,0x8000,400,0},{116,0x8000,-400,0},{0} };
    static const CloudCue land[]={ {46,0x8000,400,600},{80,0x8000,-400,400},{0} };
    static const CloudCue turn_l[]={ {128,0x8000,-300,1000},{138,0x8000,400,200},{0} };
    static const CloudCue turn_r[]={ {128,0x8000,300,1000},{138,0x8000,-400,200},{0} };
    static const CloudCue slash_l[]={ {66,0xc000,-300,310},{90,0x4000,260,160},{124,0xc000,-190,260},{0} };
    static const CloudCue slash_r[]={ {66,0x4000,300,310},{90,0xc000,-260,160},{124,0x4000,190,260},{0} };
    static const CloudCue sides[]={ {62,0x4000,270,360},{92,0xc000,-270,450},{128,0x4000,270,450},{0} };
    if (action==(1u|(28u<<8)) && clip==516) return sweep;
    if ((action&255)!=7) return NULL;
    unsigned slot=action>>8;
    switch (slot) {
    case 0: case 88: return clip==516?sweep:NULL;                      /* 6F2914 */
    case 1: return clip==513?bite:NULL;                                 /* 6F2B98 */
    case 2: case 3: case 5: return clip==514?double_bite:NULL;          /* 6F2DD8 */
    case 13: case 45: case 46: case 47: case 66: case 80: case 81:
    case 82: case 84: case 85: return clip==524?roar:NULL;             /* 6F37A8 */
    case 15: case 87: return clip==521?forward:NULL;                    /* 6F42E0 */
    case 20: case 40: case 41: case 60: case 61: return clip==40?land:NULL;
    case 43: return clip==546?turn_l:NULL;                              /* 6F7888 */
    case 44: return clip==547?turn_r:NULL;
    case 48: case 62: case 64: return clip==527?slash_l:NULL;          /* 6F7C14 */
    case 49: case 63: case 65: return clip==528?slash_r:NULL;
    case 50: case 51: case 52: case 53: case 54: case 55:
    case 57: case 74: case 75: return clip==522?sides:NULL;            /* 6F8224 */
    default: return NULL;
    }
}

static void launch_shell(const RmHostApi *a,uint32_t actor,const float pos[3],
                         uint16_t heading,uint16_t pitch,uint16_t serial,enum ShellKind kind) {
    unsigned index=0;
    while(index<sizeof clouds/sizeof *clouds && clouds[index].shot)++index;
    if (index==sizeof clouds/sizeof *clouds) return;
    for(unsigned i=0;i<3;++i) if (!(pos[i]>=-100000 && pos[i]<=100000)) return;
    uint32_t shot=emit_shell(a,actor,pos,heading,pitch,serial,kind);
    if (!shot) return;
    uint32_t slots[144],mgr=read32(a,0x1a92550);
    if (!mgr || a->guest_read_bytes(a,mgr+0x6d8c,slots,sizeof slots)) return;
    for(unsigned j=0;j<144;j++) if(slots[j]==shot) {
        clouds[index]=(LiveCloud){j,shot,read32(a,shot+0x136c),read32(a,shot+0x1384),actor,kind};
        break;
    }
}

/* 6FFBCC applies scale, roll, pitch and yaw to the local spawn point.
 * Flight is level. Its speed and radius are not multiplied by body size. */
static void launch_cloud(const RmHostApi *a,uint32_t actor,const CloudCue *cue) {
    float pos[3],scale;
    int32_t rot[3];
    uint32_t state=read32(a,actor+0x1428);
    /* The root model has a quaternion at +50. Only the enemy state
     * exposes the signed 16-bit-turn angles used by GU 5F98E4. */
    if (!state || a->guest_read_bytes(a,state+0x40,pos,sizeof pos) ||
        a->guest_read_bytes(a,state+0x50,rot,sizeof rot) ||
        a->guest_read_bytes(a,actor+0x60,&scale,4) || !(scale>0 && scale<=4)) return;
    const float unit=6.283185307179586f/65536.f;
    float roll=(int16_t)rot[2]*unit, pitch=(int16_t)rot[0]*unit, yaw=(int16_t)rot[1]*unit;
    float x=scale*cue->x, y=scale*50.f, z=scale*cue->z;
    float dx=x*cosf(roll)-y*sinf(roll),dy=x*sinf(roll)+y*cosf(roll);
    float dz=dy*sinf(pitch)+z*cosf(pitch);
    pos[0]+=dx*cosf(yaw)+dz*sinf(yaw);
    pos[1]+=dy*cosf(pitch)-z*sinf(pitch);
    pos[2]+=dz*cosf(yaw)-dx*sinf(yaw);
    uint16_t serial=(uint16_t)read32(a,state+2456+52);
    launch_shell(a,actor,pos,(uint16_t)(rot[1]+cue->heading),0,serial,CLOUD);
}

/* In MH4G, 6F36B8 and 6F73CC issue a pair with the SAME serial. The
 * near hit is a 350-radius capsule at the animated joint. 6FCF9C and
 * 6FF7CC launch the projectile 40 local units up that joint's Y axis.
 * GU 73AAD8/73AB30 map the same 40/50 joint IDs to rotation and origin.
 * All damage, blast, guarding and hit arbitration stay with the engine. */
static void throw_pair(const RmHostApi *a,uint32_t actor,uint16_t action,
                       uint16_t clip,float before,float frame) {
    static uint32_t armed;
    static uint16_t pair;
    if (action==0 || (action!=0x3a07 && action!=0x3b07) ||
        (action==0x3a07 ? clip!=517 : clip!=538 && clip!=539)) {
        armed=0;
        return;
    }
    unsigned onset=clip==539?68:70;
    unsigned throw_at=onset+(clip==517?0:4);
    int blast=before<onset && frame>=onset;
    int rock=before<throw_at && frame>=throw_at;
    if (!blast && !rock) return;
    unsigned joint=clip==539?40:50;
    uint32_t map=read32(a,actor+0x498),joints=read32(a,actor+0x494),state=read32(a,actor+0x1428);
    uint32_t mgr=read32(a,0x1a92550);
    if (!map || !joints || !state || !mgr || read32(a,actor+0xcac8)!=189 ||
        read32(a,mgr+28+4*189)) return;
    uint8_t idx;
    if(a->guest_read_bytes(a,map+joint,&idx,1) || idx==255) return;
    float bone[3],axis[3],target[3];
    int32_t rot[2];
    if(a->guest_read_bytes(a,joints+160*idx+0x40,bone,sizeof bone) ||
       a->guest_read_bytes(a,joints+160*idx+0x20,axis,sizeof axis) ||
       a->guest_read_bytes(a,state+0x50,rot,sizeof rot) ||
       a->guest_read_bytes(a,state+0x1d0,target,sizeof target)) return;
    if (blast) {
        /* Same serial allocator as native GU attack setup (368990).
         * Never increment or rewrite a monster's melee channels. */
        uint32_t mgrp=read32(a,0x1a38d9c),hits=read32(a,mgrp),id=65535;
        armed=0;
        if(!hits || a->guest_call(a,0x36b920,&hits,1,&id) || id>=60000) return;
        pair=(uint16_t)id;armed=actor;
        launch_shell(a,actor,bone,(uint16_t)(rot[1]+(clip==539?-8192:8192)),
                     (uint16_t)rot[0],pair,MUZZLE);
    }
    if (rock && actor==armed) {
        armed=0;
        float dx=target[0]-bone[0],dz=target[2]-bone[2];
        float turn=atan2f(bone[1]-target[1],sqrtf(dx*dx+dz*dz))*(65536.f/6.283185307179586f);
        if (!(turn>=-16384.5f && turn<=16384.5f)) return;
        int32_t pitch=(int32_t)turn,base=(int16_t)rot[0];
        if (pitch-base < -8192) pitch=base-8192;
        for(unsigned i=0;i<3;i++) bone[i]+=40*axis[i];
        launch_shell(a,actor,bone,(uint16_t)rot[1],(uint16_t)pitch,pair,BOULDER);
    }
}

static void update_clouds(const RmHostApi *a,uint32_t actor,uint16_t clip,float frame) {
    static uint32_t prev_actor;
    static uint16_t prev_action,prev_clip;
    static float before,prev_timeout;
    /* frame() has already matched quest, live room, local player and
     * species. A zero actor retires every tracked attack from that room. */
    retire_clouds(a,actor);
    if (!actor) {prev_actor=0;throw_pair(a,0,0,0,0,0);return;}
    uint16_t action=(uint16_t)read32(a,actor+0x73e0);
    /* 11025 t149161..62. Expiry clears both rage bars before this move
     * ends. GU 2C9818 queues that change until the next move. Call only
     * GU's meter reset, preserving the queued exit, current motion speed,
     * and the existing per-action emission latch. No new tier is forced. */
    uint32_t state=read32(a,actor+0x1428);
    float timeout=0;
    if (state && (read32(a,state+0x518)&255)==2 &&
        !a->guest_read_bytes(a,state+0x514,&timeout,sizeof timeout) &&
        prev_actor==actor && timeout==0 && prev_timeout>0 && prev_timeout<=8 &&
        (read32(a,actor+0x1408)&0x14000)==0x4000 &&
        (read32(a,actor+0x73dc)&255)==1 && !(read32(a,state+0x520)&255)) {
        const uint32_t reset[]={actor,0};
        powder_call(a,0x2ba874,reset,2);
    }
    prev_timeout=timeout;
    if (prev_actor==actor && action==prev_action && clip==prev_clip &&
        frame>before && frame-before<=8) {
        /* MH4G 11025, independent 5/1 at the actor origin. The rare form's
         * GU shell01 already encodes delay 14, duration 10, power 0,
         * reaction 6 and radius 600. Neither 25 nor 524 emits this wave. */
        unsigned at=action==0x607 && clip==28 ? 18 : action==0x407 && clip==520 ? 14 : 0;
        if (at && before<at && frame>=at) {
            float pos[3],ground;
            if (!a->guest_read_bytes(a,state+0x40,pos,sizeof pos) &&
                !a->guest_read_bytes(a,state+0x5b4,&ground,4) && pos[1]<=ground+900.f)
                launch_shell(a,actor,pos,0,0,65535,SHOCK);
        }
        throw_pair(a,actor,action,clip,before,frame);
        const CloudCue *cue=cloud_schedule(action,clip);
        /* GU 1023B38 latches the rare form's tier on action entry. 4G
         * t149162 drops tier 2 mid-roar, t149193 still emits both shots. */
        if (cue && (read32(a,read32(a,actor+0xcac0)+0x2e)&255)==1)
            for(;cue->frame;cue++)
                if (before<cue->frame && frame>=cue->frame) launch_cloud(a,actor,cue);
    } else if (actor!=prev_actor || clip!=prev_clip || action!=prev_action ||
               frame<before || frame-before>8) throw_pair(a,0,0,0,0,0);
    prev_actor=actor;prev_action=action;prev_clip=clip;before=frame;
}
#endif
