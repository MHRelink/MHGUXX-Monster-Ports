#include <string.h>
#include "mod_native.h"
#include "mod_native_lookup.h"
#include "mod_native_content.h"
#include "size4g.h"

static RathSizeOwner owner={258,12000258};
static const char *error;
static RmCallOriginFn exit_origin;

// F0CA90 only assigns IDs for variants 0/2/4. The subsequent native
// loader consumes these same two actor fields when binding shell00/01.
// The unused shell11 sentinel and any externally assigned IDs are retained.
static void bind_breath(RmCallHandle *call,const RmHostApi *api,void *user){
    (void)user;
    uint32_t actor,id,kind;
    if(api->call_arg(api,call,0,&actor)||!actor||actor>UINT32_MAX-0xcad0 ||
       api->guest_read_u32(api,actor+0xb5f0,&id)||id!=258 ||
       api->guest_read_u32(api,actor+0xb5f4,&kind)||(kind&65535)!=258)return;
    const uint32_t slots[2]={87,93};
    for(unsigned i=0;i<2;i++){
        uint32_t addr=actor+0xcac4+i*4,old;
        if(!api->guest_read_u32(api,addr,&old)&&old==413 &&
           api->guest_write_u32(api,addr,slots[i]))
            api->log(api,3,"Azure Rathalos: could not bind breath resource");
    }
}

// The retained 7/112 path (F0E97C) builds a mode-37 fireball. That mode
// belongs to the silver shell and is absent from the GU Rathalos shell.
// MH4G em004 6CFA8C selects 0 here, also observed on a live 10917 shot.
// Adjust this freshly allocated request only, preserving the native aim,
// attachment, queue, collision and child projectiles.
static void followup_breath(RmCallHandle *call,const RmHostApi *api,void *user){
    (void)user;
    uint32_t req,type,mode,actor,id,kind,action,clip,bound;
    if(api->call_arg(api,call,1,&req) || !rath_u32(api,req,4,&type) || type!=87 ||
       !rath_u32(api,req,8,&mode) || mode!=37 || !rath_u32(api,req,12,&actor) ||
       !rath_u32(api,actor,0xb5f0,&id) || id!=258 ||
       !rath_u32(api,actor,0xb5f4,&kind) || (kind&0xff00ffffu)!=258 ||
       !rath_u32(api,actor,0x73e0,&action) || (action&65535)!=(7u|(112u<<8)) ||
       !rath_u32(api,actor,1204,&clip) || (clip&65535)!=1046 ||
       !rath_u32(api,actor,0xcac4,&bound) || bound!=type)return;
    if(api->guest_write_u32(api,req+8,0))
        api->log(api,3,"Azure Rathalos: could not select the follow-up fireball");
}

// MH4G em004 6CFB4C calls 93F058: set flight state 3, resume at 0/6.
// GU F0624C ends the same 1046 through the 0/3 recovery (275338).
// Hand that one completed branch to GU's own 0/6 path (275394). There
// is no fixed next attack: the native AI continues from the new state.
// Require both the preceding 7/111 and the current 7/112, the final
// interval of this 135-frame clip (positive f32 bits for 128..135), and
// the normal update dispatcher. Do not redirect a forced mid-chain entry.
static void finish_pursuit(RmCallHandle *call,const RmHostApi *api,void *user){
    (void)user;
    uint32_t actor,id,kind,action,clip,info,phase,hp,vt,entry,next,ft,result;
    RmCallOrigin at={.size=sizeof at,.version=RM_CALL_ORIGIN_VERSION};
    const uint32_t base=api->game_base(api);
    if(exit_origin && !api->call_arg(api,call,0,&actor) &&
       rath_u32(api,actor,0x73e0,&action) && action==0x6f077007u &&
       rath_u32(api,actor,0xb5f0,&id) && id==258 &&
       rath_u32(api,actor,0xb5f4,&kind) && (kind&0xff00ffffu)==258 &&
       rath_u32(api,actor,1204,&clip) && (clip&65535)==1046 &&
       rath_u32(api,actor,0x1428,&info) &&
       rath_u32(api,info,0x1a0,&phase) && ((phase>>8)&255)==2 &&
       rath_u32(api,info,0x370,&hp) && hp && hp<0x80000000u &&
       rath_u32(api,actor,0,&vt) && rath_u32(api,vt,0x3e0,&entry) &&
       entry==base+0x75338 && rath_u32(api,vt,0x3e4,&next) && next==base+0x75394 &&
       rath_u32(api,actor,1280,&ft) && ft>=0x43000000u && ft<=0x43070000u &&
       !exit_origin(api,call,&at) && at.entry_pc==base+0x75338 && at.entry_lr==base+0xa5cc0 &&
       !api->guest_call(api,next,&actor,1,&result)){
        api->call_skip(api,call,result);
        return;
    }
    // 1.0-preview rm_host_guest_call returns failure before guest_run.
    // No motion/AI state has been consumed when we continue the old route.
    api->call_next(api,call);
}

RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return error;}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api){
    error="Azure Rathalos requires the Relink 17 content and hook APIs";
    if(!api || api->version!=17 || !RM_HOST_HAS_FIELD(api,game_base) ||
       !api->asset_free || !api->asset_read || !api->call_arg || !api->call_set_arg || !api->hook_add_addr ||
       !api->hook_remove || !api->guest_read_u32 || !api->guest_write_u32 ||
       !api->game_base || !api->call_next || !api->call_skip || !api->guest_call || !api->log)return -1;
    RmNativeSymbol sym=rm_native_lookup(api,"rm_native_register_content_v1");
    if(!sym)return -1;
    RmNativeRegisterContentFn reg;
    memcpy(&reg,&sym,sizeof reg);
    void *buf=NULL;
    int len=0;
    if(api->asset_read(api,"content.json",&buf,&len))return -1;
    int hook,size_hook,shot_hook,exit_hook;
    error="Azure Rathalos shell hook unavailable";
    if(api->hook_add_addr(api,api->game_base(api)+0xd0ca90,RM_HOOK_BEFORE,0,
                          bind_breath,NULL,0,&hook)){
        api->asset_free(buf);
        return -1;
    }
    error="Azure Rathalos size hook unavailable";
    if(api->hook_add_addr(api,api->game_base(api)+0x684b4,RM_HOOK_BEFORE,0,
                          rath_size_before,&owner,0,&size_hook)){
        api->hook_remove(api,hook);
        api->asset_free(buf);
        return -1;
    }
    error="Azure Rathalos follow-up fireball hook unavailable";
    if(api->hook_add_addr(api,api->game_base(api)+0x48c4f0,RM_HOOK_BEFORE,0,
                          followup_breath,NULL,0,&shot_hook)){
        api->hook_remove(api,size_hook);
        api->hook_remove(api,hook);
        api->asset_free(buf);
        return -1;
    }
    sym=rm_native_lookup(api,"rm_native_call_origin");
    memcpy(&exit_origin,&sym,sizeof exit_origin);
    error="Azure Rathalos pursuit exit hook unavailable";
    exit_hook=-1;
    if(exit_origin && api->hook_add_addr(api,api->game_base(api)+0x75338,RM_HOOK_AROUND,0,
                          finish_pursuit,NULL,0,&exit_hook)){
        api->hook_remove(api,shot_hook);
        api->hook_remove(api,size_hook);
        api->hook_remove(api,hook);
        api->asset_free(buf);
        return -1;
    }
    error="Azure Rathalos content registration failed";
    int rc=buf && len>0 && len<=65536 ? reg(api,buf,(uint32_t)len) : -1;
    api->asset_free(buf);
    if(rc){
        if(exit_hook>=0)api->hook_remove(api,exit_hook);
        api->hook_remove(api,shot_hook);
        api->hook_remove(api,size_hook);
        api->hook_remove(api,hook);
    }
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){}
