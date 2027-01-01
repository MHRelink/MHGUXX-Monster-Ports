#pragma once
#include "mod_native_pcm.h"
static RmNativePcmV1 vent_pcm;
enum { VENT_SAMPLES = 20076+10392+7803+9601 };
static void vent_play(const RmHostApi *api, uint32_t actor,unsigned i){
    static const uint32_t clip[][3]={{0,20076,16000},{20076,10392,12000},
                                    {30468,7803,15102},{38271,9601,16000}};
    static const float gain[]={.38f,.23f,.70794578f,.18f};
    static const char *const label[]={"vent PCM submitted","ray PCM submitted",
                                      "smoke216 PCM submitted","charge PCM submitted"};
    if(!vent_pcm)return;
    RmPcmV1 fx={.size=sizeof fx,.op=RM_PCM_PLAY,.actor=actor,.tag=261+i,
                .first=clip[i][0],.rate=clip[i][2],.count=clip[i][1],.left=gain[i],.right=gain[i]};
    if(vent_pcm(api,&fx)<0)api->log(api,2,"vent PCM declined");
    else api->log(api,1,label[i]);
}
