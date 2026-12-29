#pragma once
#include "fx_state.h"

// The Sunbreak emitter clock is fixed at 60 ticks/s. Its source motion
// clock may be slowed independently by the action or by a hit reaction.
static LxBase lx_bind(LxPlayer *s,const LxEmitter *e){
    const LxLayer *l=e->layer;
    const LxSystem *p=e->parent;
    LxBase b=lx_joint(s,l->joint,p->base);
    b=lx_parent_axes(b,l->axes);
    b.p=lx_at(&b,lx_mul(l->pos,p->scale));
    return lx_rotation(b,l->rot);
}
static ReVec lx_scatter(LxPlayer *s,const LxLayer *l,ReVec *out){
    float az=LX_TAU*lx_rand(s),y=lx_rand(s)*2-1;
    float rad=sqrtf(fmaxf(0,1-y*y));
    ReVec dir=re_vec(cosf(az)*rad,y,sinf(az)*rad),offset={0};
    if(l->shape>=0){
        ReVec r=lx_jitter(s,l->extent,l->spread);
        if(l->shape==0){
            ReVec u=lx_jitter(s,re_vec(0,0,0),re_vec(1,1,1));
            offset=lx_mul(r,u);
        }else if(l->shape==1){
            offset=lx_mul(r,dir);
        }else{
            float u=sqrtf(lx_rand(s));
            offset=lx_mul(r,re_vec(cosf(az)*u,sinf(az)*u,2*lx_rand(s)-1));
        }
        LxBase shape=lx_rotation(lx_flat(re_vec(0,0,0),0),l->shape_rot);
        offset=lx_vector(&shape,offset);
    }
    ReVec aim=lx_jitter(s,l->direction,l->deviation);
    if(l->vel_type==1)aim=lx_dir(lx_sub(offset,l->origin),dir);
    else if(l->vel_type==2)aim=dir;
    aim=lx_mul(aim,l->weights);
    *out=re_mul(aim,lx_variance(s,l->speed));
    return offset;
}
static LxParticle *lx_allocate(LxPlayer *s){
    for(unsigned i=0;i<COUNT(s->pt);++i){
        unsigned index=s->next_particle;
        if(++s->next_particle==COUNT(s->pt))s->next_particle=0;
        if(!s->pt[index].em)return s->pt+index;
    }
    ++s->missed;return NULL;
}
static bool lx_birth(LxPlayer *s,LxEmitter *e,float age){
    const LxLayer *l=e->layer;
    LxParticle *p=lx_allocate(s);
    if(!p)return false;
    *p=(LxParticle){.em=e,.birth=e->base,.t=age,.seed=lx_hash(s->seed)};
    ++e->count;
    p->rise=lx_frames(s,l->life[0]);p->keep=lx_frames(s,l->life[1]);p->fade=lx_frames(s,l->life[2]);
    p->seedf=lx_rand(s);
    p->offset=lx_scatter(s,l,&p->velocity);
    p->drag=re_clip(lx_variance(s,l->drag),0,1.1f);
    p->gravity=lx_variance(s,l->gravity);
    p->lock=re_unit(lx_variance(s,l->inherit));
    p->rot.x=lx_variance(s,l->angles[0]);p->rot.y=lx_variance(s,l->angles[1]);p->rot.z=lx_variance(s,l->angles[2]);
    p->spin.x=lx_variance(s,l->spin[0]);p->spin.y=lx_variance(s,l->spin[1]);p->spin.z=lx_variance(s,l->spin[2]);
    for(unsigned j=0;j<4;++j)p->dims[j]=lx_variance(s,l->dims[j]);
    p->uv=l->start+(unsigned)(lx_rand(s)*(l->limit-l->start));
    p->uv_rate=lx_mix(l->uv_rate.base,l->uv_rate.spread,lx_rand(s));
    p->variant=lx_hash(p->seed+33);
    return true;
}
static bool lx_held(const LxLayer *l){
    return l->flags&&l->type!=LX_GLINT&&l->type!=LX_STREAK&&l->loops==1;
}
static float lx_alpha(const LxParticle *p){
    const LxEmitter *e=p->em;
    const LxLayer *l=e->layer;
    const LxSystem *b=e->parent;
    float age=p->t,tail=age-(p->rise+p->keep);
    if(lx_held(l)){
        if(!b->stopped)tail=-1;
        else tail=b->age-b->release;
    }
    float fade=tail<0?1:p->fade>0?re_unit(1-tail/p->fade):0;
    if(b->stopped==2)fade*=re_unit(1-(b->age-b->release)/8);
    if(p->rise>0&&age<p->rise)fade*=age/p->rise;
    if(l->blink_rate>0){
        float u=(age/60.f)*l->blink_rate+p->seedf;
        fade*=lx_mix(l->blink_low,l->blink_high,.5f+.5f*sinf(u*LX_TAU));
    }
    return fade;
}
static bool lx_expired(const LxParticle *p){
    const LxSystem *b=p->em->parent;
    if(b->stopped==2&&b->age-b->release>=8)return true;
    if(lx_held(p->em->layer))return b->stopped&&b->age-b->release>=p->fade;
    return p->t>=p->rise+p->keep+p->fade;
}
static void lx_draw_path(LxPlayer *s,LxEmitter *e){
    LxTrail *h=e->trail;
    if(!h||e->parent->stopped||!e->count)return;
    LxPoint v={e->base.p,e->base.z,s->time};
    if(h->count){
        float step=lx_len(lx_sub(v.point,h->point[0].point));
        if(step>UNIT*7)h->count=0;
        else if(step<.2f||s->time-h->point[0].time<.35f){
            h->point[0]=v;return;
        }
    }
    if(h->count<COUNT(h->point))++h->count;
    memmove(h->point+1,h->point,(h->count-1)*sizeof v);
    h->point[0]=v;
}
// ParentOptions attenuates subsequent *motion*. Decreasing the weight
// between the original birth and current bind would pull ice chips back
// to the paw when the release window closes.
static ReVec lx_follow_axis(ReVec axis,const LxEmitter *e,float weight){
    ReVec local=re_vec(re_dot(axis,e->previous.x),re_dot(axis,e->previous.y),re_dot(axis,e->previous.z));
    return lx_dir(re_mix(axis,lx_vector(&e->base,local),weight),axis);
}
static void lx_follow(LxParticle *p){
    const LxEmitter *e=p->em;
    const LxLayer *l=e->layer;
    if(!l->local||e->parent->stopped)return;
    float w=p->lock;
    if(l->lock>0&&p->t>l->lock)w*=re_unit(1-(p->t-l->lock)/fmaxf(1,l->release));
    if(w<=0)return;
    if(w>=1&&(!(l->lock>0)||p->t<=l->lock)){p->birth=e->base;return;}
    LxBase *b=&p->birth;
    b->p=re_mad(b->p,lx_sub(e->base.p,e->previous.p),w);
    if(l->axes){
        b->x=lx_follow_axis(b->x,e,w);
        b->z=lx_follow_axis(b->z,e,w);
        b->y=lx_dir(re_cross(b->z,b->x),b->y);
        b->x=lx_dir(re_cross(b->y,b->z),b->x);
    }
}
static void lx_simulate(LxPlayer *s,const View *v){
    for(unsigned i=0;i<COUNT(s->sys);++i){
        LxSystem *b=s->sys+i;
        if(b->prog&&!b->fixed&&!b->stopped)b->base=lx_place(s,v,b);
    }
    for(unsigned i=0;i<COUNT(s->em);++i){
        LxEmitter *e=s->em+i;
        if(e->layer&&(!e->parent->stopped||e->parent->age==0)){
            e->previous=e->base;
            e->base=lx_bind(s,e);
        }
    }
    for(unsigned i=0;i<COUNT(s->pt);++i){
        LxParticle *p=s->pt+i;
        if(!p->em)continue;
        if(lx_expired(p)){--p->em->count;p->em=NULL;}
        else lx_follow(p);
    }
    for(unsigned i=0;i<COUNT(s->em);++i){
        LxEmitter *e=s->em+i;
        const LxLayer *l=e->layer;
        if(!l)continue;
        LxSystem *b=e->parent;
        // A finite detonation can have delayed shards after a 9-sample
        // request. A loop, held surface or interrupted cast cannot restart.
        if(b->stopped&&b->age>0&&
           (!l->loops||lx_held(l)||b->stopped==2||b->age-b->release>100))e->done=1;
        while(!e->done&&e->due<=b->age+.0001f){
            unsigned n=(unsigned)lx_frames(s,l->burst);
            if(l->type==LX_NODE||l->type==LX_RIBBON||l->type==LX_CHAIN)n=1;
            for(unsigned j=0;j<n&&e->count<l->maximum;++j){
                if(!lx_birth(s,e,b->age-e->due))break;
            }
            ++e->fired;
            if(l->loops&&e->fired>=l->loops)e->done=1;
            e->due+=fmaxf(1,lx_frames(s,l->interval));
        }
        if(e->done&&!e->count){
            if(e->trail)e->trail->used=0;
            if(!--b->children)b->prog=NULL;
            e->layer=NULL;continue;
        }
        lx_draw_path(s,e);
    }
}
static LxBase lx_position(const LxParticle *p){
    const LxEmitter *e=p->em;
    const LxLayer *l=e->layer;
    const LxSystem *b=e->parent;
    LxBase frame=p->birth;
    float t=fmaxf(0,p->t-l->vel_delay);
    ReVec d=re_mad(p->offset,p->velocity,lx_sum(1,p->drag,t)/60);
    if(l->orbital.base>0){
        float a=p->t*l->orbit_speed.base+p->seedf*LX_TAU;
        float r=l->orbital.base+(lx_noise(p->seed+11)*2-1)*l->orbital.spread;
        d=lx_add(d,re_vec(r*cosf(a),0,r*sinf(a)));
    }
    d=lx_mul(d,lx_mul(l->scale,b->scale));
    frame.p=lx_at(&frame,d);
    frame.p.y-=.5f*9.8f*UNIT*p->gravity*t*t/3600;
    return frame;
}
static ReVec lx_angles(const LxParticle *p){
    const LxLayer *l=p->em->layer;
    float t=fmaxf(0,p->t-l->spin_delay);
    return re_vec(p->rot.x+lx_sum(p->spin.x,l->spin_rate[0],t),
                  p->rot.y+lx_sum(p->spin.y,l->spin_rate[1],t),
                  p->rot.z+lx_sum(p->spin.z,l->spin_rate[2],t));
}
static ReVec lx_size(const LxParticle *p){
    const LxLayer *l=p->em->layer;
    float d[4];
    for(unsigned i=0;i<4;++i)
        d[i]=re_clip(p->dims[i]+lx_sum(l->grow[i],l->growth_rate[i],p->t),0,30);
    return re_mul(lx_mul(lx_mul(p->em->parent->scale,l->scale),re_vec(d[1],d[2],d[3])),d[0]);
}
static const ReTile *lx_texture(const LxParticle *p){
    const LxLayer *l=p->em->layer;
    if(l->patterns<=1)return lx_tiles+l->tile;
    float t=p->t*p->uv_rate;
    unsigned number=p->uv+(unsigned)fmaxf(0,t);
    if(l->uv_flags&1)number%=l->patterns;
    else if(number>=l->patterns)number=l->patterns-1;
    return lx_tiles+l->tile+number;
}
