// One isolated emitter pool per live controller. Never use the hunt RNG.
#pragma once
#include "fx_data.h"

#define LX_TAU 6.283185307179586f
#define LX_PCOUNT 2304
#define LX_ECOUNT 384
#define LX_ICOUNT 64
#define LX_TRAIL 24
#define LX_HIST 24

typedef struct {ReVec p,x,y,z;} LxBase;
typedef struct { ReVec point,side; float time; } LxPoint;
typedef struct { unsigned used,count; LxPoint point[LX_HIST]; } LxTrail;

enum { LX_MOTION, LX_CONSTANT, LX_SHELL, LX_BURST };
typedef struct {
    const LxProgram *prog;
    const LxCue *cue;
    int mode,slot,shell;
    unsigned generation,children,stopped,fixed;
    float age,release,ttl,span;
    LxBase base;
    ReVec scale;
} LxSystem;
typedef struct {
    LxSystem *parent;
    const LxLayer *layer;
    float due;
    unsigned fired,count,done;
    LxBase base,previous;
    LxTrail *trail;
} LxEmitter;
typedef struct {
    LxEmitter *em;
    LxBase birth;
    ReVec offset,velocity,rot,spin;
    float dims[4],t,rise,keep,fade,drag,gravity,uv_rate,lock,seedf;
    unsigned seed,uv,variant;
} LxParticle;
typedef struct {
    unsigned id,seed,epoch,frame,source,phase_key,next_particle,missed;
    unsigned calls,rendered,paused,diagnosed,matched,ready,last_move;
    ReView view;
    float head_error,muzzle_error;
    float time,previous,ground,delta;
    float rearm[COUNT(lx_programs)];
    RmMonsterPoseV1 pose;
    LxBase root;
    LxSystem sys[LX_ICOUNT];
    LxEmitter em[LX_ECOUNT];
    LxParticle pt[LX_PCOUNT];
    LxTrail trails[LX_TRAIL];
} LxPlayer;
static LxPlayer lx_players[COUNT(actors)];
static RmNativeMonsterPoseV1 lx_pose;
static RmNativeMonsterWorldV1 lx_world;
static RmSceneSubmitFnV1 lx_send;
static RmSceneAtlasFnV1 lx_register;
static unsigned char *lx_pixels;
static int lx_atlas_ok;
static ReDraw lx_camera;
static inline ReVec lx_v(const float *v){return re_vec(v[0],v[1],v[2]);}
static inline ReVec lx_sub(ReVec a,ReVec b){return re_mad(a,b,-1);}
static inline ReVec lx_add(ReVec a,ReVec b){return re_mad(a,b,1);}
static inline ReVec lx_mul(ReVec a,ReVec b){return re_vec(a.x*b.x,a.y*b.y,a.z*b.z);}
static inline float lx_len(ReVec a){return sqrtf(re_dot(a,a));}
static inline ReVec lx_dir(ReVec a,ReVec fallback){return re_normalize(&a)?a:fallback;}
static inline float lx_mix(float a,float b,float f){return a+(b-a)*f;}
static inline float lx_fract(float a){return a-floorf(a);}
static inline unsigned lx_hash(unsigned x){
    x^=x>>16;x*=0x7feb352du;x^=x>>15;x*=0x846ca68bu;return x^(x>>16);
}
static inline float lx_noise(unsigned x){return (lx_hash(x)>>8)*(1.f/16777216.f);}
static inline float lx_rand(LxPlayer *s){
    s->seed=s->seed*1664525u+1013904223u;
    return (s->seed>>8)*(1.f/16777216.f);
}
static inline float lx_variance(LxPlayer *s,LxPair r){return r.base+(2.f*lx_rand(s)-1.f)*r.spread;}
static inline float lx_frames(LxPlayer *s,LxPair r){
    return r.spread>r.base?r.base+floorf(lx_rand(s)*(1+r.spread-r.base)):r.base;
}
static inline ReVec lx_jitter(LxPlayer *s,ReVec mid,ReVec span){
    float x=lx_rand(s),y=lx_rand(s),z=lx_rand(s);
    return lx_add(mid,lx_mul(span,re_vec(2*x-1,2*y-1,2*z-1)));
}
static inline float lx_sum(float scale,float factor,float t){
    if(scale==0 || t<=0)return 0;
    if(fabsf(factor-1)<.0001f)return scale*t;
    return scale*(1-powf(fmaxf(0,factor),t))/(1-factor);
}
static inline LxBase lx_flat(ReVec p,float yaw){
    float a=cosf(yaw),b=sinf(yaw);
    return (LxBase){p,{a,0,-b},{0,1,0},{b,0,a}};
}
static inline LxBase lx_aim(ReVec p,ReVec z,ReVec x){
    z=lx_dir(z,re_vec(0,0,1));
    ReVec side=lx_dir(re_cross(re_vec(0,1,0),z),x);
    return (LxBase){p,side,lx_dir(re_cross(z,side),re_vec(0,1,0)),z};
}
static inline ReVec lx_vector(const LxBase *b,ReVec x){
    return re_mad(re_mad(re_mul(b->x,x.x),b->y,x.y),b->z,x.z);
}
static inline ReVec lx_at(const LxBase *b,ReVec q){return re_mad(b->p,lx_vector(b,q),UNIT);}
static inline void lx_turn(ReVec *x,ReVec *y,float angle){
    if(angle==0)return;
    float c=cosf(angle),s=sinf(angle);
    ReVec z=re_mad(re_mul(*x,c),*y,s);
    *y=re_mad(re_mul(*y,c),*x,-s);*x=z;
}
static inline LxBase lx_rotation(LxBase b,ReVec r){
    lx_turn(&b.z,&b.x,r.y);
    lx_turn(&b.y,&b.z,r.x);
    lx_turn(&b.x,&b.y,r.z);
    return b;
}
static LxBase lx_joint(const LxPlayer *s,int j,LxBase fallback){
    if(j<0)return fallback;
    const float (*m)[3]=rm_monster_pose_joint(&s->pose,(unsigned)j);
    if(!m)return fallback;
    ReVec p=lx_v(m[3]);
    if(lx_len(lx_sub(p,s->root.p))>5000)return fallback;
    return (LxBase){p,lx_dir(lx_v(m[0]),fallback.x),lx_dir(lx_v(m[1]),fallback.y),
                    lx_dir(lx_v(m[2]),fallback.z)};
}
static LxBase lx_parent_axes(LxBase b,unsigned axes){
    if(axes==7)return b;
    if(!axes)return lx_flat(b.p,0);
    if(axes==2)return lx_flat(b.p,atan2f(b.z.x,b.z.z));
    float yaw=(axes&2)?atan2f(b.z.x,b.z.z):0;
    float pitch=(axes&1)?asinf(re_clip(-b.z.y,-1,1)):0;
    float roll=(axes&4)?atan2f(b.x.y,b.y.y):0;
    return lx_rotation(lx_flat(b.p,yaw),re_vec(pitch,0,roll));
}
static float lx_floor(const LxPlayer *s,const View *v,ReVec p){
    RmMonsterTraceV1 ray={.size=sizeof ray,.version=1};
    RmMonsterTraceResultV1 result={.size=sizeof result,.version=1};
    ray.start[0]=ray.end[0]=p.x;ray.start[2]=ray.end[2]=p.z;
    ray.start[1]=p.y+UNIT*1.6f;ray.end[1]=p.y-UNIT*10;
    if(!trace(host,v,&ray,&result)&&(result.flags&RM_TRACE_HIT))return result.position[1]+1.f;
    return s->ground;
}
static LxBase lx_place(LxPlayer *s,const View *v,LxSystem *b){
    const LxProgram *p=b->prog;
    const LxCue *q=b->cue;
    int j=q&&q->joint>=0?q->joint:p->joint;
    LxBase base=lx_joint(s,j,s->root);
    if(p->level==2)base=lx_flat(base.p,v->base.yaw*DEG);
    base.p=lx_at(&base,p->offset);
    base=lx_rotation(base,p->rotation);
    if(q){
        base.p=lx_at(&base,lx_mul(q->offset,p->scale));
        base=lx_rotation(base,q->rotation);
    }
    if(p->tag==LX_TAG(1000,1006)){
        // Chin_00 can go into the floor or under the skull during the
        // prone loop. Keep both layers on the authored jaw in XZ. Lift
        // the emitter just past the cheek when the jaw is low, before
        // scattering, and retain scene depth testing and the original UVs.
        float ground=lx_floor(s,v,base.p);
        const float (*head)[3]=rm_monster_pose_joint(&s->pose,7);
        float forehead=head?head[3][1]+1.05f*UNIT:ground;
        float y=re_clip(forehead,ground+1.55f*UNIT,ground+2.4f*UNIT);
        base.p.y=fmaxf(base.p.y,y);
    }
    if(p->ground){
        base.p.y=lx_floor(s,v,base.p);
        base=lx_flat(base.p,atan2f(base.z.x,base.z.z));
    }
    return base;
}
static void lx_end(LxSystem *p){
    if(!p->stopped){p->release=p->age;p->stopped=1;}
}
static LxSystem *lx_start_at(LxPlayer *s,const View *v,unsigned program,int mode,const LxCue *q,
                             const LxBase *initial){
    if(!s||!s->id||program>=COUNT(lx_programs))return NULL;
    const LxProgram *p=&lx_programs[program];
    LxSystem *b=NULL;
    for(unsigned i=0;i<COUNT(s->sys);++i)if(!s->sys[i].prog){b=&s->sys[i];break;}
    if(!b){++s->missed;return NULL;}
    *b=(LxSystem){.prog=p,.generation=s->epoch,.mode=mode,.cue=q,.slot=-1,.shell=-1,
        .scale=q?lx_mul(p->scale,q->scale):p->scale,.ttl=12};
    if(initial)b->base=*initial;
    else if(mode!=LX_SHELL)b->base=lx_place(s,v,b);
    b->fixed=initial||p->detach||mode==LX_SHELL;
    unsigned n=0;
    for(unsigned i=0;i<COUNT(s->em)&&n<p->count;++i){
        LxEmitter *e=s->em+i;
        if(e->layer)continue;
        const LxLayer *l=&lx_layers[lx_refs[p->first+n++]];
        *e=(LxEmitter){.parent=b,.layer=l,.due=lx_frames(s,l->emit)};
        ++b->children;
        if(l->type==LX_RIBBON||l->type==LX_CHAIN){
            for(unsigned j=0;j<COUNT(s->trails);++j)if(!s->trails[j].used){
                e->trail=s->trails+j;*e->trail=(LxTrail){.used=1};break;
            }
            if(!e->trail)++s->missed;
        }
    }
    if(n<p->count)s->missed+=p->count-n;
    if(!b->children){b->prog=NULL;return NULL;}
    ++s->calls;
    TRACE("Luna fx tag=%u-%u mode=%d parts=%u pos=%.1f,%.1f,%.1f now=%.2f",p->tag/10000,p->tag%10000,mode,
          b->children,b->base.p.x,b->base.p.y,b->base.p.z,s->time);
    return b;
}
static LxSystem *lx_start(LxPlayer *s,const View *v,unsigned program,int mode,const LxCue *q){
    return lx_start_at(s,v,program,mode,q,NULL);
}
static unsigned lx_find(unsigned tag){
    for(unsigned i=0;i<COUNT(lx_programs);++i)if(lx_programs[i].tag==tag)return i;
    return COUNT(lx_programs);
}
static const LxSequence *lx_sequence(unsigned id,unsigned key){
    unsigned lo=0,hi=COUNT(lx_sequences);
    while(lo<hi){
        unsigned m=lo+(hi-lo)/2;
        const LxSequence *r=lx_sequences+m;
        if(r->source<id||(r->source==id&&r->key<key))lo=m+1;
        else hi=m;
    }
    if(lo<COUNT(lx_sequences)&&lx_sequences[lo].source==id&&lx_sequences[lo].key==key)
        return lx_sequences+lo;
    return key?lx_sequence(id,0):NULL;
}

