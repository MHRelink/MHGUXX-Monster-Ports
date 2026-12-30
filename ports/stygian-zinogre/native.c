#include <string.h>
#include "mod_native_lookup.h"
#include "mod_native_content.h"
#include "size4g.h"

static const char *error;
static RathSizeOwner size_owner={313,12000313};
static int size_hook=-1;
#include "behavior.inc"
RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return error;}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api){
    error="Relink content API unavailable";
    if(!api || api->version!=17 || !RM_HOST_HAS_FIELD(api,game_base) || !api->asset_free ||
       !api->asset_read || !api->game_base || !api->guest_alloc || !api->guest_free ||
       !api->guest_read_bytes || !api->guest_write_bytes || !api->guest_exec || !api->guest_call || !api->guest_read_u32 ||
       !api->patch_add || !api->patch_remove || !api->log || !api->event_add || !api->last_error ||
       !api->call_arg || !api->call_set_arg || !api->hook_add_addr || !api->hook_remove) return -1;
    RmNativeSymbol sym=rm_native_lookup(api,"rm_native_register_content_v1");
    if(!sym) return -1;
    RmNativeRegisterContentFn reg;
    memcpy(&reg,&sym,sizeof reg);
    void *buf=NULL;
    int len=0;
    error="Invalid Stygian Zinogre manifest";
    if(api->asset_read(api,"content.json",&buf,&len))return -1;
    if(setup(api)){api->asset_free(buf);release_behavior();return -1;}
    error="Stygian Zinogre size hook unavailable";
    int handle;
    if(api->hook_add_addr(api,api->game_base(api)+0x684b4,RM_HOOK_BEFORE,0,
                          rath_size_before,&size_owner,0,&handle)){
        api->asset_free(buf);
        release_behavior();
        return -1;
    }
    size_hook=handle;
    int rc=buf && len>0 && len<=65536 ? reg(api,buf,(uint32_t)len) : -1;
    api->asset_free(buf);
    int h;
    if(!rc)rc=api->event_add(api,"host.frame",0,frame,NULL,&h);
    if(rc)release_behavior();
    error=rc?"Stygian Zinogre registration refused":NULL;
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){
    // Relink removes owner patches before invoking native_shutdown.
    // Explicit rollback remains necessary on activation failure.
    installed=0;size_hook=-1;
    release_behavior();
}
