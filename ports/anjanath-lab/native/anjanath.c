#include "monster.h"
#include "brain.inc"
#include "motion.inc"
#ifdef ANJA_MEDIA
#include "camera.inc"
#include "observation.inc"
#include "audio.inc"
#include "fire.inc"
#include "contacts.inc"
#include "pose_control.inc"
#endif

#ifdef ANJA_DEBUG
static unsigned forced(Actor *s,const Frame *f,unsigned value) {
    if(getenv("ANJA_SWEEP")&&!DECIDE(f)&&!HURT(f)&&!SLAIN(f)&&TARGET(f))return DEFAULT;
    if(getenv("ANJA_ITEM_TEST") && !s->blind && !s->recover_test && !SLAIN(f) &&
       s->age<16*60 && !HURT(f) && (DECIDE(f)||(f->move==M_READY&&f->sample>=10)))return M_READY;
    const char *p=getenv("ANJA_TEST_MOVES");
    if(!p||!*p||SLAIN(f)||HURT(f)||!TARGET(f)||
       (!DECIDE(f)&&!(f->move==M_READY&&f->sample>=10)))return value;
    if(s->detached && getenv("ANJA_CUT_TEST"))return M_TAIL;
    for(unsigned i=0;i<s->forced_index;i++){
        const char *n=strchr(p,',');
        if(!n)return value;
        p=n+1;
    }
    unsigned n=(unsigned)strtoul(p,NULL,10);
    s->forced_index++;
    return n<MOVE_COUNT&&n!=M_DEATH?n:value;
}
#endif
static uint32_t tick(const View *v,Cmd *cmd) {
    const Frame *f=&v->base;
    if(v->version!=2||v->size!=sizeof(*v)||f->version!=1||f->size!=sizeof(*f)||
       !f->instance||f->species!=SPECIES||f->move>=MOVE_COUNT)return DEFAULT;
    Actor *s=find_actor(f->instance,(f->flags&RM_MONSTER_SPAWN)!=0);
    if(!s)return DEFAULT;
    if(f->flags&(RM_MONSTER_RETIRED|RM_MONSTER_SUSPEND)) {
#ifdef ANJA_MEDIA
        stop_actor(s->id);
        s->track=(ActionTrack){0};
#endif
        if(f->flags&RM_MONSTER_RETIRED)*s=(Actor){0};
        else TRACE("Anja suspended instance=%u heat=%.1f stamina=%.1f rage=%.1f fire=%u",
                   s->id,s->heat,s->stamina,s->rage,s->charged);
        return DEFAULT;
    }
    if(f->flags&RM_MONSTER_SPAWN) {
        uint32_t salt=(uint32_t)(fabsf(f->position[2])*768.f+fabsf(f->position[0])*131.f);
#ifdef ANJA_DEBUG
        salt=40531;
#endif
        reset(s,f->instance,salt);
        cmd->flags|=RM_CONTROL_SPAWN_HP;cmd->spawn_hp=SOLO_HP;
        report("Anja Iceborne MR instance=%u quest HP=%u/%u -> solo 18239, delta=%.3f rate=%.3f",s->id,
               f->hp,f->max_hp,f->delta,v->attack_rate);
        TRACE("Anja init pts=%d,%d,%d,%d,%d,%d,%d,%d sever=%d jointMask=%x",
              v->remaining[0],v->remaining[1],v->remaining[2],v->remaining[3],v->remaining[4],
              v->remaining[5],v->remaining[6],v->remaining[7],v->break_remaining[6],v->joint_mask);
    }
    if(f->flags&RM_MONSTER_AREA_CHANGED) {
#ifdef ANJA_MEDIA
        s->track=(ActionTrack){0};
#endif
        s->entry=1;s->combat=0;s->queue=DEFAULT;s->brain.running=0;s->draw=DEFAULT;
        s->held=s->carrying=s->connected=0;
        s->action=s->attack_pending=s->launched=0;
        s->zones=s->gates=DEFAULT;
        if(s->rage_active && isfinite(v->rage_left) && v->rage_left>=0.f)
            s->rage=fminf(s->rage,v->rage_left);
        TRACE("Anja resumed instance=%u heat=%.1f stamina=%.1f rage=%.1f fire=%u",
              s->id,s->heat,s->stamina,s->rage,s->charged);
    }
    if(ENTRY(f)) {
        s->moves++;
        s->prev=-1.f;s->attack_start=s->age;
        start_travel(s,f);
        TRACE("Anja move %s(%u) act=%u bank=%u d=%.0f a=%.1f p=%.0f,%.0f,%.0f hp=%u fire=%u rage=%.0f sta=%.0f mask=%x time=%.0f",
              move_names[f->move],f->move,s->action,s->brain.bank,f->distance,f->bearing,
              f->position[0],f->position[1],f->position[2],f->hp,s->charged,s->rage,s->stamina,f->broken_parts,s->age);
    }
    if(f->flags&RM_MONSTER_SEEK){
        s->prev=f->sample-.5f;s->sounded=0;
        TRACE("Anja status seek %s frame=%.1f",move_names[f->move],f->sample);
    }
    update_state(s,v,cmd);
    anatomy(s,v,cmd);
    forms(s,v,cmd);
#ifdef ANJA_DEBUG
    // Comparison fixture only. Never touch real break flags, HP, or rewards.
    if(getenv("ANJA_TEST_DRAW")) {
        unsigned intact=BIT(8)|BIT(9)|BIT(10);
        cmd->draw_mask|=intact|BIT(12)|BIT(13)|BIT(14)|BIT(15);
        cmd->draw_visible=(cmd->draw_visible&~intact)|BIT(12)|BIT(13)|BIT(14)|BIT(15);
    }
#endif
    update_motion(s,f,cmd);
#ifdef ANJA_MEDIA
    camera_update();
    sound_keys(s,v);
    if(action_enabled){
        contacts(s,v,cmd);
        animate_parts(s,v);
#ifdef ANJA_DEBUG
        if(getenv("ANJA_SWEEP")&&(ENTRY(f)||s->ticks%6==0||s->view.hunter_hp!=v->hunter_hp)){
            const FormPhase *p=&s->track.phase;
            TRACE("Anja state id=%u age=%.1f f=%.2f hp=%u d=%.1f pose=%x g=%x nose=%.1f fin=%.1f hot=%u flash=%.1f hit=%x fired=%x extra=%x,%x cmd=%u",
                  f->move,s->age,f->sample,v->hunter_hp,f->distance,s->draw,s->gates,p->nose,p->fin,
                  p->heated,p->flash,s->track.hit,s->track.fired,s->audio_view.joint_mask[0],
                  s->audio_view.joint_mask[1],s->track.issued);
        }
#endif
    }
    fire_keys(s,v);
#endif
    if(SLAIN(f)&&!s->died) {
        s->died=1;
        report("Anja %s, %u actions %u hits, head=%d legs=%d/%d tail=%d",
               (f->flags&RM_MONSTER_CAPTURED)?"captured":"slain",s->moves,s->hits,
               s->head,s->legs[0],s->legs[1],s->detached);
    }
    unsigned next=select_next(s,f,cmd);
#ifdef ANJA_DEBUG
    if(s->blind || HURT(f))s->recover_test=1;
    next=forced(s,f,next);
#endif
    s->prev=f->sample;s->view=*v;++s->ticks;
    return next;
}

