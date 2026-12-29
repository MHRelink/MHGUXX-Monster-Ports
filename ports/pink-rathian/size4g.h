#pragma once
#include <string.h>
#include "mod_native.h"

// MH4G JP 1.2 quest 10833 (em003) and 10917 (em004) both use size
// group 28. Keep this callback local to the owning species and its quest.
// GU 1.4.0 +684B4 BEFORE receives sEnemy, actor, 16-bit encounter roll.
typedef struct RathSizeOwner {
    uint32_t species,quest;
} RathSizeOwner;

static unsigned rath_size_pct(uint32_t seed) {
    // MH4G 670CB4 + 2A90FC: one weighted interval, then one of its
    // inclusive sizes. The second draw is derived from the same seed.
    static const struct {uint16_t limit; uint8_t first,span;} bands[]={
        {60,95,3},{120,98,3},{220,101,5},{320,106,5},
        {610,111,5},{900,116,5},{940,121,2},{1000,123,3}
    };
    unsigned a=seed%1000u, b=(176u*(seed?seed:1u))%65363u;
    for(unsigned i=0;i<sizeof bands/sizeof *bands;i++)
        if(a<bands[i].limit)return bands[i].first+b%bands[i].span;
    return 0;
}

static int rath_u32(const RmHostApi *api,uint32_t addr,uint32_t off,uint32_t *v) {
    return addr && addr<=UINT32_MAX-off-3 && !api->guest_read_u32(api,addr+off,v);
}

// Resolve the lower percentile of the selected GU size. No resident
// tables are modified. Yield to the native draw if the table was replaced.
static int rath_percentile(const RmHostApi *api,uint32_t enemy,unsigned pct,uint32_t *out) {
    uint32_t res,n,rows,row,list;
    if(!rath_u32(api,enemy,0x2588,&res) || !rath_u32(api,res,108,&n) || n<=12 ||
       !rath_u32(api,res,120,&rows) || !rath_u32(api,rows,12*4,&row) ||
       !rath_u32(api,row,8,&n) || n!=31 || !rath_u32(api,row,20,&list))return 0;
    uint32_t acc=0;
    for(unsigned i=0;i<31;i++){
        uint32_t item,bits,p;
        float scale;
        if(!rath_u32(api,list,4*i,&item) || !rath_u32(api,item,4,&bits) ||
           !rath_u32(api,item,8,&p) || p<1 || p>100-acc)return 0;
        memcpy(&scale,&bits,sizeof scale);
        if(!(scale>(94.99f+i)*0.01f && scale<(95.01f+i)*0.01f))return 0;
        if(95+i==pct)*out=acc;
        acc+=p;
    }
    return acc==100 && pct>=95 && pct<=125;
}

static void rath_size_before(RmCallHandle *call,const RmHostApi *api,void *user) {
    const RathSizeOwner *owner=(const RathSizeOwner *)user;
    uint32_t enemy,actor,seed,id,kind,sq,quest,info,net,slot,setting,roll=0;
    if(!owner || api->call_arg(api,call,1,&actor) ||
       !rath_u32(api,actor,0xb5f0,&id) || id!=owner->species ||
       !rath_u32(api,actor,0xb5f4,&kind) || (kind&0xff00ffffu)!=id ||
       !rath_u32(api,api->game_base(api),0x188ad90,&sq) ||
       !rath_u32(api,sq,0xe0,&quest) || quest!=owner->quest ||
       !rath_u32(api,actor,0x1428,&info) || !rath_u32(api,info,0x1b4,&net) ||
       (net>>16)>=10000 || !rath_u32(api,sq,0x12d4,&slot) || slot!=(net>>16) ||
       !rath_u32(api,sq,0x14e0,&setting) || (setting&0xffffffu)!=0x0c0064u ||
       api->call_arg(api,call,0,&enemy) || api->call_arg(api,call,2,&seed) ||
       seed>65535 || !rath_percentile(api,enemy,rath_size_pct(seed),&roll))return;
    // Only this call consumes the argument modulo 100. Keep the encounter
    // seed and all other RNG users intact, including the HP/attack draw.
    if(api->call_set_arg(api,call,2,roll))
        api->log(api,3,"Rath size selection unavailable, using native distribution");
}
