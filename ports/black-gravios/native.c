#include <string.h>
#include "mod_native.h"
#include "mod_native_lookup.h"
#include "mod_native_content.h"

#include "gravios_fx.h"
#include "beam.h"
#include "beam_shell.h"
static const char *error;
RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return error;}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api){
    error="Relink ABI 17 and content registration required";
    if(!api || api->version!=17 || !RM_HOST_HAS_FIELD(api,game_base) ||
       !api->game_base || !api->call_arg || !api->guest_read_u32 || !api->hook_add_addr ||
       !api->hook_remove || !api->guest_call_fp || !api->guest_call || !api->log || !api->asset_free || !api->asset_read)return -1;
    RmNativeSymbol sym=rm_native_lookup(api,"rm_native_register_content_v1");
    if(!sym)return -1;
    RmNativeRegisterContentFn reg;
    memcpy(&reg,&sym,sizeof reg);
    void *buf=NULL;
    int len=0;
    error="Black Gravios manifest missing";
    if(api->asset_read(api,"content.json",&buf,&len))return -1;
    int hook;
    error="Black Gravios beam hook unavailable";
    if(api->hook_add_addr(api,api->game_base(api)+0xd2e0b4,RM_HOOK_BEFORE,0,
                          beam_before,NULL,0,&hook)){
        api->asset_free(buf);
        return -1;
    }
    int rc=(buf && len>0 && len<=65536)?reg(api,buf,(uint32_t)len):-1;
    api->asset_free(buf);
    if(rc)api->hook_remove(api,hook);
    error=rc?"Black Gravios registration refused":NULL;
    if(!rc){
        RmNativeSymbol pcm=rm_native_lookup(api,"rm_native_pcm_v1");
        void *raw=NULL;
        int bytes=0;
        if(pcm && !api->asset_read(api,"vent.pcm",&raw,&bytes)){
            if(raw && bytes==VENT_SAMPLES*2){
                RmPcmV1 page={.size=sizeof page,.op=RM_PCM_STORE,.count=VENT_SAMPLES,.samples=raw};
                RmNativePcmV1 store;
                memcpy(&store,&pcm,sizeof store);
                if(!store(api,&page))vent_pcm=store;
            }
            api->asset_free(raw);
        }
        api->log(api,vent_pcm?1:2,vent_pcm?"vent PCM ready":"vent PCM unavailable");
        int shell;
        if(api->hook_add_addr(api,api->game_base(api)+0xd34508,RM_HOOK_BEFORE,0,shell_before,NULL,0,&shell))
            api->log(api,2,"shell13 hook unavailable");
        else api->log(api,1,"shell13 ready");
        fx_init(api);
    }
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){vent_pcm=NULL;}
