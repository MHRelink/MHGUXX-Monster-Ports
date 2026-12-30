#include <stdint.h>
#include <stdbool.h>
#include <stdlib.h>
#include <stdarg.h>
#include <time.h>
#include "audio/luna_audio.h"
typedef struct {unsigned bank,slot,start,end,first,limit,mode,count;float turn,near_dist,far_dist;unsigned idle;} Phase;
typedef struct {unsigned key,offset,first,end;} Plan;
typedef struct {unsigned kind,first,end;float min,max,x,z,base_x,base_z;} Guide;
typedef struct {unsigned first,end,kind,disable_tired,anchor;} Cue;
typedef struct {float x,z,yaw,x2,z2,yaw2;} Mix;
typedef struct {const char *name;unsigned phase,n,control,end,action,follow;} Motion;
typedef struct {float x,z,yaw,speed,turn,bias;unsigned stance,guide,mix,face,bits;} Step;
typedef struct {unsigned first,end,range,follow;float pivot;} Face;
typedef struct {unsigned short id[3],count,original,aligned;} PoseClock;
typedef struct {unsigned offset,start,check,probe;} Lift;
#include "moves.inc"
#define DEFAULT RM_MONSTER_DEFAULT
#define BIT(i) (1u<<(i))
#define DEG 0.017453292519943f
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
typedef RmMonsterViewV2 View;
typedef RmMonsterControlV2 Cmd;
typedef RmMonsterFrameV1 Frame;
#include "think.h"
enum { RETARGET=1, PROTECT=2, KEEP_ICE=4, ICE_ADD=8, ICE_GROW=16, ICE_FULL=32,
       SHAKE_LIGHT=64, SHAKE_HEAVY=128, SHAKE_AIR=256, EYE_CLOSED=512 };

