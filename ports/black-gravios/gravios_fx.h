/*
Copyright (c) 2026 xixiyii
Xianjue FX is licensed under Mulan PSL v2.
You can use this software according to the terms and conditions of the Mulan
PSL v2.
You may obtain a copy of Mulan PSL v2 at:
         http://license.coscl.org.cn/MulanPSL2
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY
KIND, EITHER EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO
NON-INFRINGEMENT, MERCHANTABILITY OR FIT FOR A PARTICULAR PURPOSE.
See the Mulan PSL v2 for more details.
*/
// Adapted from Xianjue FX glavenus.c. Portable scene backend only.
#define GRAVIOS_FX
#include "beam_guard.h"
#include "scene.h"
#include "xj_envelope.h"
#include "fx_frames.h"
#include <stdio.h>
static XjScene scene;
static RmSceneAtlasFnV1 atlas;
static RmSceneSubmitFnV1 submit;
static float lens[32];
static unsigned cam, generation, fresh, owner, tick, phase, failed;
static int ready;
static XjVec joint[7];
static void camera(RmCallHandle *call,const RmHostApi *api,void *unused){
    (void)unused;
    uint32_t address;
    if(api->call_arg(api,call,0,&address) || !address || address>UINT32_MAX-0x130)return;
    unsigned char mode;
    if(api->guest_read_bytes(api,address+0x33,&mode,sizeof mode) || mode!=0)return;
    float matrices[2][16];
    if(api->guest_read_bytes(api,address+0xb0,matrices,sizeof matrices))return;
    // Only refresh the three-frame lifetime for a perspective game camera.
    if(matrices[0][15]==1 && matrices[1][11]==-1 && matrices[1][15]==0){
        memcpy(lens,matrices,sizeof lens);
        cam=3;
    }
}
static void fx_stop(const RmHostApi *api){
    if(phase && phase<4){
        char msg[96];
        snprintf(msg,sizeof msg,"XJFX stop=interrupted actor=%08x cycle=%u",owner,generation);
        api->log(api,1,msg);
    }
    fresh=owner=tick=phase=failed=0;
    xj_reset();
}
static int fx_clip(const RmHostApi *api,uint32_t actor,float *age){
    uint32_t clip;
    return !api->guest_read_u32(api,actor+1204,&clip)&&(clip&65535)==558&&
           !api->guest_read_bytes(api,actor+1280,age,4)&&*age>=FX_CHARGE&&*age<FX_END;
}
static void fx_sample(const RmHostApi *api,uint32_t actor){
    uint32_t base,n;
    float age;
    if(!submit||ready<0)return;
    if(!fx_clip(api,actor,&age)){
        if(owner==actor)fx_stop(api);
        return;
    }
    if(owner&&(actor!=owner||age<tick))fx_stop(api);
    if(api->guest_read_u32(api,actor+0x490,&n)||n<24||n>384||
       api->guest_read_u32(api,actor+0x494,&base)||base<0x10000||base>0x7ffff000)return;
    unsigned char bones[24][160];
    if(api->guest_read_bytes(api,base,bones,sizeof bones))return;
    unsigned found=0;
    XjVec next[7]={0};
    for(unsigned i=0;i<24;i++){
        unsigned id=bones[i][147],who;
        float valid;
        memcpy(&who,bones[i]+152,4);
        memcpy(&valid,bones[i]+76,4);
        if(id>6||(who&&who!=actor)||valid!=1)continue;
        memcpy(next+id,bones[i]+64,sizeof(XjVec));
        found|=1u<<id;
    }
    if((found&0x7c)!=0x7c)return;
    if(!owner)generation++;
    owner=actor;tick=(unsigned)age;fresh=3;
    memcpy(joint,next,sizeof joint);
}
// Project the live joint in the same virtual viewport as Xianjue's body pass.
static float fx_project(XjVec p,XjPoint *pt){
    float a[4],c[4];
    for(int i=0;i<4;i++)a[i]=p.x*lens[i]+p.y*lens[4+i]+p.z*lens[8+i]+lens[12+i];
    for(int i=0;i<4;i++)c[i]=a[0]*lens[16+i]+a[1]*lens[20+i]+a[2]*lens[24+i]+a[3]*lens[28+i];
    if(!(c[3]>200&&c[3]<50000&&fabsf(c[0])<c[3]&&fabsf(c[1])<c[3]))return 0;
    float h=fminf(720,1280*lens[16]/lens[21]);
    float scale=h*.5f/c[3];
    pt->x=640+scale*c[0]*lens[21]/lens[16];pt->y=360-scale*c[1];
    return scale*lens[21];
}
static void fx_glow(XjPoint p,float w,float h,unsigned rgb,float alpha){
    if(!(alpha>0&&w>0&&h>0)||scene.n+6>RM_SCENE_MAX_VERTICES_V1)return;
    unsigned color=((unsigned)(255*fminf(1,alpha))<<24)|rgb;
    XjVertex v[6];
    int order[]={0,1,3,3,2,0};
    for(int i=0;i<6;i++){
        float x=order[i]&1,y=order[i]>>1;
        v[i]=(XjVertex){{p.x+(2*x-1)*w,p.y+(2*y-1)*h},{x,y},color,0};
    }
    xj_tri(&scene,XJ_GLOW,v);xj_tri(&scene,XJ_GLOW,v+3);
}
static void accents(unsigned stage,const XjFrame *f){
    XjVec pos=stage<3?joint[5]:joint[2];
    if(stage>=3)pos.y-=155;
    XjPoint p;
    float scale=fx_project(pos,&p);
    if(!(scale>0&&scale<2))return;
    float s=scale*f->body_scale;
    if(stage<3){
        float power=stage==1?.12f+.88f*f->charge:f->alpha;
        float r=s*(44+90*power);
        fx_glow(p,r*1.7f,r*1.5f,0x082aff,.47f*power);
        fx_glow(p,r,r,0x147aff,.87f*power);
        fx_glow(p,r*.5f,r*.5f,0xacffff,power);
        for(int i=0;i<18&&stage==1;i++){
            float age=fmodf(tick+i*7,31)/31.f,t=i*2.4f+age*.85f;
            float d=s*(36+145*(1-age));
            XjPoint q={p.x+d*cosf(t),p.y+.78f*d*sinf(t)};
            fx_glow(q,3,3,0x67caff,power*sinf(age*3.14159f));
        }
    }else if(stage==3){
        float t=(tick-FX_VENT)/(float)(FX_BURST-FX_VENT);
        for(int i=0;i<14;i++){
            float age=fmodf(t*1.6f+i*.37f,1);
            float x=(i%2?1:-1)*s*(70+age*(100+i*5));
            XjPoint q={p.x+x,p.y-s*age*(80+i*8)};
            float r=s*(46+age*74);
            fx_glow(q,r,r*1.12f,0xb7c2ce,.28f*sinf(age*3.14159f)*t);
        }
    }else{
        float t=(tick-FX_BURST)/(float)(FX_END-FX_BURST);
        float r=s*(150+350*t);
        fx_glow(p,r*1.45f,r,0x184fff,.58f*(1-t));
        fx_glow(p,r,r*.66f,0x86edff,.78f*(1-t)*(1-t));
        for(int i=0;i<30;i++){
            float a=i*2.4f,d=s*(80+(300+i%6*46)*t);
            XjPoint q={p.x+d*cosf(a),p.y+.6f*d*sinf(a)-s*200*t*(1-t)};
            fx_glow(q,5,4,0x428aff,1-t);
        }
    }
}
static void fx_frame(const RmHostApi *api,void *user,const char *name,double dt){
    (void)user;(void)name;(void)dt;
    unsigned visible=cam;
    if(cam)cam--;
    if(!owner)return;
    float age;
    if(!fresh||!beam_active(api,owner)||!fx_clip(api,owner,&age)||age<tick){
        fx_stop(api);
        return;
    }
    fresh--;
    if(!visible||ready<0)return;
    if(!ready){
        void *bytes=NULL;int len=0;
        int rc=api->asset_read(api,"native655.bin",&bytes,&len);
        if(!rc)rc=xj_atlas(api,atlas,bytes,len);
        if(bytes)api->asset_free(bytes);
        ready=rc?-1:1;
        api->log(api,rc?2:1,rc?"XJFX atlas rejected":"XJFX atlas ready");
        if(rc)return;
    }
    XjFrame f=xj_defaults();
    memcpy(f.view,lens,64);memcpy(f.projection,lens+16,64);
    unsigned stage=tick<FX_RAY?1:tick<FX_VENT?2:tick<FX_BURST?3:4;
    f.owner=owner;f.epoch=generation*4+stage;f.time=tick;f.ms=tick*1000/60;
    XjCapsule body[3];
    if(stage<=2){
        body[0]=(XjCapsule){joint[4],joint[5],52};
        body[1]=(XjCapsule){joint[3],joint[4],46};
        f.foot=joint[5];f.body_count=2;
    }else{
        XjVec belly=joint[2];belly.y-=165;
        body[0]=(XjCapsule){belly,joint[2],160};
        body[1]=(XjCapsule){joint[2],joint[6],135};
        body[2]=(XjCapsule){joint[1],belly,140};
        f.foot=belly;f.body_count=3;
    }
    f.body=body;f.foot.y-=104;
    f.palette=stage==3?3:2;
    f.aura_size=130;f.density=80;f.opacity=stage==2?50:88;
    if(stage==1||stage==3){
        unsigned start=stage==1?FX_CHARGE:FX_VENT,end=stage==1?FX_RAY:FX_BURST;
        xj_envelope(&f,XJ_CHARGE,tick-start,end-tick,end-start);
    }else{
        unsigned start=stage==2?FX_RAY:FX_BURST,end=stage==2?FX_VENT:FX_END;
        xj_envelope(&f,XJ_FLASH,tick-start,0,0);
        f.alpha=xj_smooth((end-tick)/8.f);
    }
    int route=xj_scene_draw(&scene,&f);
    // A clipped rig can legitimately return a non-body fallback. Never submit it.
    if(route>=0&&route!=XJ_BODY)return;
    if(route==XJ_BODY)accents(stage,&f);
    unsigned count=scene.n;
    if(route==XJ_BODY&&!count&&!scene.full)return;
    int rc=route==XJ_BODY?xj_submit(&scene,api,submit):-1;
    if(rc ? failed!=stage : phase!=stage){
        char msg[160];
        snprintf(msg,sizeof msg,"XJFX stage=%u frame=%u route=%d vertices=%u submit=%d actor=%08x cycle=%u",
                 stage,tick,route,count,rc,owner,generation);
        api->log(api,rc?2:1,msg);
    }
    if(rc)failed=stage;
    else phase=stage;
}
static void fx_init(const RmHostApi *api){
    RmNativeSymbol a=rm_native_lookup(api,"rm_native_scene_atlas_v1");
    RmNativeSymbol b=rm_native_lookup(api,"rm_native_scene_submit_v1");
    int id,event;
    if(!a||!b||!api->event_add||!api->guest_read_bytes||
       api->hook_add_addr(api,0xd8909c,RM_HOOK_AFTER,0,camera,NULL,0,&id)){
        api->log(api,2,"XJFX scene or camera unavailable");return;
    }
    if(api->event_add(api,"host.frame",0,fx_frame,NULL,&event)){
        api->hook_remove(api,id);api->log(api,2,"XJFX frame unavailable");return;
    }
    memcpy(&atlas,&a,sizeof a);memcpy(&submit,&b,sizeof b);
    api->log(api,1,"XJFX portable ready");
}
