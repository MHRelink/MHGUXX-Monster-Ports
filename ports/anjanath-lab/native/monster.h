#pragma once
#include "mod_native.h"
#include "mod_native_content.h"
#ifdef ANJA_MEDIA
#include "mod_native_monster.h"
_Static_assert(sizeof(RmMonsterObservationV1)==684,"unexpected monster observation ABI");
#endif
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
typedef FARPROC AnjaSymbol;
#define ANJA_EXPORT(api,key) GetProcAddress(GetModuleHandleW(NULL), key)
#else
#include <dlfcn.h>
typedef void *AnjaSymbol;
// SDL can keep libmain.so local. Resolve against the already loaded library
// supplying this API, even when the path points inside an APK. Never load a
// second host, and never substitute an identically named export from a mod.
static AnjaSymbol anja_export(const RmHostApi *api,const char *key) {
    Dl_info owner={0},symbol={0};
    if(!dladdr((const void *)api->asset_read,&owner)||!owner.dli_fbase)return NULL;
    const char *paths[]={owner.dli_fname,"libmain.so"};
    for(unsigned i=0;i<sizeof paths/sizeof paths[0];++i) {
        if(!paths[i]||!*paths[i])continue;
        void *handle=dlopen(paths[i],RTLD_NOW|RTLD_NOLOAD);
        if(!handle)continue;
        void *fn=dlsym(handle,key);
        bool bound=fn&&dladdr(fn,&symbol)&&symbol.dli_fbase==owner.dli_fbase;
        dlclose(handle);
        if(bound)return fn;
    }
    void *fn=dlsym(RTLD_DEFAULT,key);
    return fn&&dladdr(fn,&symbol)&&symbol.dli_fbase==owner.dli_fbase?fn:NULL;
}
#define ANJA_EXPORT(api,key) anja_export((api),(key))
#endif
#define LENGTH(x) (sizeof(x)/sizeof((x)[0]))
#define DEFAULT RM_MONSTER_DEFAULT
#define BIT(n) (1u<<(n))
#define DECIDE(f) (((f)->flags & RM_MONSTER_END)!=0)
#define ENTRY(f) (((f)->flags & RM_MONSTER_ENTRY)!=0)
#define TARGET(f) (((f)->flags & RM_MONSTER_TARGET)!=0)
#define SLAIN(f) (((f)->flags & RM_MONSTER_SLAIN)!=0)
#define HURT(f) (((f)->flags & RM_MONSTER_REACTION)!=0)

typedef struct { int16_t op, a, b; uint16_t yes, no; } Operation;
typedef struct { uint16_t weight, pc; } Weight;
typedef struct { int32_t a,b,c,d,e; } ActionParams;
typedef struct {
    uint16_t move,frame,req,stop,height;
    int16_t bone,x,y,z;
    uint16_t end;
    int16_t step_milli,volume_milli;
} SoundKey;
typedef struct { int16_t open, close; } FinKey;
typedef struct { uint16_t move, first, stop; } LidInterval;
typedef struct { uint16_t move, frame, shell, end; } EffectKey;
typedef struct { uint16_t move, frame, channel; int32_t value; } MotionKey;
typedef struct { uint16_t move, frame; int32_t value; } YawKey;
#include "moves.inc"
#include "program.inc"
#include "values.inc"
_Static_assert(sizeof(RmMonsterViewV2)==436 && sizeof(RmMonsterControlV2)==64,"ABI mismatch");
_Static_assert(sizeof(RmMonsterFrameV1)==104,"unexpected frame");
typedef RmMonsterFrameV1 Frame;
typedef RmMonsterViewV2 View;
typedef RmMonsterControlV2 Cmd;
#ifdef ANJA_MEDIA
#include "action_types.h"
#endif

typedef struct {
    uint16_t pc, start, returns[32], parents[32];
    uint8_t depth, bank, running;
    int32_t reg[22];
    ActionParams args;
} Think;
typedef struct {
    uint32_t id, seed, sound_seed, moves, hits, hazard, action, queue;
    uint64_t sounded;
    uint32_t draw, gates, zones, reported, ticks, contact, fired;
    float age, prev, heat, rage, tired, stamina, before, pause, blend_time;
    float focus, jaw_damage, attack_start, expected_turn, last_yaw;
    float travel_x, travel_z, travel_from, travel_to;
    unsigned queued_action, motion_action, launched, materials;
    uint8_t combat, entry, charged, charging, exhausted, rage_active, reversed;
    uint8_t pending, pending_rage, pending_tired, detached, detaching, attack_pending;
    uint8_t head, legs[2], staggers[8], breaks[8], held, died;
    uint8_t blind, wounded, airborne, connected, reaction_pose, sails, carrying;
    uint8_t rider_stabbed, rider_finisher, mix_state;
    int16_t lanes[3][8], durability[8];
    Think brain;
    View view;
#ifdef ANJA_MEDIA
    // Refreshed once per audio tick, never shared between actors.
    RmMonsterObservationV1 audio_view;
    bool audio_clock;
    ActionTrack track;
#endif
#ifdef ANJA_DEBUG
    unsigned forced_index, recover_test;
#endif
} Actor;
#ifdef ANJA_MEDIA
static void advance_forms(Actor *,const Frame *,bool *,bool *,bool *);
#endif
enum {MAX_ACTORS=12,SPECIES=180};
static Actor actors[MAX_ACTORS];
static const RmHostApi *host;
static const char *failure;

static void report(const char *fmt,...) {
    char s[448];
    va_list args;
    va_start(args,fmt);
    vsnprintf(s,sizeof s,fmt,args);
    va_end(args);
    if(host) host->log(host,1,s);
#ifdef ANJA_UNIT
    else puts(s);
#endif
}
#ifdef ANJA_DEBUG
#define TRACE(...) report(__VA_ARGS__)
#else
#define TRACE(...) ((void)0)
#endif
static float clampf(float x,float a,float b){return x<a?a:x>b?b:x;}
static uint32_t draw_rng(uint32_t *seed,uint32_t limit) {
    uint32_t x=*seed;
    x^=x<<13; x^=x>>17; x^=x<<5;
    *seed=x;
    return (uint32_t)(((uint64_t)x*limit)>>32);
}
static Actor *find_actor(uint32_t id,bool spawn) {
    Actor *slot=NULL;
    for(unsigned i=0;i<MAX_ACTORS;i++){
        if(actors[i].id==id)return &actors[i];
        if(!actors[i].id&&!slot)slot=&actors[i];
    }
    return spawn?slot:NULL;
}
static void reset(Actor *s,uint32_t id,uint32_t salt) {
    *s=(Actor){.id=id,.queue=DEFAULT,.prev=-1,.zones=DEFAULT,.draw=DEFAULT,.gates=DEFAULT,
               .seed=(salt^0x98615a79u^id)|1u,.sound_seed=(salt^id^0x570af9c5u)|1u,
               .stamina=STAMINA_MAX,.entry=1,.reaction_pose=M_FLINCH};
}
static inline int crossed(const Actor *s,const Frame *f,float at){
    return (ENTRY(f)||s->prev<at)&&f->sample>=at;
}
