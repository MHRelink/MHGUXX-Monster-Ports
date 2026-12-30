#include <string.h>
#include "mod_native.h"
#include "mod_native_lookup.h"
#include "mod_native_content.h"
#include "timing4g.h"

static const char *error;

// GU 1.4.0 F0CA90 loads all three slots after a switch that skips 1/1.
// Use the template's shell00, shell01 and shell11 already in our ARC.
// Never claim an existing assignment, even when the other slots are empty.
static void pink_shells(RmCallHandle *call,const RmHostApi *api,void *user){
    (void)user;
    uint32_t actor,id,kind;
    if(api->call_arg(api,call,0,&actor) || !actor || actor>UINT32_MAX-0xcad0 ||
       api->guest_read_u32(api,actor+0xb5f0,&id) || id!=257 ||
       api->guest_read_u32(api,actor+0xb5f4,&kind) || (kind&0xffff)!=257)return;
    static const uint32_t shell[]={84,90,96};
    for(unsigned i=0;i<3;i++){
        uint32_t addr=actor+0xcac4+4*i,old;
        if(!api->guest_read_u32(api,addr,&old) && old==413 &&
           api->guest_write_u32(api,addr,shell[i]))
            api->log(api,3,"Pink Rathian shell assignment failed");
    }
}
RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return error;}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api){
    error="Relink content API unavailable";
    if(!api || api->version!=17 || !RM_HOST_HAS_FIELD(api,game_base) || !api->asset_free ||
       !api->asset_read || !api->game_base || !api->call_arg || !api->call_set_arg || !api->hook_add_addr ||
       !api->hook_remove || !api->guest_read_u32 || !api->guest_write_u32 || !api->log) return -1;
    RmNativeSymbol sym=rm_native_lookup(api,"rm_native_register_content_v1");
    if(!sym) return -1;
    RmNativeRegisterContentFn reg;
    memcpy(&reg,&sym,sizeof reg);
    void *buf=NULL;
    int len=0;
    error="Invalid Pink Rathian manifest";
    if(api->asset_read(api,"content.json",&buf,&len))return -1;
    int hook;
    error="Pink Rathian shell loader hook unavailable";
    if(api->hook_add_addr(api,api->game_base(api)+0xd0ca90,RM_HOOK_BEFORE,0,
                          pink_shells,NULL,0,&hook)){
        api->asset_free(buf);
        return -1;
    }
    static RathSizeOwner owner={257,12000257};
    int size_hook;
    error="Pink Rathian size hook unavailable";
    if(api->hook_add_addr(api,api->game_base(api)+0x684b4,RM_HOOK_BEFORE,0,
                          rath_size_before,&owner,0,&size_hook)){
        api->hook_remove(api,hook);
        api->asset_free(buf);
        return -1;
    }
    int timing_hook=-1;
    static PinkTiming timing;
    if(!pink_timing_init(&timing,api) ||
       api->hook_add_addr(api,api->game_base(api)+0xb0a30,RM_HOOK_AROUND,0,
                         pink_timing,&timing,0,&timing_hook)){
        timing_hook=-1;
        api->log(api,2,"Pink Rathian using default GU fireball timing");
    }
    int rc=buf && len>0 && len<=65536 ? reg(api,buf,(uint32_t)len) : -1;
    api->asset_free(buf);
    if(rc){
        if(timing_hook>=0)api->hook_remove(api,timing_hook);
        api->hook_remove(api,size_hook);
        api->hook_remove(api,hook);
    }
    error=rc?"Pink Rathian registration refused":NULL;
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){}
