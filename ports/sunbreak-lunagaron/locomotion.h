// Movement stays in the monster controller. Preserve the local root trajectory,
// with the angle/distance ratio latched at the start of each source phase.
static const Plan *active_plan(const Actor *a,const Phase *phase){
    const ActionSpec *s=current(&a->ai);
    if(s&&s->filter)
        for(unsigned i=phase->first+1;i<phase->limit;i++)
            if(plans[i].key==s->filter)return plans+i;
    return plans+phase->first;
}
static float wrap_angle(float deg){
    return deg>180?deg-360:deg< -180?deg+360:deg;
}
static void lock_target(Actor *a,const Frame *f){
    if(!(f->flags&RM_MONSTER_TARGET)||(a->ai.blind&&a->target_valid))return;
    a->target_x=f->target[0];a->target_z=f->target[2];a->target_valid=1;
}
static float target_offset(const Actor *a,const Frame *f,float pivot,float *bearing){
    if(!a->target_valid){*bearing=f->bearing;return f->distance;}
    float angle=f->yaw*DEG;
    float x=a->target_x-f->position[0]-pivot*UNIT*cosf(angle);
    float z=a->target_z-f->position[2]+pivot*UNIT*sinf(angle);
    float d=hypotf(x,z);
    *bearing=d<.01f?0:wrap_angle(atan2f(x,z)/DEG-f->yaw);
    return d;
}
static void begin_phase(Actor *a,const Frame *f,const Phase *p){
    const ActionSpec *s=current(&a->ai);
    a->turn_window=0;a->phase=p->first;a->guide=0;a->segment_age=0;a->ratio=0;a->sign=1;
    if(!s||!(f->flags&RM_MONSTER_TARGET))return;
    if(p->bank==2&&(p->slot==127||p->slot==128))
        a->remaining=fmaxf(0,f->distance+s->forward*UNIT+a->ai.offset);
    if(p->bank==2&&(p->slot==423||p->slot==424)){
        float bearing;
        float distance=fminf(target_offset(a,f,0,&bearing),s->jump_range*UNIT);
        float heading=(f->yaw+bearing)*DEG;
        a->jump_progress=0;
        a->jump_x=distance*sinf(heading);a->jump_z=distance*cosf(heading);
        TRACE("Luna hammer takeoff d=%.1f max=%.1f frames=%.0f",distance,s->jump_range*UNIT,s->jump_frames);
    }
    if(p->mode==2){
        // The action's cap and the MOTFSM tree's endpoints are independent.
        // E.g. jumping scratch targets at most 26 m on a 10 to 50 m tree.
        float goal=clamp((f->distance+a->ai.offset)/UNIT+s->offset,s->minimum,s->maximum);
        a->ratio=clamp((goal-p->near_dist)/(p->far_dist-p->near_dist),0,1);
    }else if(p->mode&&p->turn){
        float target=wrap_angle(f->bearing+s->angle);
        float limit=fabsf(p->turn);
        if(s->turn_max>0)limit=fminf(limit,s->turn_max);
        a->ratio=clamp(fabsf(target),s->turn_min,limit)/fabsf(p->turn);
        if(target*p->turn<0)a->sign=-1;
    }
    if(p->mode)TRACE("Luna path %u/%u mode=%u ratio=%.3f angle=%.1f d=%.1f idle=%u",
                     p->bank,p->slot,p->mode,a->ratio,f->bearing,f->distance,a->idle);
}
// Both GU layers have the same length. Map only the shared opening to its
// original event clock. Later phases and their local cues remain untouched.
static float source_time(const Frame *f){
    const PoseClock *p=pose_clocks+f->move;
    if(!p->count||p->aligned==p->original)return f->sample;
    return f->sample<p->aligned?f->sample*p->original/p->aligned:
           f->sample-p->aligned+p->original;
}
static unsigned pose_neighbor(const PoseClock *p,unsigned id,float u,float *weight){
    float x=clamp(u,0,1)*(p->count-1);
    unsigned center=0;
    while(center+1<p->count&&p->id[center]!=id)++center;
    unsigned i=(x<center&&center>0)||center+1==p->count?center-1:center;
    x=clamp(x,i,i+1);
    bool left=p->id[i]==id;
    *weight=left?x-i:1-(x-i);
    return p->id[i+left];
}
static void begin_pose(Actor *a,const View *v){
    const Frame *f=&v->base;
    const PoseClock *p=pose_clocks+f->move;
    a->clock_scale=1;
    a->lift_prev=0;a->lifting=0;a->pose_other=f->move;a->pose_weight=0;
    if(!p->count)return;
    a->clock_scale=(float)p->aligned/p->original;
    if(!current(&a->ai)||!(f->flags&RM_MONSTER_ENTRY)
       ||(f->flags&(RM_MONSTER_REACTION|RM_MONSTER_SLAIN)))return;
    float weight;
    unsigned partner=pose_neighbor(p,f->move,a->ratio,&weight);
    if(weight<.0001f||partner==f->move)return;
    RmMonsterActionV1 q={.size=sizeof q,.version=1,.kind=RM_ACTION_POSE_PAIR,
                          .slot=0,.data.pose={.move=partner,.weight=weight}};
    if(action(host,v,&q)){
        report("Luna pose rejected move=%u partner=%u",f->move,partner);
        return;
    }
    a->pose_other=partner;a->pose_weight=weight;
    float span=p->original+(pose_clocks[partner].original-p->original)*weight;
    a->clock_scale=p->aligned/span;
    TRACE("Luna pair move=%u other=%u mix=%.4f ratio=%.4f span=%.3f clock=%.4f",
          f->move,partner,weight,a->ratio,span,a->clock_scale);
}
static float lift_sample(const Phase *p,float local){
    const Lift *lift=lifts+(p-phases);
    if(!lift->offset)return 0;
    float sample=clamp(local,0,p->end);
    unsigned i=(unsigned)sample;
    const float *h=heights+lift->offset;
    return i==p->end?h[i]:h[i]+(h[i+1]-h[i])*(sample-i);
}
static void airborne(Actor *a,const View *v,const Phase *p,float local){
    const Frame *f=&v->base;
    const Lift *lift=lifts+(p-phases);
    if(f->flags&RM_MONSTER_SLAIN)return;
    if(f->flags&RM_MONSTER_SEEK){
        if(v->signals&RM_MONSTER_LANDED)
            TRACE("Luna impact move=%s sample=%.2f y=%.2f",motion[f->move].name,f->sample,f->position[1]);
        return;
    }
    if(f->flags&RM_MONSTER_REACTION){
        if(!(v->signals&RM_MONSTER_IN_FLIGHT))return;
        bool entering=(f->flags&RM_MONSTER_ENTRY)!=0;
        if(!entering&&(p->bank!=3||(p->slot!=74&&p->slot!=76)))return;
        // Damage 14/17/19 has a zero-length downward check and a flat
        // MOT root. Use the actor's fall rate, capped at 20 metres/sec.
        if(entering)a->fall_speed=0;
        float dt=f->delta/60.f;
        float before=a->fall_speed;
        a->fall_speed=fminf(20.f,before+9.8f*dt);
        float dy=-(before+a->fall_speed)*.5f*dt*UNIT;
        RmMonsterActionV1 step={.size=sizeof step,.version=1,.kind=RM_ACTION_AIR_STEP,
                                .data.air={.dy=dy,.probe=0}};
        if(action(host,v,&step))report("Luna fall rejected move=%u",f->move);
        if(entering||((int)f->sample%15)==0)
            TRACE("Luna falling move=%s t=%.1f y=%.1f dy=%.2f",motion[f->move].name,f->sample,f->position[1],dy);
        return;
    }
    if(!lift->offset)return;
    if((v->signals&RM_MONSTER_LANDED)&&!(f->flags&RM_MONSTER_ENTRY)){
        TRACE("Luna land move=%s slot=%u at=%.2f y=%.2f d=%.1f",
              motion[f->move].name,p->slot,local,f->position[1],f->distance);
        return;
    }
    // GU can signal END before the final motion sample. The 70-sample
    // hammer spline still owns the descent through sample 69. Match the
    // horizontal endpoint used by movement without extending the hit window.
    if((f->flags&RM_MONSTER_END)&&p->bank==2&&(p->slot==425||p->slot==426)){
        TRACE("Luna hammer terminal slot=%u from=%.2f to=%u progress=%.3f",p->slot,local,p->end,a->jump_progress);
        local=p->end;
    }
    float h=lift_sample(p,local);
    if(a->pose_weight>0){
        const Phase *other=phases+motion[a->pose_other].phase+(p-phases-motion[f->move].phase);
        float alt=p->end?local*other->end/p->end:0;
        h+=(lift_sample(other,alt)-h)*a->pose_weight;
    }
    if(!a->lifting&&local<lift->start&&h<=0)return;
    float dy=h-a->lift_prev;
    float probe=local>=lift->check&&dy<=0?(float)lift->probe:-1.f;
    RmMonsterActionV1 q={.size=sizeof q,.version=1,.kind=RM_ACTION_AIR_STEP,
                          .slot=0,.data.air={.dy=dy,.probe=probe}};
    if(action(host,v,&q)){
        report("Luna air rejected move=%u slot=%u",f->move,p->slot);
        return;
    }
    if(!a->lifting||a->local<0||(probe>0&&a->local<lift->check)||(int)(local/10)!=(int)(a->local/10))
        TRACE("Luna air move=%s slot=%u t=%.2f y=%.2f h=%.2f step=%.2f fly=%u probe=%.1f",
              motion[f->move].name,p->slot,local,f->position[1],h,dy,!!(v->signals&RM_MONSTER_IN_FLIGHT),probe);
    a->lift_prev=h;a->lifting=1;
}
static void guide_begin(Actor *a,const Frame *f,unsigned index){
    if(index==a->guide)return;
    a->guide=index;a->scale=1;a->add_x=0;a->add_z=0;
    if(!index||!(f->flags&RM_MONSTER_TARGET))return;
    const Guide *g=guides+index;
    float heading;
    float distance=target_offset(a,f,0,&heading)+a->ai.offset;
    float d=clamp(distance+g->z*UNIT,g->min*UNIT,g->max*UNIT);
    if(g->kind==1||g->kind==4){
        // Both linear and zero-start-speed segments use a latched goal. Compute the
        // additional displacement once, so moving away after lock still works.
        float bearing=heading*DEG;
        a->guide_heading=f->yaw;
        a->add_x=(sinf(bearing)*d+cosf(bearing)*g->x*UNIT)/(g->end-g->first);
        a->add_z=(cosf(bearing)*d-sinf(bearing)*g->x*UNIT)/(g->end-g->first);
    }else{
        float base=g->kind==2?fabsf(g->base_z):hypotf(g->base_x,g->base_z);
        if(g->kind==3)d=clamp(hypotf(distance+g->z*UNIT,g->x*UNIT),g->min*UNIT,g->max*UNIT);
        if(base>1)a->scale=d/base;
    }
    TRACE("Luna guide kind=%u at=%u..%u scale=%.2f add=%.1f,%.1f d=%.1f",
          g->kind,g->first,g->end,a->scale,a->add_x,a->add_z,distance);
}
// Target refreshes and turn windows are independent tracks. A range
// distributes a single clamped correction across the authored interval.
// TurnTarget instead specifies an angular speed per source frame.
static float face_tick(Actor *a,const Frame *f,const Step *p,float from,float to){
    const Face *g=faces+p->face;
    float b;
    target_offset(a,f,g->pivot,&b);
    float angle=wrap_angle(b+p->bias);
    if(a->turn_window!=p->face){
        a->turn_window=p->face;
        a->turn_goal=clamp(angle,-p->turn,p->turn);
        a->turn_used=0;a->turn_last=angle;
        TRACE("Luna tracking %u..%u range=%u goal=%.1f live=%.1f lock=%.1f pivot=%.1f",
              g->first,g->end,g->range,a->turn_goal,f->bearing,b,g->pivot);
    }
    if(g->range){
        float w=clamp((to-g->first)/(g->end-g->first),0.f,1.f);
        float correction=w*a->turn_goal-a->turn_used;
        a->turn_used+=correction;
        return correction;
    }
    if(!g->follow&&fabsf(angle-a->turn_last)>180.f)a->turn_goal=0;
    a->turn_last=angle;
    if(!g->follow&&(a->turn_goal*angle<=0))return 0;
    float step=p->turn*(fminf(to,g->end)-fmaxf(from,g->first));
    return step>0?clamp(angle,-step,step):0;
}
static void movement(Actor *a,const Frame *f,const Phase *phase,const Plan *plan,
                     const Step *p,float local,Cmd *c){
    if(f->flags&RM_MONSTER_SLAIN)return;
    if(f->flags&RM_MONSTER_REACTION){
        // XZ comes from the local LMT pose track. Turn only over the
        // traversed part of this phase, leaving loops and seeks stationary.
        if(f->flags&(RM_MONSTER_ENTRY|RM_MONSTER_SEEK)||f->delta<=0)return;
        float from=fmaxf(0,a->local),to=fminf(phase->end,local),yaw=0;
        for(unsigned i=(unsigned)from+1;i<=phase->end&&i-1<to;i++)
            yaw+=steps[plan->offset+i].yaw*(fminf(i,to)-fmaxf(i-1,from));
        if(yaw){c->flags|=RM_CONTROL_TURN;c->turn_degrees=clamp(yaw,-180,180);}
        c->flags|=RM_CONTROL_SPEED;c->speed=clamp(p->speed,.01f,8.f);
        return;
    }
    float rate=a->rage_armed?LUNA_RAGE_SPEED:a->tired>0?LUNA_TIRED_SPEED:1.f;
    if(!phase->start&&a->clock_scale>0)rate*=a->clock_scale;
    c->flags|=RM_CONTROL_SPEED;c->speed=clamp(p->speed*rate,.01f,8.f);
    if(f->delta<=0)return;
    const ActionSpec *spec=current(&a->ai);
    float x=0,z=0,yaw=0,rad=f->yaw*DEG;
    float from=a->local<0?(phase->start?0:local):a->local,to=fminf(local,phase->end);
    if((f->flags&RM_MONSTER_END)&&phase->end-local<6)to=phase->end;
    for(unsigned i=(unsigned)from+1;i<=phase->end&&i-1<to;i++){
        const Step *q=steps+plan->offset+i;
        float dt=fminf(i,to)-fmaxf(i-1,from);
        float dx=q->x,dz=q->z,dy=q->yaw;
        if(q->mix&&a->ratio>0){
            const Mix *m=mixes+q->mix;
            float r=a->ratio*(phase->count-1);
            float high=fmaxf(0,r-1),low=fmaxf(0,1-r),mid=1-high-low;
            float mx=mid*m->x+high*m->x2;
            float mz=mid*m->z+high*m->z2;
            float my=mid*m->yaw+high*m->yaw2;
            dx=low*dx+mx*a->sign;dz=low*dz+mz;dy=low*dy+my*a->sign;
        }
        if(q->guide){
            guide_begin(a,f,q->guide);
            const Guide *g=guides+q->guide;
            if(g->kind==3)dx*=a->scale;
            // Exact integral of a zero-start constant acceleration per sample.
            float w=g->kind==4?(2.f*(i-g->first)-1)/(g->end-g->first):1;
            float ori=(a->guide_heading-f->yaw)*DEG;
            dx+=(a->add_x*cosf(ori)+a->add_z*sinf(ori))*w;
            dz=dz*a->scale+(a->add_z*cosf(ori)-a->add_x*sinf(ori))*w;
        }
        x+=dx*dt;z+=dz*dt;yaw+=dy*dt;
    }
    if(spec&&phase->bank==2&&phase->slot>=423&&phase->slot<=426&&spec->jump_frames>0){
        // Both phases share one takeoff target. Convert the locked displacement
        // back to local coordinates as the torso turns. GU still clips travel.
        float t=to+(phase->slot>=425?(phase-1)->end+1.f:0.f);
        float target=clamp(t/(spec->jump_frames-1.f),a->jump_progress,1.f);
        float fraction=target-a->jump_progress;
        a->jump_progress=target;
        x=(a->jump_x*cosf(rad)-a->jump_z*sinf(rad))*fraction;
        z=(a->jump_z*cosf(rad)+a->jump_x*sinf(rad))*fraction;
    }
    if(spec&&phase->bank==2&&(phase->slot==127||phase->slot==128)){
        float path=hypotf(x,z);
        if(path>a->remaining&&path>0){x*=a->remaining/path;z*=a->remaining/path;}
        a->remaining=fmaxf(0,a->remaining-fminf(path,95*f->delta));
    }
    float aim=0,offset=0;
    if(f->flags&RM_MONSTER_TARGET){
        // Integrate even the final partial sample when a speed change
        // crosses an entire 1- or 2-frame steering window.
        unsigned last=0;
        for(unsigned i=(unsigned)from;i<to&&i<phase->end;i++){
            const Step *s=steps+plan->offset+i;
            if(s->face&&s->face!=last){
                yaw+=face_tick(a,f,s,from,fminf(to,faces[s->face].end));
                last=s->face;
            }
        }
    }
    if(!spec&&f->move<=M_PIVOT)aim=f->move==M_TURN||f->move==M_PIVOT?6.f:2.5f;
    if(spec&&spec->cat==1&&(f->flags&RM_MONSTER_TARGET)){
        unsigned no=spec->number;
        if(no==21||no==5007){
            aim=4.f;
            z=fminf(z,fmaxf(0,f->distance-spec->stop*UNIT));
        }else if(no>=5011&&no<=5014&&f->distance>1){
            // HuntWalk arcs around the chosen player. Inside the requested
            // ring, turn the remaining root travel into a tangential step.
            float radius=(spec->radius>0?spec->radius:6)*UNIT;
            float speed=hypotf(x,z),ang=f->bearing*DEG;
            float inward=clamp((f->distance-radius)*.04f,-speed,speed);
            float side=(no<=5012?-1.f:1.f)*sqrtf(fmaxf(0,speed*speed-inward*inward));
            if(spec->radius>0||no==5011||no==5013){
                x=inward*sinf(ang)+side*cosf(ang);
                z=inward*cosf(ang)-side*sinf(ang);
                if(!aim)aim=1;
            }
        }
    }
    float limit=95*fminf(8,f->delta),len=hypotf(x,z);
    if(len>0){
        float factor=len>limit?limit/len:1;
        c->flags|=RM_CONTROL_TRAVEL;
        c->travel_x=(x*cosf(rad)+z*sinf(rad))*factor;
        c->travel_z=(z*cosf(rad)-x*sinf(rad))*factor;
    }
    if((f->flags&RM_MONSTER_TARGET)&&aim>0)
        yaw+=clamp(wrap_angle(f->bearing+offset),-aim*f->delta,aim*f->delta);
    if(yaw){c->flags|=RM_CONTROL_TURN;c->turn_degrees=clamp(yaw,-180,180);}
}
