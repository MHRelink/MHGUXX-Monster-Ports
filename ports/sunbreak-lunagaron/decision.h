// Interpreter for the ordinary Switch encounter. Stay in a coroutine until
// ActionEnd. Re-read distance, aim, mood and player state after every clip.
static unsigned range_band(const Actor *a,float d) {
    const float *limits=distances[!!a->stance];
    for(unsigned j=0;j<4;j++)if(d<limits[j]*UNIT)return j;
    return 5;
}
static bool previous_excluded(const Option *p,unsigned previous) {
    if(!previous)return false;
    for(unsigned i=0;i<COUNT(p->exclude);i++)if(p->exclude[i]==previous)return true;
    return false;
}
static unsigned draw_choice(Actor *a,unsigned start,unsigned n) {
    Think *t=&a->ai;
    const Option *p=options+start;
    unsigned total=0;
    for(unsigned i=0;i<n;i++)if(!previous_excluded(p+i,t->previous))total+=p[i].weight;
    // A source row with a single eligible entry must remain playable.
    bool retry=!total;
    if(retry)for(unsigned i=0;i<n;i++)total+=p[i].weight;
    if(!total)return 0;
    unsigned r=rnd(a,total);
    for(unsigned i=0;i<n;i++){
        if(!retry&&previous_excluded(p+i,t->previous))continue;
        if(r<p[i].weight){
            t->choice=p[i].key;return i;
        }
        r-=p[i].weight;
    }
    return 0;
}
static bool allows(const Actor *a,const View *v,const Condition *q) {
    const Frame *f=&v->base;
    const Think *t=&a->ai;
    unsigned x=q->x;
    switch(q->code){
    case IF_YES:case IF_END:return true; // action nodes resume only at their authored exit
    case IF_MOOD:return x==1?timed_rage(a,v):a->tired>0;
    case IF_NEAR:return hypotf(f->distance,f->target[1]-f->position[1])<=x*(UNIT/100);
    case IF_SIDE:return (f->bearing>0)==(x!=0);
    case IF_ANGLE:return fabsf(f->bearing)<=x;
    case IF_TARGET:return x==1&&(f->flags&RM_MONSTER_TARGET)!=0;
    case IF_READY:return a->age>=t->deadline[x];
    case IF_HURT:
        if(x==256)return (v->signals&RM_HUNTER_STUNNED)!=0;
        if((v->hunter_action>>16)!=64)return false;
        switch(v->hunter_action&65535){
        case 4:case 5:case 25:case 26:case 33:case 34:case 36:case 119:case 120:return true;
        default:return false;
        }
    case IF_STANCE:return a->stance==x;
    case IF_FORM:return a->form==x;
    case IF_REQUEST:return t->request==x;
    case IF_MAD:return f->hp*100<=f->max_hp*MAD_HP;
    case IF_COUNT:return t->counter[x]>=q->y;
    case IF_COLD:return a->wait>=ice_time[x];
    case IF_HELD:return a->hit&&(v->signals&RM_HUNTER_GUIDED);
    case IF_ROLL:return t->roll<x;
    case IF_SUBTYPE:return x==0;
    case IF_LOT:return t->lot==x;
    case IF_RANGE:return range_band(a,f->distance)==x;
    default:return false;
    }
}
static unsigned select_leaf(Actor *a,const View *v,unsigned id) {
    const Frame *f=&v->base;
    Think *t=&a->ai;
    const ActionSpec *spec=&intent[id];
    unsigned no=spec->number;
    // The motion graph separates the chosen attacking limb (the action
    // number), facing, and idle foot. UseOld preserves the previous facing
    // when a later strike in the chain needs its own fresh distance test.
    unsigned right=direction[id]?t->side:(f->bearing>0);
    unsigned foot=a->idle&1;
    t->active=id+1;t->started=a->age;t->paid=0;
    lock_target(a,f);
    const Phase *p=phases+motion[resolved[id][foot*2+right]].phase;
    unsigned level=0;
    if(p->mode){
        float ratio;
        if(p->mode==2){
            float d=clamp((f->distance+t->offset)/UNIT+spec->offset,spec->minimum,spec->maximum);
            ratio=clamp((d-p->near_dist)/(p->far_dist-p->near_dist),0,1);
        }else{
            float limit=fabsf(p->turn);
            float cap=spec->turn_max>0?fminf(limit,spec->turn_max):limit;
            ratio=clamp(fabsf(wrap_angle(f->bearing+spec->angle)),spec->turn_min,cap)/limit;
        }
        level=p->count==3?(unsigned)roundf(2*ratio):ratio>.5f?2:0;
    }
    t->side=right;t->wide=level*2+foot;
    if(t->choice){t->previous=t->choice;t->choice=0;}
    unsigned m=resolved[id][t->wide*2+right];
    // Some lateral cycles list their endpoints in descending order.
    const PoseClock *pose=pose_clocks+m;
    if(pose->count){
        unsigned goal=pose->id[pose->count==2?level/2:level];
        if(goal!=m){
            for(unsigned i=0;i<3;i++)
                if(resolved[id][4*i+foot*2+right]==goal){t->wide=2*i+foot;break;}
            m=goal;
        }
    }
    if(spec->cat==1&&no==5007&&f->distance<=spec->stop*UNIT)
        m=foot?M_CHASE_LOWER_R:M_CHASE_LOWER_L;
    TRACE("Luna ai %s:%u prev=%u table=%u act=%u/%u ow=%u var=%u seq=%u leaf=%s range=%u side=%u d=%.1f b=%.1f",
          scripts[program[t->pc].script],program[t->pc].state,t->previous,t->table,spec->cat,no,spec->overwrite,
          spec->variant,spec->filter,motion[m].name,range_band(a,f->distance),right,f->distance,f->bearing);
    return m;
}
static unsigned root_for(Actor *a,const View *v) {
    Think *t=&a->ai;
    const Frame *f=&v->base;
    if(!a->first){a->first=1;t->queued|=CANCEL_SPOT;}
    for(unsigned k=0;k<COUNT(cancels);k++)if(t->queued&BIT(k)){
        t->queued&=~BIT(k);
        if((cancels[k]==ROOT_ANGRY&&!timed_rage(a,v))||
           (cancels[k]==ROOT_TIRED&&a->tired<=0)||(cancels[k]==ROOT_RESTED&&a->tired>0))continue;
        TRACE("Luna cancel root=%s pending=%x",scripts[program[cancels[k]].script],t->queued);
        return cancels[k];
    }
    if(v->signals&RM_MONSTER_BLIND)return ROOT_BLIND;
    float dy=f->target[1]-f->position[1];
    if(dy>20*UNIT)return ROOT_HIGH;
    if(dy< -20*UNIT)return ROOT_LOW;
    return ROOT_MAIN;
}
static unsigned run_graph(Actor *a,const View *v) {
    Think *t=&a->ai;
    // The authored graph is acyclic within an action. Some cooldown branches
    // deliberately finish without a move. Bound re-draws and reference depth.
    unsigned rounds=0;
    for(unsigned budget=0;budget<512;budget++){
        if(!t->pc){
            if(++rounds>6)return a->stance?M_UP:M_IDLE;
            t->pc=root_for(a,v);t->resume=0;
        }
        const Node *p=program+t->pc;
        if(!t->resume){
            if(p->child){
                if(t->depth>=COUNT(t->stack))break;
                t->stack[t->depth++]=t->pc;t->pc=p->child;
                continue;
            }
            unsigned play=0;
            bool protected=t->locked||t->armor;
            for(unsigned j=p->begin;j<p->end;j++){
                const Instruction *op=instructions+j;
                unsigned x=op->x;
                switch(op->code){
                case OP_PLAY:play=x+1;break;
                case OP_TABLE:t->table=x;break;
                case OP_LOT:
                    t->lot=draw_choice(a,x,op->y);
                    TRACE("Luna lot %s pick=%u key=%u previous=%u",scripts[p->script],t->lot,t->choice,t->previous);
                    break;
                case OP_TIMER:t->deadline[x]=a->age+cooldowns[x];break;
                case OP_ADD:if(t->counter[x]<65535)t->counter[x]+=op->y;break;
                case OP_CLEAR:t->counter[x]=0;break;
                case OP_ARMOR:t->armor=1;break;
                case OP_VULNERABLE:t->armor=0;break;
                case OP_LOCK:t->locked=1;break;
                case OP_UNLOCK:t->locked=0;break;
                case OP_RANDOM:t->roll=rnd(a,x);break;
                case OP_ACCEPT:t->request=0;break;
                case OP_CHARGE:t->charge=x;break;
                case OP_OFFSET:t->offset=x*(UNIT/100);break;
                case OP_RESTORE:t->offset=0;break;
                case OP_TRACK:
                    // UpdateTarget(27) on entering the blind routine. Keep the
                    // last known position until another explicit acquisition.
                    if(x==27)t->blind=1;
                    else lock_target(a,&v->base);
                    break;
                case OP_THROW:case OP_WARNING:
                    // Host owns the slam. Hunter callouts depend on the voice set.
                    break;
                }
            }
            // Non-playing unlock nodes sit between a protected sequence
            // and its next branch. Service a deferred change at this seam.
            if(protected&&t->queued&&!t->locked&&!t->armor){
                stop_sequence(t);continue;
            }
            if(play){t->resume=1;return select_leaf(a,v,play-1);}
        }
        t->resume=0;
        unsigned next=0;
        for(unsigned j=p->branch;j<p->limit;j++){
            const Condition *q=conditions+j;
            if(allows(a,v,q)!=q->inv){
                next=q->to;break;
            }
        }
        if(next)t->pc=next;
        else if(t->depth){t->pc=t->stack[--t->depth];t->resume=1;}
        else stop_sequence(t);
    }
    report("Luna bounded decision stopped at node=%u depth=%u",t->pc,t->depth);
    stop_sequence(t);
    return a->stance?M_UP:M_IDLE;
}
static unsigned choose(Actor *a,const View *v) {
    const Frame *f=&v->base;
    Think *t=&a->ai;
    if(f->flags&(RM_MONSTER_SLAIN|RM_MONSTER_REACTION))return DEFAULT;
    if(a->shatter&&!(v->signals&RM_MONSTER_IN_FLIGHT)&&!t->armor){
        stop_sequence(t);return a->stance?M_CRACK_UP:M_CRACK;
    }
    if((f->move==M_POSITION||(f->move==M_PIN&&f->sample<LUNA_RELEASE))&&
       !(v->signals&RM_HUNTER_GUIDED)){
        stop_sequence(t);return M_MISS;
    }
    const Motion *m=motion+f->move;
    if(m->control==4&&(v->signals&RM_MONSTER_LANDED)&&!(f->flags&RM_MONSTER_ENTRY))
        return m->follow;
    bool ready=f->flags&RM_MONSTER_END;
    bool target=(f->flags&RM_MONSTER_TARGET)&&v->hunter_hp;
    // Losing sight is not an ActionEnd. Keep the current filter, armor,
    // travel and mandatory follow-up until the action actually finishes.
    if(!target&&!a->first&&!current(t))return DEFAULT;
    if(target&&a->searching){
        a->searching=0;stop_sequence(t);
        if(a->first)t->queued|=CANCEL_REACQUIRE;
        ready=true;
    }
    if(f->move<=M_UP&&(f->sample>=12||(a->last.base.flags&RM_MONSTER_REACTION)))ready=true;
    const ActionSpec *s=current(t);
    if(target&&m->action==33){
        // The authored CatchTransition can leave the reaching motion as
        // soon as the host confirms the hand. A local miss needs just one
        // read of the mediation loop. The subsequent 0.2 s wait is A37.
        const Phase *mediate=phases+m->phase+m->n-1;
        if((a->hit&&(v->signals&RM_HUNTER_GUIDED))||source_time(f)>=mediate->start)
            ready=true;
    }
    if(m->control){
        const Phase *phase=phases+m->phase+m->n-1;
        float local=source_time(f)-phase->start;
        bool finish=ready;
        if(s&&local>=0){
            if(m->control==1&&a->segment_age>=s->seconds*60)finish=true;
            if(m->control==2&&a->remaining<=.01f)finish=true;
            if(target&&m->control==3&&local>=20&&
                 (f->distance<=s->target_distance*UNIT||fabsf(f->bearing)>s->vision))finish=true;
        }
        if(finish){
            TRACE("Luna phase %s -> %s local=%.1f age=%.1f d=%.1f angle=%.1f",
                m->name,motion[m->follow].name,local,a->segment_age,f->distance,f->bearing);
            return m->follow;
        }
    }
    if(target&&s&&s->cat==1&&f->sample>2&&f->move!=M_CHASE_LOWER_L&&f->move!=M_CHASE_LOWER_R){
        float age=a->age-t->started;
        if(s->number==21||s->number==5007){
            // 0/159..170 switch to FourFoot at sample 7, 10 or 20.
            // Do not synthesize the finish stance while still upright.
            if(s->number==5007&&a->stance!=s->finish&&!ready)return DEFAULT;
            if(f->distance<=s->stop*UNIT+35||age>420)ready=true;
            else if(ready)return t->side?M_RUN_R:M_RUN;
        }else if(s->number==5012||s->number==5014){
            if(age>=s->seconds*60||(s->radius>0&&f->distance<=s->radius*UNIT&&
               (f->bearing>0)==(s->number==5014)))ready=true;
        }
    }
    if(!ready)return DEFAULT;
    if(s){
        a->stance=s->finish;
        t->active=0;
    }
    if(!target){
        a->searching=1;
        stop_sequence(t);t->pc=ROOT_SEARCH;
        return run_graph(a,v);
    }
    if(t->queued&&!t->locked&&!t->armor)stop_sequence(t);
    return run_graph(a,v);
}