static void lx_const(LxPlayer *s,const View *v,unsigned tag,bool on){
    for(unsigned i=0;i<COUNT(s->sys);++i){
        LxSystem *b=s->sys+i;
        if(b->prog&&!b->stopped&&b->mode==LX_CONSTANT&&b->prog->tag==tag){
            if(!on)lx_end(b);
            return;
        }
    }
    if(on)lx_start(s,v,lx_find(tag),LX_CONSTANT,NULL);
}
static void lx_states(LxPlayer *s,Actor *a,const View *v,unsigned bits,const RmMonsterWorldV1 *w){
    unsigned f=v->base.flags,st=v->signals;
    bool live=!(f&(RM_MONSTER_SLAIN|RM_MONSTER_CAPTURED));
    bool sleep=live&&(st&RM_MONSTER_ASLEEP),awake=live&&!sleep;
    bool eyes=awake&&!(bits&EYE_CLOSED)&&(f&RM_MONSTER_ENRAGED);
    bool breath=awake&&a->form&&!a->tired;
    lx_const(s,v,LX_TAG(1050,900),breath);
    lx_const(s,v,LX_TAG(1050,901),eyes);
    lx_const(s,v,LX_TAG(150,60),live&&a->form&&a->stance);
    lx_const(s,v,LX_TAG(150,61),live&&a->form&&!a->stance);
    lx_const(s,v,LX_TAG(1000,1000),awake&&a->tired>0);
    lx_const(s,v,LX_TAG(1000,1001),sleep);
    lx_const(s,v,LX_TAG(1000,1002),awake&&(st&RM_MONSTER_PARALYZED)&&!(st&RM_MONSTER_SHOCK_TRAP));
    lx_const(s,v,LX_TAG(1000,1003),awake&&(st&RM_MONSTER_SHOCK_TRAP));
    lx_const(s,v,LX_TAG(1000,1004),live&&(w->ailments&2));
    lx_const(s,v,LX_TAG(1000,1006),awake&&(st&RM_MONSTER_STUNNED));
    if(!a->last.base.instance||!live)return;
    if((f&RM_MONSTER_ENRAGED)&&!(a->last.base.flags&RM_MONSTER_ENRAGED))
        lx_start(s,v,lx_find(LX_TAG(1000,1005)),LX_BURST,NULL);
    const unsigned parts[6]={1000,0,1010,1015,0,1025};
    for(unsigned j=0;j<COUNT(parts);++j)if(parts[j]&&v->breaks[j]>a->last.breaks[j]){
        lx_start(s,v,lx_find(LX_TAG(1050,parts[j])),LX_BURST,NULL);
    }
    // A one-shot with no authored bone. Use the actual GU contact, never
    // the player's root or a poison tick. It is independent of part breaks.
    if(a->form&&v->base.damage&&!(a->gates&KEEP_ICE)){
        for(unsigned i=0;i<w->event_count&&i<COUNT(w->events);++i){
            const RmMonsterContactV1 *hit=w->events+i;
            if(hit->kind!=RM_EVENT_DAMAGE||!hit->amount)continue;
            ReVec pos=lx_v(hit->position);
            if(!(lx_len(lx_sub(pos,s->root.p))<UNIT*12))continue;
            LxSystem *b=lx_start(s,v,lx_find(LX_TAG(150,500)),LX_BURST,NULL);
            if(b){b->base.p=pos;b->fixed=1;}
        }
    }
}
static bool lx_filter(unsigned tag,const Actor *a,const View *v,unsigned source){
    // Third-page condition on the charging animation. GU carries two
    // armour levels, so select one variant, never stack every branch.
    if(tag>=LX_TAG(50,300)&&tag<=LX_TAG(50,303)){
        unsigned stage=a->form==2?302:a->form?303:((source&65535)==676?301:300);
        return tag==LX_TAG(50,stage);
    }
    if(tag==LX_TAG(50,304))return a->form||v->base.move==M_RELAX;
    return true;
}
// Unlike an ordinary VFXRangeTrack this can first make contact part-way
// through the window. Track offsets are relative to the actor, before the
// provider's flip. A continuing loop follows the surface only while valid.
static void lx_landing(LxPlayer *s,const View *v,const LxCue *cue){
    const LxProgram *p=lx_programs+cue->program;
    LxSystem *active=NULL;
    for(unsigned j=0;j<COUNT(s->sys);++j){
        LxSystem *b=s->sys+j;
        if(b->prog==p&&!b->stopped&&b->cue==cue&&b->generation==s->epoch){
            active=b;
            break;
        }
    }
    if(!active&&s->rearm[cue->program]>s->time)return;
    LxBase base=lx_joint(s,cue->joint,s->root);
    base.p=lx_at(&base,lx_add(cue->offset,p->offset));
    RmMonsterTraceV1 ray={.size=sizeof ray,.version=1};
    RmMonsterTraceResultV1 hit={.size=sizeof hit,.version=1};
    ray.start[0]=ray.end[0]=base.p.x;ray.start[2]=ray.end[2]=base.p.z;
    ray.start[1]=base.p.y+.15f*UNIT;
    ray.end[1]=base.p.y-p->search*UNIT;
    if(trace(host,v,&ray,&hit)||!(hit.flags&RM_TRACE_HIT)||
       !(hit.position[1]>=ray.end[1]-.01f&&hit.position[1]<=ray.start[1]+.01f)){
        if(active)lx_end(active);
        return;
    }
    base.p.y=hit.position[1]+1;
    base=lx_rotation(lx_rotation(base,cue->rotation),p->rotation);
    if(active){
        active->base=base;
        return;
    }
    if(lx_start_at(s,v,cue->program,LX_MOTION,cue,&base)){
        // The selected elements have TimerForceRequest=false, so the
        // interval gates reacquisition, never a second overlapping loop.
        s->rearm[cue->program]=s->time+p->interval+p->jitter*(lx_rand(s)*2-1);
    }
}
static void lx_motion(LxPlayer *s,Actor *a,const View *v,const Phase *ph,unsigned key,float t){
    const Frame *f=&v->base;
    unsigned id=(ph->bank<<16)|ph->slot;
    bool restart=a->local<0||s->source!=id||s->phase_key!=key||t<s->previous-.001f;
    if(restart){
        s->source=id;s->phase_key=key;++s->epoch;
        memset(s->rearm,0,sizeof s->rearm);
    }
    float prev=restart?-1:s->previous;
    s->previous=t;
    for(unsigned i=0;i<COUNT(s->sys);++i){
        LxSystem *b=s->sys+i;
        if(!b->prog||b->stopped)continue;
        if(b->mode==LX_MOTION&&(b->generation!=s->epoch||t>=b->cue->end)){
            lx_end(b);
            if(b->generation!=s->epoch&&(f->flags&RM_MONSTER_REACTION))b->stopped=2;
        }
        if(b->mode==LX_BURST&&b->age>=b->ttl)lx_end(b);
        if(b->mode==LX_SHELL&&(f->flags&RM_MONSTER_SLAIN))lx_end(b);
    }
    const LxSequence *row=lx_sequence(id,key);
    if(!row||t<0||f->flags&RM_MONSTER_CAPTURED)return;
    for(unsigned i=0;i<row->count;++i){
        const LxCue *cue=lx_cues+row->first+i;
        if(t<cue->start)continue;
        if(lx_programs[cue->program].search>0){
            if(t<cue->end)lx_landing(s,v,cue);
            continue;
        }
        if(prev>=cue->start)continue;
        if((f->flags&RM_MONSTER_SEEK||restart)&&t>=cue->end&&t>cue->start+1)continue;
        unsigned tag=lx_programs[cue->program].tag;
        if(!lx_filter(tag,a,v,id))continue;
        LxSystem *b=lx_start(s,v,cue->program,LX_MOTION,cue);
        if(b&&t>=cue->end)lx_end(b);
    }
}
static void lx_shell_begin(Actor *a,const View *v,unsigned slot,unsigned id,const float *p,const float *q){
    if(!lx_pose)return;
    LxPlayer *s=lx_players+(a-actors);
    if(!s->id||s->id!=a->id||id>=COUNT(lx_shell_program)||lx_shell_program[id]<0)return;
    LxSystem *b=lx_start(s,v,(unsigned)lx_shell_program[id],LX_SHELL,NULL);
    if(!b)return;
    b->slot=(int)slot;b->shell=(int)id;
    ReVec start=lx_v(p),z=id==1?lx_v(q):lx_sub(lx_v(q),start);
    if(id==10||id==1)b->base=lx_aim(start,z,s->root.x);
    else b->base=lx_flat(start,a->direction);
    if(id==11)b->base.p.y=s->ground;
    b->span=lx_len(z);
    TRACE("Luna fx shell=%u slot=%u start=%.2f,%.2f,%.2f span=%.1f",id,slot,start.x,start.y,start.z,b->span);
}
static void lx_shell_step(Actor *a,unsigned slot,const RmMonsterActionStateV1 *r){
    if(!lx_pose)return;
    LxPlayer *s=lx_players+(a-actors);
    if(!s->id||s->id!=a->id)return;
    for(unsigned i=0;i<COUNT(s->sys);++i){
        LxSystem *b=s->sys+i;
        if(!b->prog||b->mode!=LX_SHELL||b->slot!=(int)slot||b->stopped)continue;
        if(r->status!=RM_ACTION_IDLE&&r->status!=RM_ACTION_REJECTED){
            ReVec end=lx_v(r->end);
            if(b->shell==1){
                ReVec travel=lx_sub(end,b->base.p);
                if(lx_len(travel)>.01f)b->base=lx_aim(end,travel,b->base.x);
                b->base.p=end;
            }else if(b->shell==10){
                ReVec p=lx_v(r->start),travel=lx_sub(end,p);
                b->base=lx_aim(p,travel,b->base.x);
                b->span=lx_len(travel);
            }else if(b->shell==11){
                b->base.p=lx_v(r->start);b->base.p.y=s->ground;
            }
        }
        if(r->status!=RM_ACTION_ACTIVE){
            lx_end(b);
            if(r->status==RM_ACTION_CANCELLED||r->status==RM_ACTION_REJECTED)b->stopped=2;
            TRACE("Luna fx end=%d slot=%u position=%.1f,%.1f,%.1f span=%.1f age=%.1f",
                  b->shell,slot,b->base.p.x,b->base.p.y,b->base.p.z,b->span,b->age);
        }
    }
}
