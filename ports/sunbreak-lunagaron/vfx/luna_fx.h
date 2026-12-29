#pragma once
#include "fx_draw.h"

static void lx_reset(Actor *a){
    LxPlayer *s=lx_players+(a-actors);
    if(s->id){
        TRACE("Luna fx reset instance=%u frames=%u draws=%u sources=%u missed=%u rejected=%u",
              s->id,s->frame,s->rendered,s->calls,s->missed,s->diagnosed);
        memset(s,0,sizeof *s);
    }
}
static void lx_dispose(void){
    free(lx_pixels);lx_pixels=NULL;lx_atlas_ok=0;
    memset(lx_players,0,sizeof lx_players);
    lx_pose=NULL;lx_send=NULL;lx_register=NULL;lx_world=NULL;
}
// All symbols are optional for the previous combat-only host. Content is
// bounded and generated locally; remove only the new declaration there.
static int lx_compatible(char *data,int size){
    const char key[]=",\"pose_joints\":[";
    if(lx_pose||!data||size<=0||size>65536)return size;
    for(int i=0;i+(int)sizeof key-1<size;++i){
        if(memcmp(data+i,key,sizeof key-1))continue;
        int end=i+sizeof key-1;
        while(end<size&&(data[end]==','||(data[end]>='0'&&data[end]<='9')))++end;
        if(end>=size||data[end]!=']')return -1;
        ++end;
        memmove(data+i,data+end,(size_t)(size-end));
        return size-(end-i);
    }
    return size;
}
// The game's update can run concurrently with the previous scene. Publish
// once from host.frame, after that present. Do not retain controller pointers
// or replay the last frame after suspension, capture or a missed update.
static void lx_frame(const RmHostApi *api,void *user,const char *name,double dt){
    (void)api;(void)user;(void)name;(void)dt;
    for(unsigned i=0;i<COUNT(lx_players);++i){
        LxPlayer *s=lx_players+i;
        if(!s->ready)continue;
        s->ready=0;
        lx_camera.view=s->view;
        lx_collect(s);
        int rc=lx_submit();
        if(rc&&++s->diagnosed<=4)report("Luna FX: draw refused mask=%d vertices=%u indices=%u",rc,lx_draw.nv,lx_draw.ni);
        if(!rc&&lx_draw.ni)++s->rendered;
    }
}
static int lx_init(const RmHostApi *api){
    RmNativeSymbol ptr=rm_native_lookup(api,"rm_native_monster_pose_v1");
    if(!ptr){
        report("Luna FX: host lacks monster pose, continuing with combat and audio");
        return 1;
    }
    memcpy(&lx_pose,&ptr,sizeof ptr);
    ptr=rm_native_lookup(api,"rm_native_monster_world_v1");memcpy(&lx_world,&ptr,sizeof ptr);
    ptr=rm_native_lookup(api,"rm_native_scene_submit_v1");memcpy(&lx_send,&ptr,sizeof ptr);
    ptr=rm_native_lookup(api,"rm_native_scene_atlas_v1");memcpy(&lx_register,&ptr,sizeof ptr);
    if(!lx_register||!lx_send||!lx_world)return 0;
    int event=0;
    if(!api->event_add||api->event_add(api,"host.frame",0,lx_frame,NULL,&event))return 0;
    const int page=2048*1024*4;
    lx_pixels=malloc(page*2);
    if(!lx_pixels)return 0;
    for(int i=0;i<2;++i){
        void *data=NULL;int length=0;
        const char *path=i?"vfx/luna01.rgba":"vfx/luna00.rgba";
        int ok=!api->asset_read(api,path,&data,&length)&&data&&length==page;
        if(ok)memcpy(lx_pixels+i*page,data,page);
        if(data)api->asset_free(data);
        if(!ok){lx_dispose();return 0;}
    }
    return 1;
}
static bool lx_open(void){
    if(lx_atlas_ok)return true;
    if(!lx_pixels||!lx_register)return false;
    RmSceneAtlasV1 atlas={sizeof atlas,RM_SCENE_VERSION_V1,2048,2048,2048*2048*4,lx_pixels};
    if(lx_register(host,&atlas))return false;
    free(lx_pixels);lx_pixels=NULL;
    lx_atlas_ok=1;
    report("Luna FX: registered %u tiles, %u layers, %u programs",
           (unsigned)COUNT(lx_tiles),(unsigned)COUNT(lx_layers),(unsigned)COUNT(lx_programs));
    return true;
}
static void lx_advance(LxPlayer *s,float delta){
    for(unsigned i=0;i<COUNT(s->sys);++i)if(s->sys[i].prog)s->sys[i].age+=s->delta;
    for(unsigned i=0;i<COUNT(s->pt);++i)if(s->pt[i].em)s->pt[i].t+=s->delta;
    s->delta=re_clip(delta,0,6);
    s->time+=s->delta;
    ++s->frame;
}
static LxPlayer *lx_tick(Actor *a,const View *v,const Phase *phase,unsigned key,float local,unsigned bits){
    if(!lx_pose)return NULL;
    LxPlayer *s=lx_players+(a-actors);
    const Frame *f=&v->base;
    if(f->flags&RM_MONSTER_CAPTURED){lx_reset(a);return NULL;}
    // A reaction SEEK advances the action timeline only. Keep independent
    // ice chips, status loops and pending projectiles on their own clock.
    if(s->id&&(s->id!=f->instance||f->flags&(RM_MONSTER_AREA_CHANGED|RM_MONSTER_SPAWN)))
        lx_reset(a);
    bool fresh=!s->id;
    if(fresh){
        s->id=f->instance;s->seed=lx_hash(f->instance^0xa1c39fu);
        s->previous=-1.f;s->source=~0u;
    }
    lx_advance(s,f->delta);
    RmMonsterPoseV1 *q=&s->pose;
    q->size=sizeof *q;q->version=1;
    bool valid=!lx_pose(host,v,q)&&q->instance==f->instance&&q->joint_count==52;
    if(!valid){
        if(!s->paused)report("Luna FX: pose unavailable");
        *q=(RmMonsterPoseV1){0};
    }
    s->root=lx_flat(lx_v(f->position),f->yaw*DEG);
    RmMonsterWorldV1 world={.size=sizeof world,.version=1};
    if(lx_world(host,v,&world)||world.instance!=f->instance)world=(RmMonsterWorldV1){0};
    s->ground=(world.flags&RM_WORLD_FLOOR)?world.floor:s->root.p.y;
    if(lx_open()&&valid&&(q->flags&RM_POSE_CAMERA_V1)){
        ReCamera camera={.far_z=q->far_z,.near_z=q->near_z,.aspect=q->aspect,.fov=q->fov,
                         .eye=lx_v(q->eye),.target=lx_v(q->target),.up=lx_v(q->up)};
        s->paused=!re_begin(&lx_camera,&camera);
    }else ++s->paused;
    if(fresh||s->frame==30||s->paused==120){
        const float (*head)[3]=rm_monster_pose_joint(q,7);
        const float (*tip)[3]=rm_monster_pose_joint(q,10);
        float err=head?lx_len(lx_sub(lx_v(head[3]),lx_v(v->joint[0]))):-1;
        float tip_err=tip?lx_len(lx_sub(lx_v(tip[3]),lx_v(v->joint[1]))):-1;
        report("Luna FX: pose=%u mask=%08x,%08x camera=%u enabled=%u fov=%.2f aspect=%.3f clip=%.2f,%.2f head=%.3f muzzle=%.3f",
               q->joint_count,q->joint_mask[0],q->joint_mask[1],q->flags,!s->paused,q->fov,
               q->aspect,q->near_z,q->far_z,err,tip_err);
    }
    lx_states(s,a,v,bits,&world);
    lx_motion(s,a,v,phase,key,local);
    return s;
}
static void lx_finish(LxPlayer *s,const View *v){
    if(!s)return;
    lx_simulate(s,v);
    s->ready=!s->paused;
    s->last_move=v->base.move;
    if(s->ready)s->view=lx_camera.view;
}