RM_NATIVE_EXPORT const char *rmod_last_error(void) {return failure;}
// The media and manifest readers require the v17 host table. Do not retry
// initialization against a legacy v13 layout after a missing export.
RM_NATIVE_EXPORT uint32_t rmod_abi_min(void) {return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void) {return 17;}
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api) {
    failure=NULL;
    if(!api||!RM_HOST_HAS_FIELD(api,asset_free)||!RM_HOST_HAS_FIELD(api,log)||
       !api->asset_read||!api->asset_free||!api->log) {
        failure="Anjanath requires Relink native ABI v17 with asset and logging services.";
        return -1;
    }
    RmNativeRegisterMonstersV2 reg=NULL;
    AnjaSymbol symbol=ANJA_EXPORT(api,"rm_native_register_monsters_v2");
    _Static_assert(sizeof symbol==sizeof reg,"pointer size");
    memcpy(&reg,&symbol,sizeof reg);
    if(!reg){failure="Active Relink host does not expose rm_native_register_monsters_v2 to Anjanath.";return -1;}
    host=api;
    report("Anja: monster controller V2 resolved on the active Relink host");
    void *manifest=NULL;
    int n=0;
    const char *graph="content.json";
#ifdef ANJA_MEDIA
    EXT_SYMBOL("rm_native_monster_action_v1",send_action);
    EXT_SYMBOL("rm_native_monster_action_state_v1",read_action);
    EXT_SYMBOL("rm_native_monster_observation_v1",observe_monster);
    action_enabled=send_action && read_action && observe_monster;
    trace_terrain=NULL;
    if(action_enabled){
        graph="actions.json";
        EXT_SYMBOL("rm_native_monster_trace_v1",trace_terrain);
    }
    report("Anja v0.9: %s",trace_terrain?"actions v1 + grouped hits + live terrain":
           action_enabled?"actions v1 + V2, legacy hit order and initial jet range":
                          "legacy V2, static collision windows and baked poses");
#endif
    if(api->asset_read(api,graph,&manifest,&n)){
        failure=graph[0]=='a'?"Missing actions.json, reinstall the complete Anjanath v1.1 mod":"Missing content.json";
        host=NULL;return -1;
    }
    int rc=-1;
    if(!manifest||n<=0||n>65536)failure="Invalid monster manifest size";
#ifdef ANJA_MEDIA
    // Validate media before exposing a playable quest. Relink owns the PCM
    // pages and drops the whole owner on a failed load. Atlas staging is ours.
    if(!failure&&!load_audio())failure="Missing Iceborne voice bank or Relink PCM v1";
    if(!failure&&!load_fire())failure="Missing fire atlas or Relink scene API";
#endif
    if(!failure){
        // The host can unload and reinitialize the library in one process.
        memset(angles,0,sizeof angles);memset(speeds,0,sizeof speeds);
        memset(sounds,0,sizeof sounds);memset(shells,0,sizeof shells);
        init_indexes();
#ifdef ANJA_MEDIA
        rc=register_audio_controller(reg,manifest,(uint32_t)n,tick);
#else
        rc=reg(api,manifest,(uint32_t)n,tick);
#endif
        if(rc&&!failure)failure="Monster manifest rejected";
    }
    if(manifest)api->asset_free(manifest);
    if(rc){
#ifdef ANJA_MEDIA
        close_audio();
        close_fire();
#endif
        host=NULL;
    }
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void) {
#ifdef ANJA_MEDIA
    close_audio();
    close_fire();
    action_enabled=false;
    send_action=NULL;
    read_action=NULL;
    trace_terrain=NULL;
    observe_monster=NULL;
#endif
    memset(actors,0,sizeof actors);
    host=NULL;
}
