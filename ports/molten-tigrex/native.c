#include <string.h>
#include "mod_native_lookup.h"
#include "mod_native_content.h"

#include "audio.inc"
static const char *error;
RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return error;}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api){
    error="Relink content API unavailable";
    if(!api || api->version!=17 || !RM_HOST_HAS_FIELD(api,game_base) || !api->asset_free ||
       !api->asset_read || !api->game_base || !api->guest_alloc || !api->guest_free ||
       !api->guest_read_bytes || !api->guest_write_bytes || !api->guest_exec || !api->guest_call || !api->guest_read_u32 ||
       !api->patch_add || !api->patch_remove || !api->log || !api->event_add || !api->last_error) return -1;
    RmNativeSymbol sym=rm_native_lookup(api,"rm_native_register_content_v1");
    if(!sym) return -1;
    RmNativeRegisterContentFn reg;
    memcpy(&reg,&sym,sizeof reg);
    void *buf=NULL;
    int len=0;
    error="Invalid Molten Tigrex manifest";
    if(load_sounds(api))return -1;
    if(api->asset_read(api,"content.json",&buf,&len))return -1;
    int rc=buf && len>0 && len<=65536 ? reg(api,buf,(uint32_t)len) : -1;
    api->asset_free(buf);
    int handle;
    if(!rc)rc=api->event_add(api,"host.frame",0,frame,NULL,&handle);
    error=rc?"Molten Tigrex registration refused":NULL;
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){
}
