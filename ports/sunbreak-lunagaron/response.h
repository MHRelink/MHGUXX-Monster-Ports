// The frame preceding GU contact owns the active part rules. The settlement
// happens before the next callback and can change the current action.
static bool shattered_pose(unsigned id){
    return id==M_SHATTER||id==M_SHATTER_UP||id==M_CRACK||id==M_CRACK_UP;
}
static unsigned track_events(const Actor *a,const Plan *plan,const Phase *phase,float local){
    unsigned result=0;
    if(local<0)return 0;
    unsigned from=a->local<0?0:(unsigned)a->local+1;
    for(unsigned i=from;i<=phase->end&&i<=local;i++)result|=steps[plan->offset+i].bits;
    return result;
}
// The source supplies ten compensation rates. GU reports a batch per tick,
// so select the lost-HP band once, at the start of this damage batch.
static float anger_rate(unsigned hp,unsigned maximum){
    if(!maximum||hp>=maximum)return anger_rates[0];
    unsigned band=(unsigned)(((uint64_t)(maximum-hp)*COUNT(anger_rates))/maximum);
    return anger_rates[band<COUNT(anger_rates)?band:COUNT(anger_rates)-1];
}
static void damage_received(Actor *a,const View *v,const RmMonsterCombatV1 *r){
    const Frame *f=&v->base;
    if(a->age-a->reaction_time>4){a->reaction_kind=0;a->break_mask=0;}
    for(unsigned k=0;k<8;k++){
        if(v->breaks[k]>a->last.breaks[k]){
            a->break_mask|=BIT(k);a->reaction_time=a->age;
        }
    }
    if((r->flags&RM_COMBAT_REACTION)&&!(r->flags&RM_COMBAT_GUARDED)){
        a->reaction_kind=r->reaction;
        a->reaction_part=r->reaction==14?r->secondary:r->part;
        a->reaction_angle=r->bearing;
        a->reaction_time=a->age;
    }
    // MultiPartsVital defaults to all eight physical parts. A poison tick,
    // a scripted HP change or a NoSub window must not break the ice.
    unsigned points=0;
    for(unsigned k=0;k<8;k++){
        unsigned room=f->max_hp>points?f->max_hp-points:0;
        points+=r->accepted[k]<room?r->accepted[k]:room;
    }
    if(points&&a->form&&!(a->gates&KEEP_ICE)&&!shattered_pose(f->move)){
        a->threshold+=points;
        if(a->threshold>=ice_limits[a->breaks<4?a->breaks:3])a->shatter=1;
    }
    if(points&&!timed_rage(a,v)){
        unsigned prior=a->last.base.instance?a->last.base.hp:f->hp;
        a->anger=fminf(LUNA_RAGE_LIMIT,a->anger+points*anger_rate(prior,f->max_hp));
    }
    if(r->hits||r->flags||f->damage)
        TRACE("Luna credit move=%s hpdelta=%u hits=%u points=%u last=%u kind=%u part=%u secondary=%u bearing=%.2f flags=%u gates=%u ice=%.1f anger=%.2f",
               motion[f->move].name,f->damage,r->hits,points,r->last_part,r->reaction,r->part,r->secondary,
               r->bearing,r->flags,a->gates,a->threshold,a->anger);
}
static void settle(Actor *a,const View *v,unsigned gates){
    const Frame *f=&v->base;
    RmMonsterCombatV1 r={.size=sizeof r,.version=1};
    if(!combat(host,v,&r)&&r.instance==a->id)damage_received(a,v,&r);
    else if(!a->last.base.instance)report("Luna combat report missing for instance=%u",a->id);
    if(a->ai.armor)gates|=PROTECT;
    if(shattered_pose(f->move))gates|=KEEP_ICE|PROTECT;
    if((gates&PROTECT)&&!(f->flags&RM_MONSTER_REACTION))
        part_action(v,RM_ACTION_REACTION_GUARD,0,RM_GUARD_FLINCH|RM_GUARD_SECONDARY);
    a->gates=gates;
}
static unsigned direction_index(float bearing){
    // Front, left, right, rear left, rear right in the MOTFSM.
    float angle=fabsf(bearing);
    if(angle<=45.f)return 0;
    return (angle>=135.f?3:1)+(bearing>0);
}
static unsigned reaction_pose(const Actor *a,const View *v,unsigned part){
    bool up=a->stance;
    bool fly=(v->signals&RM_MONSTER_IN_FLIGHT)!=0;
    float angle=a->reaction_kind?a->reaction_angle:a->last.base.bearing;
    bool left=angle<0,alt=a->idle&1;
    unsigned recovery=up?(alt?M_SHOCK_UP_ALT:M_SHOCK_UP):(alt?M_SHOCK_ALT:M_SHOCK);
    if(v->trap_left>0){
        return (v->signals&RM_MONSTER_SHOCK_TRAP)?recovery:
            v->signals&RM_MONSTER_ASLEEP?M_PIT_SLEEP:v->signals&RM_MONSTER_STUNNED?M_PIT_STUN:
            v->signals&RM_MONSTER_PARALYZED?M_PIT_SHOCK:M_PIT;
    }
    if(v->signals&RM_MONSTER_ASLEEP)return fly?M_FALL_SLEEP:up?M_SLEEP_UP:M_SLEEP;
    if(v->signals&RM_MONSTER_PARALYZED)return fly?(alt?M_FALL_SHOCK_ALT:M_FALL_SHOCK):recovery;
    if(v->signals&RM_MONSTER_STUNNED){
        if(a->last.base.move==M_FALL_TO_STUN)return M_STUN_LANDED;
        return fly?M_FALL_STUN:left?(up?M_STUN_L_UP:M_STUN_L):(up?M_STUN_UP:M_STUN);
    }
    // Slot 37 reports the accepted reaction before GU starts its timer.
    // End with FlyDown*Start, so there is no plain down loop or get-up
    // between the falling motion and the queued ground status.
    if(fly&&(v->base.action&255)==37&&v->ailment_left<=0){
        if(a->reaction_kind==4)return M_FALL_TO_SLEEP;
        if(a->reaction_kind==5)return M_FALL_TO_SHOCK;
        if(a->reaction_kind==7)return M_FALL_TO_STUN;
    }
    bool flashed=(v->signals&RM_MONSTER_BLIND)&&!(a->last.signals&RM_MONSTER_BLIND);
    if(fly)return flashed?M_FALL_FLASH:M_FALL;
    if(a->shatter)return up?M_SHATTER_UP:M_SHATTER;
    bool heavy=(a->break_mask&BIT(part))||(v->base.action&255)==27||(v->base.action&255)==28||
               flashed;
    return (up?M_FLINCH_UP:M_FLINCH)+(heavy?5:0)+direction_index(angle);
}
