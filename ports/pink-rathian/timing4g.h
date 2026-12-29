#pragma once
#include "size4g.h"
#include "mod_native_lookup.h"

// Only adjust the crossing thresholds whose MH4G and GU callers differ.
// No extra projectile is created here. GU checks the frame interval once.
typedef struct PinkTiming {
    RmCallOriginFn origin;
    RmF32GetFn get;
    RmF32SetFn set;
    uint32_t base;
} PinkTiming;

static int pink_timing_init(PinkTiming *t,const RmHostApi *api){
    RmNativeSymbol symbol=rm_native_lookup(api,"rm_native_call_origin");
    memcpy(&t->origin,&symbol,sizeof symbol);
    symbol=rm_native_lookup(api,"rm_native_call_f32_get");
    memcpy(&t->get,&symbol,sizeof symbol);
    symbol=rm_native_lookup(api,"rm_native_call_f32_set");
    memcpy(&t->set,&symbol,sizeof symbol);
    t->base=api->game_base(api);
    return t->origin && t->get && t->set && api->call_next &&
           api->call_result && api->call_set_result;
}

static int pink_crossing(RmCallHandle *call,const RmHostApi *api,const PinkTiming *t){
    RmCallOrigin origin={.size=sizeof origin,.version=RM_CALL_ORIGIN_VERSION};
    if(t->origin(api,call,&origin) || origin.entry_pc!=t->base+0xb0a30)return 0;
    uint32_t lr=origin.entry_lr-t->base;
    unsigned prev,next;
    switch(lr){
    // MH4G 6C9FA0, ground triple breath. GU 1.4.0 +D0D50C.
    case 0xd0d524:prev=82;next=78;break;
    case 0xd0d544:prev=122;next=120;break;
    case 0xd0d55c:prev=162;next=164;break;
    // MH4G 6D0584, spinning triple breath. GU +D0EC64.
    case 0xd0ec88:prev=76;next=74;break;
    case 0xd0ece8:prev=72;next=69;break;
    case 0xd0ecc8:case 0xd0ed1c:prev=68;next=64;break;
    default:return 0;
    }
    uint32_t actor,id,kind,sq,quest,move,clip;
    if(api->call_arg(api,call,0,&actor) ||
       !rath_u32(api,actor,0xb5f0,&id) || id!=257 ||
       !rath_u32(api,actor,0xb5f4,&kind) || (kind&0xff00ffffu)!=257 ||
       !rath_u32(api,t->base,0x188ad90,&sq) ||
       !rath_u32(api,sq,0xe0,&quest) || quest!=12000257 ||
       !rath_u32(api,actor,0x73e0,&move) || (move&255)!=7 ||
       !rath_u32(api,actor,1204,&clip))return 0;
    unsigned action=(move>>8)&255;
    if(lr<=0xd0d55c){
        if((clip&65535)!=1032 || (action!=8 && action!=34))return 0;
    }else{
        if((clip&65535)!=1089 || (action!=119 && action!=123))return 0;
    }
    RmF32 f={.size=sizeof f,.version=1,.target=RM_FP_ARGUMENT,.index=0};
    if(t->get(api,call,&f) || f.value!=(float)prev)return 0;
    if(lr==0xd0ecc8){
        // MH4G 6D06F8 fires immediately on the 7/121 -> 7/123 handoff.
        // GU +D072B0 tests a zero-length interval on entry. No threshold
        // can satisfy 64 < gate <= 64. Match only that initialization.
        uint32_t current,end,step;
        return action==123 && rath_u32(api,actor,1280,&current) &&
               rath_u32(api,actor,1276,&end) && rath_u32(api,actor,5048,&step) &&
               current==0x42800000u && end==current && step==0;
    }
    f.value=(float)next;
    t->set(api,call,&f);
    return 0;
}

static void pink_timing(RmCallHandle *call,const RmHostApi *api,void *user){
    int entry=pink_crossing(call,api,user);
    uint32_t result;
    if(api->call_next(api,call) || !entry)return;
    if(!api->call_result(api,call,&result) && result==0)
        api->call_set_result(api,call,1);
}