typedef struct {
    Think ai;
    unsigned id,rng,stance,form,searching,breaks,shatter,charged,first,hit,head,mask,forced;
    float age,ice,threshold,anger,stamina,tired,wait,prev,local;
    unsigned last_slot,active[16],phase,guide,idle;
    float ratio,sign,scale,add_x,add_z,segment_age,remaining,clock_scale;
    float anchor[3],direction,jump_x,jump_z,jump_progress;
    float crack_origin[3],crack_yaw,crack_age,beam_age;
    unsigned crack_kind;
    float lift_prev,pose_weight,fall_speed;
    unsigned pose_other,lifting,gates,break_mask,reaction_part,reaction_kind;
    float reaction_angle,reaction_time;
    float target_x,target_z,turn_goal,turn_last,turn_used,guide_heading;
    unsigned target_valid,turn_window,hold_part,rage_armed;
    float hold_age;
    uint32_t emitters[16];
    View last;
} Actor;
static Actor actors[8];
static const RmHostApi *host;
static RmNativeMonsterActionV1 action;
static RmNativeMonsterCombatV1 combat;
static RmNativeMonsterActionStateV1 status;
static RmNativeMonsterObservationV1 observation;
static RmNativeMonsterTraceV1 trace;
static const char *error;
static void report(const char *fmt,...) {
    char line[384];va_list args;va_start(args,fmt);
    vsnprintf(line,sizeof line,fmt,args);va_end(args);
    host->log(host,1,line);
}
#define TRACE(...) ((void)0)
static unsigned rnd(Actor *a,unsigned n) {
    a->rng=a->rng*1664525u+1013904223u;
    return (a->rng>>8)%n;
}
static float clamp(float x,float lo,float hi){return fmaxf(lo,fminf(hi,x));}
static int crossed(float prev,float sample,float t){return prev<t&&sample>=t;}
static int part_action(const View *v,unsigned kind,unsigned slot,unsigned value) {
    RmMonsterActionV1 q={.size=sizeof q,.version=1,.kind=kind,.slot=slot,.data.part.value=value};
    int rc=action(host,v,&q);
    if(rc)report("Luna part request rejected kind=%u slot=%u value=%u",kind,slot,value);
    return rc;
}
static void appearance(Actor *a,const View *v,Cmd *c,const Step *p) {
    const Frame *f=&v->base;
    bool dead=(f->flags&RM_MONSTER_SLAIN)&&!(f->flags&RM_MONSTER_CAPTURED);
    unsigned form=dead?0:a->form;
    bool up=a->stance!=0;
    unsigned mask=BIT(0)|BIT(form==2?2:form==1?3:1)|BIT(form==2?9:form==1?8:7);
    if(form)mask|=BIT(10);
    if(form==2)mask|=BIT(4)|BIT(5);
    else mask|=BIT(6);
    if(v->breaks[5])mask|=BIT(23);
    else mask|=BIT(13)|(form?BIT(11):0);
    if(v->breaks[0])mask|=BIT(24);
    if(v->breaks[0]>=2)mask|=BIT(25)|BIT(form==2?27:26);
    else mask|=BIT(14)|BIT(form==2?16:15);
    if(v->breaks[2])mask|=BIT(28)|(form==1?BIT(30):0);
    else mask|=BIT(17)|(form==2?0:BIT(form?21:19));
    if(v->breaks[3])mask|=BIT(29)|(form==1?BIT(31):0);
    else mask|=BIT(18)|(form==2?0:BIT(form?22:20));
    if((p->bits&EYE_CLOSED)||(dead&&f->move==M_PIT_DEATH))mask|=BIT(12);
    if(mask!=a->mask||(f->flags&RM_MONSTER_ENTRY)){
        c->draw_mask=~0u;c->draw_visible=mask;a->mask=mask;
        TRACE("Luna draw=%08x status=%u stance=%u hp=%u head=%u L=%u R=%u tail=%u",mask,form,a->stance,f->hp,v->breaks[0],v->breaks[2],v->breaks[3],v->breaks[5]);
    }
    if(dead)return;
    if(a->charged!=form+1 || (f->flags&(RM_MONSTER_AREA_CHANGED|RM_MONSTER_SPAWN))){
        c->flags|=RM_CONTROL_ZONES;
        c->alt_zones=form==2?127:form==1?24:0;
        if(form!=1||!part_action(v,RM_ACTION_HIT_ZONE,0,7))a->charged=form+1;
        TRACE("Luna zones=%u middle=%d form=%u",c->alt_zones,form==1,form);
    }
    if(up&&form==2){
        RmMonsterActionV1 q={.size=sizeof q,.version=1,.kind=RM_ACTION_MATERIAL,.slot=1,
                             .data.material={.flags=RM_MATERIAL_LIGHT,.light={2.3f,1.1f,.85f}}};
        action(host,v,&q);
    }
}
static void shatter(Actor *a) {
    a->shatter=0;a->form=0;a->stance=0;a->ice=0;a->threshold=0;
    a->wait=0;a->breaks++;a->ai.request=0;a->ai.queued=0;stop_sequence(&a->ai);
}
// GU flags pending (1), active (2), and ending (3) as enraged. Its own
// buildup can request 1 on a hit below the imported threshold. Only a
// positive timer confirms entry into the imported rage cycle.
static bool timed_rage(const Actor *a,const View *v){
    return (v->base.flags&RM_MONSTER_ENRAGED)&&(a->rage_armed||v->rage_left>0);
}
#include "response.h"
static void rage_cycle(Actor *a,const View *v,Cmd *c,bool changing){
    bool angry=timed_rage(a,v);
    Think *t=&a->ai;
    if(angry){
        if(!a->rage_armed){
            a->rage_armed=1;
            a->anger=0;
            t->queued|=CANCEL_ANGRY;
        }
        if(v->rage_left<=0){
            c->flags|=RM_CONTROL_RAGE;
            c->rage_frames=0;
            TRACE("Luna rage exit remaining=%.3f",v->rage_left);
        }
    }else{
        a->rage_armed=0;
        // Commit a timed rage only if the imported damage meter is full.
        // Otherwise discard GU's pending transition without losing credit.
        // On a blocked start the meter stays full for a retry next tick.
        bool start=a->anger>=LUNA_RAGE_LIMIT&&a->tired<=0;
        if(start||(v->base.flags&RM_MONSTER_ENRAGED)){
            c->flags|=RM_CONTROL_RAGE;
            c->rage_frames=start?LUNA_RAGE_FRAMES:0;
            TRACE("Luna rage request pending=%d meter=%.2f frames=%.2f",
                  !!(v->base.flags&RM_MONSTER_ENRAGED),a->anger,c->rage_frames);
        }
        t->queued&=~CANCEL_ANGRY;
        if(t->request==2)t->request=0;
        if(a->form==2&&!changing)a->form=1;
    }
    if(!changing){
        if(!a->form&&a->ice>=COLD_MAX)t->request=angry?2:1;
        if(a->form==1&&angry)t->request=2;
    }
}
static void physiology(Actor *a,const View *v,Cmd *c,const Step *p,const Phase *phase,float local,unsigned events) {
    const Frame *f=&v->base;
    (void)local;
    bool entry=f->flags&RM_MONSTER_ENTRY,hurt=f->flags&RM_MONSTER_REACTION,angry=timed_rage(a,v);
    if(f->flags&RM_MONSTER_SLAIN)return;
    if(p->stance)a->stance=p->stance-1;
    if(hurt&&recovery_stance[f->move]&&(f->flags&RM_MONSTER_END ||
        ((f->flags&RM_MONSTER_SEEK)&&phase==phases+motion[f->move].phase+motion[f->move].n-1))){
        a->stance=recovery_stance[f->move]-1;
        TRACE("Luna recover move=%s stance=%u",motion[f->move].name,a->stance);
    }
    Think *t=&a->ai;
    if(hurt)stop_sequence(t);
    const ActionSpec *s=current(t);
    // One payment per accepted AI action, including a near/far pose
    // variant. The action can contain a flight, landing and recovery.
    if(entry&&s&&!t->paid){
        t->paid=1;
        a->stamina=fmaxf(0,a->stamina-s->cost);
        if(s->cost)TRACE("Luna stamina move=%s cost=%u left=%.1f",motion[f->move].name,s->cost,a->stamina);
    }
    if(!hurt&&(events&ICE_ADD)){
        a->ice+=COLD_ADD*(f->hp*100<=f->max_hp*COLD_HP?COLD_RATE:1);
        a->wait=0;
        TRACE("Luna frost value=%.0f sample=%.1f age=%.1f",a->ice,local,a->age);
    }
    if(shattered_pose(f->move)&&(entry||a->last.base.move!=f->move)){
        TRACE("Luna shattered form=%u damage=%.1f breaks=%u",a->form,a->threshold,a->breaks);
        shatter(a);
        c->flags|=RM_CONTROL_DROP;c->drop_watch=11; // DropItemCreate Root
    }
    if(v->trap_left>0&&a->last.trap_left<=0&&a->tired>0){
        part_action(v,RM_ACTION_TRAP_BONUS,0,LUNA_TRAP_BONUS);
        TRACE("Luna tired trap before=%.1f bonus=%u",v->trap_left,LUNA_TRAP_BONUS);
    }
    if(fabsf(a->last.attack_rate-v->attack_rate)>.001f||v->trap_left>a->last.trap_left)
        TRACE("Luna rates attack=%.3f angry=%d trap=%.2f",v->attack_rate,angry,v->trap_left);
    bool changing=phase->bank==4&&phase->slot>=160&&phase->slot<=165;
    settle(a,v,p->bits);
    if(!hurt&&changing&&(events&(ICE_GROW|ICE_FULL))){
        // Upgrading middle ice must preserve damage already dealt to it.
        if(!a->form){a->threshold=0;a->shatter=0;}
        a->form=events&ICE_FULL?2:1;
        a->ice=0;t->request=0;
        TRACE("Luna ice grow=%u armor=%.1f limit=%u",a->form,a->threshold,ice_limits[a->breaks<4?a->breaks:3]);
    }
    if(v->breaks[0]==1&&!a->head&&v->break_remaining[0]>0){
        a->head=!part_action(v,RM_ACTION_BREAK_HP,0,LUNA_HEAD_SECOND);
        TRACE("Luna head stage 2 before=%d requested=%d",v->break_remaining[0],LUNA_HEAD_SECOND);
    }
    if(a->tired>0){
        a->tired-=f->delta;
        if(a->tired<=0){
            a->tired=0;a->stamina=LUNA_STAMINA_MAX;
            t->queued=(t->queued&~CANCEL_TIRED)|CANCEL_RESTED;
            TRACE("Luna tired end stamina=%.1f",a->stamina);
        }
    }else if(!angry&&a->stamina<=0){
        a->tired=LUNA_TIRED_FRAMES;t->queued=(t->queued&~CANCEL_RESTED)|CANCEL_TIRED;
        TRACE("Luna tired begin frames=%.1f",a->tired);
    }
    if((a->last.signals&RM_MONSTER_BLIND)&&!(v->signals&RM_MONSTER_BLIND)){
        t->blind=0;t->queued|=CANCEL_SIGHT;
    }
    rage_cycle(a,v,c,changing);
    if(!hurt&&t->charge&&!a->form&&!changing)a->wait+=f->delta;
    if(hurt&&entry){
        unsigned slot=f->action&255;
        if(slot==27||slot==28)a->stamina-=LUNA_EXHAUST_PENALTY;
        unsigned part=a->reaction_kind&&a->reaction_part<8?a->reaction_part:v->reaction_part&7;
        unsigned pose=reaction_pose(a,v,part);
        a->break_mask=0;a->reaction_kind=0;
        c->flags|=RM_CONTROL_REACTION;c->reaction_move=pose;
        TRACE("Luna reaction slot=%u part=%u pose=%s trap=%.1f status=%.1f",slot,part,motion[pose].name,v->trap_left,v->ailment_left);
    }
}
#include "locomotion.h"
#include "decision.h"
#include "vfx/luna_fx.h"
#include "shells.h"
#include "held.h"
static uint32_t tick(const View *v,Cmd *c) {
    const Frame *f=&v->base;
    if(v->version!=2||v->size!=sizeof *v||f->species!=181||!f->instance||f->move>=N_MOVES)return DEFAULT;
    Actor *a=NULL;
    for(unsigned i=0;i<COUNT(actors);++i)if(actors[i].id==f->instance)a=actors+i;
    if(f->flags&RM_MONSTER_SPAWN){
        if(!a)for(unsigned i=0;i<COUNT(actors);i++)if(!actors[i].id){a=actors+i;break;}
        if(!a)return DEFAULT;
        *a=(Actor){.id=f->instance,.rng=f->instance*131u+133u,.stamina=LUNA_STAMINA_MAX,.prev=-1};
        // A new solo hunt should not always repeat the first instance's lottery.
        a->rng^=(uint32_t)time(NULL)*2654435761u+(uint32_t)clock();
        c->flags|=RM_CONTROL_SPAWN_HP;c->spawn_hp=LUNA_TARGET_HP;
        report("Luna 0.7 Relink instance=%u hp=%u head=%d/%d rate=%.2f",a->id,c->spawn_hp,v->remaining[0],v->break_remaining[0],v->attack_rate);
    }
    if(!a)return DEFAULT;
    if(f->flags&(RM_MONSTER_RETIRED|RM_MONSTER_SUSPEND)){
        luna_audio_stop(a->id);
        lx_reset(a);
        if(f->flags&RM_MONSTER_RETIRED)*a=(Actor){0};
        else {
            stop_sequence(&a->ai);
            a->target_valid=0;a->ai.blind=0;a->hit=0;
            a->searching=a->first;a->crack_kind=0;
            memset(a->active,0,sizeof a->active);
        }
        return DEFAULT;
    }
    const Motion *m=motion+f->move;
    if(f->flags&(RM_MONSTER_ENTRY|RM_MONSTER_SEEK)||a->last.base.move!=f->move){
        a->prev=-1;a->local=-1;a->last_slot=~0u;
        if(f->flags&RM_MONSTER_ENTRY)a->hit=0;
        TRACE("Luna move=%s id=%u hp=%u hunter=%u d=%.1f angle=%.1f f=%.2f flags=%x age=%.1f",
              m->name,f->move,f->hp,v->hunter_hp,f->distance,f->bearing,f->sample,f->flags,a->age);
    }
    if((v->signals^a->last.signals)&RM_HUNTER_STUNNED)
        TRACE("Luna stun active=%d move=%s action=%x hp=%u",!!(v->signals&RM_HUNTER_STUNNED),m->name,v->hunter_action,v->hunter_hp);
    a->age+=f->delta;
    float cursor=source_time(f);
    unsigned frame=(unsigned)clamp(cursor,0,m->end);
    const Phase *phase=phases+m->phase;
    for(unsigned i=1;i<m->n&&phase[1].start<=frame;i++)++phase;
    float local=cursor-phase->start;
    if(a->last_slot!=phase->slot||a->phase!=phase->first)a->local=-1;
    const Plan *plan=active_plan(a,phase);
    unsigned events=track_events(a,plan,phase,local);
    if((events&RETARGET)||!a->target_valid||((f->flags&RM_MONSTER_ENTRY)&&!current(&a->ai)))
        lock_target(a,f);
    const Step *p=steps+plan->offset+frame-phase->start;
    if(a->local<0){
        begin_phase(a,f,phase);
        if(!phase->start)begin_pose(a,v);
        if(f->flags&RM_MONSTER_REACTION)
            TRACE("Luna reaction stage=%s source=%u/%u sample=%.1f",m->name,phase->bank,phase->slot,f->sample);
    }
    else a->segment_age+=f->delta;
    if(phase->idle<=3&&(local>=phase->end-1||(f->flags&RM_MONSTER_END)))a->idle=phase->idle;
    if(v->signals&RM_HUNTER_HIT){
        if(v->hunter_hp&&v->hunter_hp<a->last.hunter_hp&&(v->hunter_action>>16)==64)a->hit=1;
        TRACE("Luna contact %s hp=%u action=%x prone=%u",m->name,v->hunter_hp,v->hunter_action,a->hit);
    }
    c->gate_mask=16384;c->gate_set=(v->signals&RM_HUNTER_AIRBORNE)?16384:0;
    if((f->move==M_PIN&&(a->prev<LUNA_RELEASE||(v->signals&RM_HUNTER_GUIDED)))||f->move==M_POSITION||
       (m->action==33&&a->hit)){
        c->flags|=RM_CONTROL_GRIP|RM_CONTROL_GRIP_TUMBLE;
        // CatchConstBegin uses an offset from R_Finger_00. Guide until CatchRelease,
        // not merely until the last bite. GU retains control of recovery.
        c->drop_watch=f->move==M_PIN&&f->sample>=LUNA_BIND?13:12;
        if(v->hunter_action!=a->last.hunter_action)TRACE("Luna carry action=%x time=%.1f",v->hunter_action,f->sample);
    }
    // Enemy camera cues use two levels (Y amplitude .15 / .30).
    // Leave the camera and distance attenuation under the GU quest manager.
    if((events&(SHAKE_LIGHT|SHAKE_HEAVY))&&v->hunter_hp&&
       ((events&SHAKE_AIR)||!(v->signals&RM_HUNTER_AIRBORNE))){
        c->flags|=RM_CONTROL_SHAKE;c->shake=events&SHAKE_HEAVY?3:1;
        TRACE("Luna shake move=%s t=%.2f preset=%u",m->name,local,c->shake);
    }
    physiology(a,v,c,p,phase,local,events);appearance(a,v,c,p);
    if(!((v->signals&RM_MONSTER_LANDED)&&m->control==4&&!(f->flags&RM_MONSTER_ENTRY)))
        movement(a,f,phase,plan,p,local,c);
    airborne(a,v,phase,local);
    luna_audio_tick(v,phase->bank,phase->slot,local,a->form);
    LxPlayer *effects=lx_tick(a,v,phase,plan->key,local,p->bits);
    shells(a,v,plan,local);
    lx_finish(effects,v);
    held_pose(a,v);
    if(f->open_channels!=a->last.base.open_channels||v->hunter_hp!=a->last.hunter_hp||f->damage)
        TRACE("Luna hit move=%s sample=%.1f chan=%x dmg=%u hunter=%u signal=%x hp=%u head=%d/%d",m->name,f->sample,f->open_channels,f->damage,v->hunter_hp,v->signals,f->hp,v->remaining[0],v->break_remaining[0]);
    unsigned next=choose(a,v);
    a->last=*v;a->prev=f->sample;a->local=local;a->last_slot=phase->slot;
    return next;
}
RM_NATIVE_EXPORT const char *rmod_last_error(void){return error;}
RM_NATIVE_EXPORT uint32_t rmod_abi_min(void){return 17;}
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void){return 17;}
#define RESOLVE(dest,key) do{RmNativeSymbol ptr=rm_native_lookup(api,key);if(!ptr){error=key;return -1;}memcpy(&(dest),&ptr,sizeof ptr);}while(0)
RM_NATIVE_EXPORT int rmod_init(const RmHostApi *api) {
    RmNativeRegisterMonstersV2 reg;RmNativePcmV1 pcm;
    if(!api||!RM_HOST_HAS_FIELD(api,asset_free)||!api->asset_free||!api->log)return -1;
    // The finalized action IDs follow the world-controller extension.
    if(!rm_native_lookup(api,"rm_native_monster_world_v1")){error="rm_native_monster_world_v1";return -1;}
    RESOLVE(combat,"rm_native_monster_combat_v1");
    RESOLVE(reg,"rm_native_register_monsters_v2");RESOLVE(pcm,"rm_native_pcm_v1");
    RESOLVE(observation,"rm_native_monster_observation_v1");RESOLVE(action,"rm_native_monster_action_v1");
    RESOLVE(status,"rm_native_monster_action_state_v1");RESOLVE(trace,"rm_native_monster_trace_v1");
    host=api;error=NULL;
    if(!luna_audio_init(api,pcm)){error="Lunagaron audio pages unavailable";return -1;}
    if(!lx_init(api)){error="Lunagaron FX bank or scene API unavailable";return -1;}
    void *data=NULL;int size=0;
    if(api->asset_read(api,"content.json",&data,&size)){lx_dispose();error="Missing Lunagaron controller";return -1;}
    size=lx_compatible((char *)data,size);
    int rc=(!data||size<=0||size>65536)?-1:reg(api,data,(uint32_t)size,tick);
    api->asset_free(data);
    if(rc){lx_dispose();error="Controller not accepted";}
    return rc;
}
RM_NATIVE_EXPORT void rmod_shutdown(void){
    for(unsigned i=0;i<COUNT(actors);++i)if(actors[i].id)luna_audio_stop(actors[i].id);
    lx_dispose();
    memset(actors,0,sizeof actors);host=NULL;
}
