#include <string.h>
#include "mod_native.h"
#include "mod_native_lookup.h"
#include "mod_native_content.h"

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

RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return "Azure Rathalos content registration failed";}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api){
    if(!api || api->version!=17 || !RM_HOST_HAS_FIELD(api,game_base) ||
       !api->asset_free || !api->asset_read || !api->call_arg || !api->hook_add_addr ||
       !api->hook_remove || !api->guest_read_u32 || !api->guest_write_u32 ||
       !api->game_base || !api->log)return -1;
    RmNativeSymbol sym=rm_native_lookup(api,"rm_native_register_content_v1");
    if(!sym)return -1;
    RmNativeRegisterContentFn reg;
    memcpy(&reg,&sym,sizeof reg);
    void *buf=NULL;
    int len=0;
    if(api->asset_read(api,"content.json",&buf,&len))return -1;
    int hook;
    if(api->hook_add_addr(api,api->game_base(api)+0xd0ca90,RM_HOOK_BEFORE,0,
                          bind_breath,NULL,0,&hook)){
        api->asset_free(buf);
        return -1;
    }
    int rc=buf && len>0 && len<=65536 ? reg(api,buf,(uint32_t)len) : -1;
    api->asset_free(buf);
    if(rc)api->hook_remove(api,hook);
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){}
