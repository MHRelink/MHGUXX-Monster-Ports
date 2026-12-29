// Shell damage goes through GU contacts. Restrained follow-ups live in the move timeline.
static void volume(Actor *a,const View *v,unsigned slot,unsigned row,unsigned id,const float *p,const float *q,
                   float radius,float frames,int launch,unsigned group) {
    RmMonsterActionStateV1 state={.size=sizeof state,.version=1};
    if(status(host,v,slot,&state))return;
    bool busy=state.status==RM_ACTION_ACTIVE;
    if(busy&&(launch||state.kind!=RM_ACTION_ATTACK))return;
    RmMonsterActionV1 k={.size=sizeof k,.version=1,.slot=slot,.kind=busy?RM_ACTION_RESHAPE:launch?RM_ACTION_LAUNCH:RM_ACTION_ATTACK};
    k.data.attack.row=row;k.data.attack.frames=frames;k.data.attack.radius=radius;
    memcpy(k.data.attack.start,p,12);
    if(launch)memcpy(k.data.attack.velocity,q,12);
    else {memcpy(k.data.attack.end,q,12);if(!busy)k.data.attack.flags=RM_ACTION_CLIP_TERRAIN;}
    if(!busy)rm_monster_hit_group(&k,group,5);
    int result=action(host,v,&k);
    if(!busy&&!result){
        a->active[slot]=id+1;
        a->emitters[slot]=luna_audio_shell(v,id,p);
        lx_shell_begin(a,v,slot,id,p,q);
        TRACE("Luna shell=%u slot=%u pos=%.1f,%.1f,%.1f end=%.1f,%.1f,%.1f",id,slot,p[0],p[1],p[2],q[0],q[1],q[2]);
    }
    if(result)TRACE("Luna rejected shape %u slot=%u",id,slot);
}
typedef struct {unsigned time;float x,z,radius;} Child;
#include "shells.inc"
static unsigned next_slot(const Actor *a){
    // Independent launches may outlive the move that emitted them.
    for(unsigned i=1;i<COUNT(a->active);i++)if(!a->active[i])return i;
    return COUNT(a->active);
}
static void floor_shell(Actor *a,const View *v,unsigned row,unsigned id,const float *origin,
                        float yaw,float x,float z,float radius,float frames,unsigned group){
    unsigned slot=next_slot(a);
    if(slot>=COUNT(a->active))return;
    float pt[3]={origin[0]+x*cosf(yaw)+z*sinf(yaw),origin[1],origin[2]+z*cosf(yaw)-x*sinf(yaw)};
    RmMonsterTraceV1 cast={.size=sizeof cast,.version=1};
    RmMonsterTraceResultV1 impact={.size=sizeof impact,.version=1};
    memcpy(cast.start,pt,12);memcpy(cast.end,pt,12);
    float reach=(id==0||id==7?3:5)*UNIT;
    cast.start[1]+=reach;cast.end[1]-=reach;
    if(trace(host,v,&cast,&impact)||!(impact.flags&RM_TRACE_HIT))return;
    pt[1]=impact.position[1]+1;
    volume(a,v,slot,row,id,pt,pt,radius,frames,0,group);
}
static void offspring(Actor *a,const View *v,const Child *rows,unsigned n,float age,float prev,unsigned id){
    for(unsigned j=0;j<n;j++)if(crossed(prev,age,rows[j].time)){
        const Child *r=rows+j;
        floor_shell(a,v,id?SH_7:SH_0,id,id?a->anchor:a->crack_origin,id?a->direction:a->crack_yaw,
                    r->x,r->z,r->radius,
                    id?LIFETIME_7:LIFETIME_0,id?10:30);
    }
}
// EmShell011 is a separate parent. Its _time offsets are seconds,
// not motion samples, and _IsDieWithInstantiater is false.
static void crack_tick(Actor *a,const View *v,float prev,float age){
    const Child *rows=a->crack_kind==1?upper_crack_reverse:upper_crack;
    unsigned count=a->crack_kind==1?COUNT(upper_crack_reverse):COUNT(upper_crack);
    offspring(a,v,rows,count,age,prev,0);
    a->crack_age=age;
    if(age>=rows[count-1].time)a->crack_kind=0;
}
static bool continuous_cue(const Actor *a,const Plan *plan,float t){
    for(unsigned j=plan->first;j<plan->end;j++){
        const Cue *q=cues+j;
        if((q->kind==10||q->kind==11)&&t>=q->first&&t<q->end&&
           !(q->disable_tired&&a->tired>0))return true;
    }
    return false;
}
static void shells(Actor *a,const View *v,const Plan *plan,float t) {
    const Frame *f=&v->base;
    if(f->flags&RM_MONSTER_SLAIN)return;
    for(unsigned i=0;i<COUNT(a->active);i++)if(a->active[i]){
        RmMonsterActionStateV1 s={.size=sizeof s,.version=1};
        if(status(host,v,i,&s))continue;
        // Impact and expiry belong to the last simulated position, including
        // a clipped beam tip or the landing point of a moving projectile.
        const float *pos=s.status!=RM_ACTION_IDLE&&s.status!=RM_ACTION_REJECTED?s.end:NULL;
        luna_audio_track(v,a->emitters[i],s.status!=RM_ACTION_ACTIVE,pos);
        lx_shell_step(a,i,&s);
        if(s.status==RM_ACTION_ACTIVE){
            if(i==0&&((f->flags&(RM_MONSTER_REACTION|RM_MONSTER_ENTRY))||!continuous_cue(a,plan,t))){
                RmMonsterActionV1 stop={.size=sizeof stop,.version=1,.kind=RM_ACTION_CANCEL,.slot=i};
                int rc=action(host,v,&stop);
                if(rc)report("Luna cancel rejected slot=%u rc=%d",i,rc);
                else TRACE("Luna beam stop at=%.2f id=%u",t,a->active[i]-1);
            }
            continue;
        }
        unsigned id=a->active[i]-1;
        a->active[i]=0;
        a->emitters[i]=0;
        if(pos&&(id==1||id==10))TRACE("Luna emitter end id=%u slot=%u at=%.1f,%.1f,%.1f status=%u",
                                       id,i,pos[0],pos[1],pos[2],s.status);
        if(s.status==RM_ACTION_HIT||s.status==RM_ACTION_REJECTED)
            TRACE("Luna shell result id=%u contact=%u status=%u",id,s.contact,s.status);
        if(id==1&&s.status==RM_ACTION_TERRAIN)
            floor_shell(a,v,SH_4,4,s.end,0,0,0,RADIUS_4,LIFETIME_4,21);
    }
    if(a->crack_kind)crack_tick(a,v,a->crack_age,a->crack_age+f->delta);
    if(f->flags&RM_MONSTER_REACTION||plan->first==plan->end)return;
    RmMonsterObservationV1 o={.size=sizeof o,.version=1};
    if(observation(host,v,&o))return;
    for(unsigned j=plan->first;j<plan->end;j++){
        const Cue *q=cues+j;
        if(t<q->first||(q->disable_tired&&a->tired>0))continue;
        const float *p=rm_monster_extra_joint(&o,q->anchor);
        if(!p)continue;
        bool start=crossed(a->local,t,q->first);
        if(start){
            memcpy(a->anchor,p,sizeof a->anchor);a->direction=f->yaw*DEG;
            TRACE("Luna emit kind=%u frame=%u pos=%.1f,%.1f,%.1f",q->kind,q->first,p[0],p[1],p[2]);
        }
        switch(q->kind){
        case 1: if(start){
            unsigned slot=next_slot(a);
            const float *base=rm_monster_extra_joint(&o,0),*aim=rm_monster_extra_joint(&o,1);
            if(!base||!aim||slot>=COUNT(a->active))break;
            float dx=aim[0]-base[0],dy=aim[1]-base[1],dz=aim[2]-base[2];
            float n=sqrtf(dx*dx+dy*dy+dz*dz);
            if(n<1||!isfinite(n))break;
            float velocity[3]={ICE_SPEED*dx/n,ICE_SPEED*dy/n,ICE_SPEED*dz/n};
            volume(a,v,slot,SH_1,1,p,velocity,RADIUS_1,LIFETIME_1,1,21);
        }break;
        case 0:case 16:
            // Lock the parent location before the first of seven ground strikes.
            if(start){
                memcpy(a->crack_origin,p,sizeof a->crack_origin);a->crack_yaw=f->yaw*DEG;
                a->crack_kind=q->kind==0?1:2;
                crack_tick(a,v,-1,0);
            }
            break;
        case 8:
            if(start)floor_shell(a,v,SH_8,8,p,a->direction,0,HAMMER_Z,RADIUS_8,LIFETIME_8,30);
            break;
        case 10:if(t<q->end){
            // The track gates the beam. Travel speed and EmShell303
            // offspring offsets are measured in elapsed scene time.
            float prev=start?-1:a->beam_age;
            float age=a->beam_age=start?0:prev+f->delta;
            float len=fminf((age+1)*BEAM_SPEED,BEAM_RANGE);
            float end[3]={p[0]+sinf(a->direction)*len,f->position[1]+1,p[2]+cosf(a->direction)*len};
            volume(a,v,0,SH_10,10,p,end,RADIUS_10,2.5f,0,10);
            offspring(a,v,spreadingfrostbless,COUNT(spreadingfrostbless),age,prev,7);
            offspring(a,v,spreadingfrostblessright,COUNT(spreadingfrostblessright),age,prev,7);
        }break;
        case 11:if(t<q->end){
            float lower[3]={p[0],p[1]-FROST_Y,p[2]},higher[3]={p[0],p[1]+FROST_Y,p[2]};
            volume(a,v,0,SH_11,11,lower,higher,RADIUS_11,2.5f,0,11);
        }break;
        }
    }
}
