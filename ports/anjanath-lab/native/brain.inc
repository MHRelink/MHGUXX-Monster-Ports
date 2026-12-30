// Synchronous VM for the locally compiled THK control flow. Each emitted
// action yields to the GU motion player. Calls resume with fresh sensors.
static void begin_bank(Actor *s,unsigned b) {
    Think *q=&s->brain;
    q->depth=0;q->bank=(uint8_t)b;q->running=1;
    q->start=q->pc=entrypoints[b];
    s->queue=DEFAULT;
}
static bool sector(float bearing,int start,int stop) {
    float angle=bearing<0?bearing+360.f:bearing;
    return start<=stop?(angle>=start && angle<stop):(angle>=start || angle<stop);
}
static bool condition(Actor *s,const Frame *f,const Operation *o) {
    int a=o->a,b=o->b;
    float h=f->target[1]-f->position[1],d=hypotf(f->distance,h);
    Think *q=&s->brain;
    switch(o->op) {
        // No second large-monster target exists in this arena.
        case 0x03:return a!=41 && TARGET(f);
        case 0x04:case 0x05:return TARGET(f);
        case 0x06:return d<=a;
        case 0x07:return d>a;
        case 0x09:return f->distance>a;
        case 0x0e:return fabsf(h)<=a;
        case 0x0f:return fabsf(h)>a;
        case 0x10:return a==0?h<0:h>0;
        case 0x16:return sector(f->bearing,a,b);
        case 0x17:return sector(-f->bearing,a,b);
        case 0x1c:return s->combat;
        case 0x1d:return !s->combat;
        case 0x1e:return s->rage_active;
        case 0x1f:return s->exhausted;
        // Bank 11. A GU mount is on the back. No free switching between
        // the head and tail, clutch finisher, or interactive wall collision.
        case 0x24:return (f->flags&RM_MONSTER_RIDING) && a==1;
        case 0x25:return (f->flags&RM_MONSTER_RIDING)!=0;
        case 0x26:return s->rider_finisher;
        case 0x27:return s->rider_stabbed;
        case 0x28:case 0x29:return false;
        case 0x2a:return s->held;
        case 0x2e:
            if(!TARGET(f))return false;
            switch(a) {
                case 0:return s->airborne && h>(b?250.f:0.f);
                case 5:return s->wounded;
                case 10:return f->distance>2500.f || s->wounded;
                case 11:return h>400.f && !s->airborne;
                case 14:return h< -400.f;
                case 52:return s->airborne && h>400.f;
                default:return false;
            }
        case 0x2f:case 0x30:case 0x35:case 0x3b:return false;
        case 0x41:return !TARGET(f) && !(f->flags&RM_MONSTER_RIDING);
        case 0x45:return false;
        case 0x5d:case 0x5f:return !TARGET(f);
        case 0x5e:return true;
        case 0x75:return a==2?s->legs[0]:a==3?s->legs[1]:false;
        case 0xb8:return a==2;
        case 0xb9:return false;
        case 0xbf:case 0xb1:return false;
        case 0x101:return s->charged;
        case 0x102:s->charging=1;return true;
        default:break;
    }
    int op=o->op;
    if((op>=0x80 && op<=0x93)||op==0xa8||op==0xaa) {
        int r=op<=0x93?op-0x80:20+(op-0xa8)/2;
        if(!a && q->reg[r]<32767)++q->reg[r];
        else if(a==1)q->reg[r]=0;
        return true;
    }
    if((op>=0x94 && op<=0xa7)||op==0xa9||op==0xab) {
        int r=op<=0xa7?op-0x94:20+(op-0xa9)/2,v=q->reg[r];
        switch(a) {
            case 0:return v==b;case 1:return v>=b;case 2:return v>b;
            case 3:return v<=b;case 4:return v<b;case 5:return v!=b;
        }
    }
    TRACE("Anja unhandled predicate %x",op);
    return false;
}
static unsigned next_action(Actor *s,const Frame *f) {
    Think *q=&s->brain;
    if(!q->running)return 0;
    for(unsigned steps=0; steps<512 && q->pc<LENGTH(program);++steps) {
        const Operation *o=program+q->pc;
        switch(o->op) {
            case 0:
                if(!q->depth){q->running=0;return 0;}
                --q->depth;q->pc=q->returns[q->depth];q->start=q->parents[q->depth];break;
            case -1:
                if(q->depth>=LENGTH(q->returns)){q->running=0;return 0;}
                q->parents[q->depth]=q->start;q->returns[q->depth++]=o->yes;
                q->start=q->pc=(uint16_t)o->a;break;
            case -2:q->pc=q->start;break;
            case -3:case -6:q->running=0;return 0;
            case -4:
                q->args=parameters[o->b];q->pc=o->yes;
                return (unsigned)o->a;
            case -5:{
                uint32_t roll=draw_rng(&s->seed,o->yes);
                for(int j=0;j<o->b;j++){
                    const Weight *w=weights+o->a+j;
                    if(roll<w->weight){q->pc=w->pc;break;}
                    roll-=w->weight;
                }
                break;
            }
            default:q->pc=condition(s,f,o)?o->yes:o->no;break;
        }
    }
    report("Anja decision budget exceeded at %u:%u",q->bank,q->pc);
    q->running=0;
    return 0;
}
static unsigned sequence(Actor *s,unsigned first,unsigned last){
    s->queue=last;
    s->queued_action=(s->action==18||s->action==91)?s->action:s->action==28?29:(s->action==20||s->action==21)?
        (last==M_BITE_L?22:23):(last==M_BITE_L?26:27);
    return first;
}
static unsigned bind_action(Actor *s,const Frame *f,unsigned id) {
    const bool left=f->bearing>0 || (f->bearing==0 && draw_rng(&s->seed,2));
    float angle=fabsf(f->bearing);
    bool rear=angle>115.f;
    unsigned turn=angle>135.f?2:angle>50.f?1:0;
    s->action=id;
    s->focus=(float)s->brain.args.d;
    switch(id) {
        case 3:case 70:return M_READY;
        case 4:case 5:
            if(rear)return left?M_BEHIND_L:M_BEHIND_R;
            return left?M_TURN_L:M_TURN_R;
        case 6:return left?M_BACK_L:M_BACK_R;
        case 7:case 65:case 66:return M_WALK;
        case 8:return M_DASH;
        case 9:return M_WARY;
        case 10:return M_WALK;
        case 15:return M_TIRED;
        case 16:return M_TIRED_WALK;
        case 17:return M_DASH_TIRED;
        case 18:
            if(s->reversed)return sequence(s,(left?M_BITE_ALT_L:M_BITE_ALT_R)+turn,M_BITE_L);
            return sequence(s,(left?M_BITE_IN_L:M_BITE_IN_R)+turn,M_BITE_R);
        case 19:return left?M_STEP_L:M_STEP_R;
        case 28:return sequence(s,M_DASH,left?M_STEP_L:M_STEP_R);
        case 20:return sequence(s,left?M_HOOK_L:M_HOOK_R,left?M_BITE_L:M_BITE_R);
        case 21:return sequence(s,left?M_HOOK_SHORT_L:M_HOOK_SHORT_R,left?M_BITE_R:M_BITE_L);
        case 24:
            if(s->reversed)return sequence(s,(left?M_TURN_ALT_L:M_TURN_ALT_R)+turn,M_BITE_L);
            return sequence(s,turn==2?(left?M_TURN_BACK_L:M_TURN_BACK_R):
                              turn==1?(left?M_TURN_BITE_L:M_TURN_BITE_R):
                                     (left?M_TURN_AHEAD_L:M_TURN_AHEAD_R),M_BITE_R);
        case 25:
            if(rear)return sequence(s,s->reversed?M_CLOSE_BACK_L:M_CLOSE_BACK_R,
                                      s->reversed?M_BITE_R:M_BITE_L);
            return sequence(s,left?M_CLOSE_L:M_CLOSE_R,left?M_BITE_L:M_BITE_R);
        case 30:return left?M_SIDE_BITE_L:M_SIDE_BITE_R;
        case 31:return M_RUSH;
        case 33:return M_TAIL;
        case 34:case 36:case 67:return M_LEAP;
        case 35:case 37:return M_LEAP_HEAVY;
        case 38:return rear?(left?M_KICK_REAR_L:M_KICK_REAR_R):(left?M_KICK_L:M_KICK_R);
        case 39:return M_PETIT;
        case 40:return M_PETIT_NEAR;
        case 41:return M_HOT_BITE;
        case 42:return M_HOT_NEAR;
        case 43:return rear?(left?M_SIDE_REAR_L:M_SIDE_REAR_R):(left?M_SIDE_L:M_SIDE_R);
        case 44:return M_CHARGE;
        case 45:return M_RAM;
        case 46:return M_ANGER;
        case 47:case 48:return M_ALERT;
        case 49:
            if(angle>135.f)return left?M_DOUBLE_BACK_L:M_DOUBLE_BACK_R;
            return angle>50.f?(left?M_DOUBLE_L:M_DOUBLE_R):M_DOUBLE;
        case 50:
            if(turn==2)return left?M_TRIPLE_BACK_L:M_TRIPLE_BACK_R;
            return turn?(left?M_TRIPLE_L:M_TRIPLE_R):M_TRIPLE;
        case 51:return M_DOUBLE_COMBO;
        case 52:return angle>50.f?(left?M_CATCH_L:M_CATCH_R):M_CATCH;
        case 55:return M_MISS;
        case 56:
            if(angle>135.f)return left?M_THROW_BACK_L:M_THROW_BACK_R;
            return angle>50.f?(left?M_THROW_L:M_THROW_R):M_THROW;
        case 57:return M_CORNER;
        case 71:return M_PAIN_L;
        case 72:return M_PAIN_R;
        case 74:return M_RIDE_HEAD;
        case 75:return M_RIDE_BODY;
        case 76:return M_TAIL_DOWN;
        case 77:return M_RIDE_TAIL;
        case 78:return M_RIDE_CRASH_HEAD;
        case 79:return M_RIDE_CRASH_BODY;
        case 80:case 81:return M_RIDE_CRASH_TAIL;
        case 82:return M_RIDE_TIRED;
        case 83:case 84:return M_SNIFF;
        case 85:case 86:return M_SEARCH;
        case 87:return M_SEARCH_ANGRY;
        case 88:return M_LOOK;
        case 89:return M_GRASS;
        case 90:return M_RECOVER;
        case 91:
            if(f->move==M_ANGER)return M_FIRE_CHARGE;
            return sequence(s,(left?M_CHARGE_IN_L:M_CHARGE_IN_R)+turn,M_FIRE_CHARGE);
        case 92:
            if(angle>135)return left?M_FLAME_BACK_L:M_FLAME_BACK_R;
            if(angle>50)return left?M_FLAME_SIDE_L:M_FLAME_SIDE_R;
            return left?M_FLAME_L:M_FLAME_R;
        case 95:
            if(s->reversed)return (left?M_NOSE_ALT_L:M_NOSE_ALT_R)+turn;
            if(angle>135.f)return left?M_NOSE_BACK_L:M_NOSE_BACK_R;
            if(angle>50.f)return left?M_NOSE_SIDE_L:M_NOSE_SIDE_R;
            return left?M_NOSE_L:M_NOSE_R;
        case 98:return M_FIRE_SIGN;
        case 99:return M_STALK_L;
        case 100:return M_STALK_R;
        case 203:
            if(turn==2)return left?(s->reversed?M_MR_FIRE_ALT_BACK_L:M_MR_FIRE_BACK_L):
                                     (s->reversed?M_MR_FIRE_BACK_R:M_MR_FIRE_ALT_BACK_R);
            if(turn==1)return left?(s->reversed?M_MR_FIRE_ALT_SIDE_L:M_MR_FIRE_SIDE_L):
                                     (s->reversed?M_MR_FIRE_SIDE_R:M_MR_FIRE_ALT_SIDE_R);
            return left?(s->reversed?M_MR_FIRE_ALT_L:M_MR_FIRE_L):
                        (s->reversed?M_MR_FIRE_R:M_MR_FIRE_ALT_R);
        default:return DEFAULT;
    }
}
static unsigned struggle(Actor *s,const Frame *f) {
    Think *q=&s->brain;
    if(ENTRY(f)) {
        q->running=0;q->reg[20]=0;
    }
    for(unsigned attempt=0;attempt<4;++attempt) {
        if(!q->running||q->bank!=11)begin_bank(s,11);
        unsigned a=next_action(s,f);
        if(!a)continue;
        unsigned pose=bind_action(s,f,a);
        if(pose==DEFAULT)continue;
        TRACE("Anja mount bank=%u ACTION=%u pose=%s stabbed=%u",q->bank,a,move_names[pose],s->rider_stabbed);
        s->rider_stabbed=0;
        return pose;
    }
    return M_RIDE_BODY;
}
static unsigned plan(Actor *s,const Frame *f) {
    if(s->pending) {
        begin_bank(s,s->pending);s->pending=0;
    } else if(s->queue!=DEFAULT) {
        unsigned next=s->queue;s->queue=DEFAULT;
        s->action=s->queued_action;
        return next;
    }
#ifdef ANJA_DEBUG
    if(getenv("ANJA_CATCH_NODE") && !s->forced_index && !s->brain.running){
        ++s->forced_index;begin_bank(s,0);s->entry=0;
        s->brain.pc=s->brain.start=DEBUG_CATCH_NODE;
    }
#endif
    for(unsigned tries=0;tries<4;tries++) {
        if(!s->brain.running) {
            begin_bank(s,s->blind?36:s->entry==2?1:s->entry?3:0);
            s->entry=0;
        }
        unsigned a=next_action(s,f);
        if(a) {
            unsigned move=bind_action(s,f,a);
            if(move!=DEFAULT)return move;
            report("Anja no binding for ACTION %u",a);
        }
    }
    return M_READY;
}
