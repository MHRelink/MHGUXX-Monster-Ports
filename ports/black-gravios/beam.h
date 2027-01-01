#include "beam_guard.h"
#include "vent.h"
// MHGU 1.4.0 Gravios beam step. Use GU's own frame crossing predicate,
// including accelerated playback and the animation restarting in a volley.
static void beam_before(RmCallHandle *call,const RmHostApi *api,void *user){
    (void)user;
    uint32_t actor,state,flags;
    unsigned fired;
    if(api->call_arg(api,call,0,&actor)||!beam_status(api,actor,&fired)||
       api->guest_read_u32(api,actor+0xcac0,&state) || !state || state>UINT32_MAX-0x28 ||
       api->guest_read_u32(api,state+0x24,&flags))return;
#ifdef GRAVIOS_FX
    fx_sample(api,actor);
#endif
    uint32_t base=api->game_base(api),cross=0,result;
    static const float times[]={0,100,122,29};
    float frame;
    if(vent_pcm){
        for(unsigned i=1;i<4;i++){
            if(i==2&&!fired)continue;
            frame=times[i];
            if(!api->guest_call_fp(api,base+0xb0a30,&actor,1,&frame,1,NULL,0,&cross,NULL,NULL) && cross==1)
                vent_play(api,actor,i);
        }
    }
    if(!fired)return;
    frame=140.0f;
    if(api->guest_call_fp(api,base+0xb0a30,&actor,1,&frame,1,NULL,0,&cross,NULL,NULL)){
        api->log(api,3,"beam crossing unavailable");
        return;
    }
    if(cross!=1)return;
    uint32_t args[]={actor,0,(flags&4)?57u:26u,0x1000};
    if(api->guest_call(api,base+0x7dc2c,args,4,&result))
        api->log(api,3,"beam burst failed");
    else {api->log(api,1,(flags&4)?"beam frame=140 attack=57":"beam frame=140 attack=26");vent_play(api,actor,0);}
}
