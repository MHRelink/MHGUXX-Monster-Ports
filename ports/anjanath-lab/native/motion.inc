// Source time is expressed in 60 Hz motion samples. Turn rates are degrees/second.
// Use source root deltas and the most recent TIML keys. A skipped simulation
// sample still crosses an exact key, including at higher playback rates.
typedef struct {uint16_t first,count;} Index;
static Index angles[MOVE_COUNT],speeds[MOVE_COUNT],sounds[MOVE_COUNT],shells[MOVE_COUNT];
#define INDEX_MOVES(data,ix) do { \
    for(unsigned j=0;j<LENGTH(data);++j) { \
        Index *p=&(ix)[(data)[j].move]; \
        if(!p->count)p->first=(uint16_t)j; \
        ++p->count; \
    } \
}while(0)
static void init_indexes(void) {
    INDEX_MOVES(yaw_keys,angles); INDEX_MOVES(motion_keys,speeds);
    INDEX_MOVES(audio_keys,sounds); INDEX_MOVES(effect_keys,shells);
}
static float root_angle(unsigned id,float t) {
    Index p=angles[id]; if(!p.count)return 0;
    float sample=clampf(t,0,(float)p.count-1.f);
    // sample is nonnegative here. Keep the fractional part in floating
    // point to avoid a scalar SIMD FCVTZU round trip unsupported by the
    // Android 11 ARM64 translation layer.
    float whole=floorf(sample);
    unsigned i=(unsigned)whole,j=i+1<p.count?i+1:i;
    float a=(float)yaw_keys[p.first+i].value,b=(float)yaw_keys[p.first+j].value;
    return .01f*(a+(sample-whole)*(b-a));
}
// Em100 ap2 supplies authored approach distances separately from motion
// translation. Bake the local LMT unchanged, then submit only the guide
// delta for the accepted move to the guest. Never mutate the hunter.
static float ease(float t){
    float u=clampf(t,0,1);return u*u*(3.f-2.f*u);
}
static void start_travel(Actor *s,const Frame *f) {
    unsigned id=s->action;
    // Entry after a GU interrupt is a rest pose and has no action cost.
    if(HURT(f)||SLAIN(f)||f->move==M_READY||id>=LENGTH(stamina_cost))id=0;
    s->motion_action=id;
    s->travel_from=s->travel_to=0;s->travel_x=s->travel_z=0;s->launched=0;
    int cost=stamina_cost[id];
    if(f->move==M_DAMAGE_NOSE)cost=stamina_cost[169];
    s->stamina=fmaxf(0,s->stamina-(float)cost);
    if(!TARGET(f)||!id)return;
    const ActionTune *t=act_tune+id;
    bool leap=f->move==M_LEAP||f->move==M_LEAP_HEAVY;
    if(leap) {
        if(id<34||id>37||!t->max_range){
            id=f->move==M_LEAP?34:35;s->motion_action=id;t=act_tune+id;
        }
        s->travel_from=138.f;s->travel_to=203.f;
        // The 65-sample airborne loop has only one unit of master
        // displacement. Use the two ground clips for takeoff and braking.
        float length=clampf(f->distance,t->min_range,t->max_range)+t->z_offset;
        float rad=(f->yaw+clampf(f->bearing,-40,40))*.01745329252f;
        s->travel_x=f->position[0]+length*sinf(rad);s->travel_z=f->position[2]+length*cosf(rad);
        TRACE("Anja leap range %.0f target %.0f at %.0f,%.0f",f->distance,length,s->travel_x,s->travel_z);
    } else if((f->move==M_BITE_L||f->move==M_BITE_R||f->move==M_STEP_L||f->move==M_STEP_R)
              &&t->adjust>0 && t->limit>0 && t->z>0 && fabsf(f->bearing)<75.f){
        float r=f->yaw*.01745329252f;
        float dx=f->target[0]-f->position[0]-t->z*sinf(r)-t->x*cosf(r);
        float dz=f->target[2]-f->position[2]-t->z*cosf(r)+t->x*sinf(r);
        float portion=t->limit/fmaxf(t->limit,hypotf(dx,dz));
        s->travel_x=dx*portion;s->travel_z=dz*portion;s->travel_to=t->adjust;
    }
}
static void guide(Actor *s,const Frame *f,Cmd *cmd) {
    if(!TARGET(f)||f->delta<=0||s->travel_to<=s->travel_from)return;
    if(f->move==M_LEAP||f->move==M_LEAP_HEAVY){
        if(f->sample<s->travel_from)return;
        if(!s->launched){
            // Subtract actual grounded root travel, including GU scale,
            // terrain and push correction. Do not retarget in mid-flight.
            s->travel_x-=f->position[0];s->travel_z-=f->position[2];
            s->launched=1;
            TRACE("Anja airborne from %.0f,%.0f add %.0f,%.0f",f->position[0],f->position[2],s->travel_x,s->travel_z);
        }
    }
    float duration=s->travel_to-s->travel_from;
    float prev=ENTRY(f)?0:s->prev;
    if(prev>f->sample)return;
    float step=ease((f->sample-s->travel_from)/duration)-ease((prev-s->travel_from)/duration);
    if(step>0){
        cmd->flags|=RM_CONTROL_TRAVEL;
        cmd->travel_x=s->travel_x*step;cmd->travel_z=s->travel_z*step;
    }
    if(s->launched==1&&s->motion_action<LENGTH(act_tune)&&
       (f->move==M_LEAP||f->move==M_LEAP_HEAVY)&&crossed(s,f,s->travel_to)){
        s->launched=2;
        TRACE("Anja landing sample=%.1f d=%.0f",f->sample,f->distance);
        unsigned shake=act_tune[s->motion_action].shake;
        if(shake){cmd->flags|=RM_CONTROL_SHAKE;cmd->shake=shake;}
    }
}
static void update_motion(Actor *s,const Frame *f,Cmd *cmd) {
    if(SLAIN(f))return;
    float speed=1.f,tracking=0.f;
    Index p=speeds[f->move];
    for(unsigned i=p.first;i<(unsigned)p.first+p.count;++i) {
        const MotionKey *k=motion_keys+i;
        if(k->frame>f->sample)continue;
        if(k->channel==0)speed=k->value*.01f;
        else tracking=k->value*.01f;
    }
    if(s->rage_active)speed*=RAGE_SPEED;
    else if(s->exhausted)speed*=EXHAUST_SPEED;
    cmd->flags|=RM_CONTROL_SPEED;
    cmd->speed=clampf(speed,.15f,3.f);
    if(HURT(f))return;
    guide(s,f,cmd);
    if(s->carrying) {
        cmd->flags|=RM_CONTROL_GRIP;cmd->drop_watch=0;
    }
    if(s->motion_action==92&&crossed(s,f,fin_keys[f->move].open>=0?fin_keys[f->move].open:120))
        s->stamina=fmaxf(0,s->stamina-stamina_cost[93]);
    float angle=root_angle(f->move,f->sample);
    float turn=ENTRY(f)?0.f:angle-s->last_yaw;
    s->last_yaw=angle;
    if(tracking>0 && TARGET(f)) {
        float cap=tracking*f->delta/60.f;
        turn+=clampf(f->bearing,-cap,cap);
    }
    if((s->action==4||s->action==5||s->action==20||s->action==21||s->action==24)
        && fabsf(s->expected_turn)>1.f) {
        float end=root_angle(f->move,10000);
        if(fabsf(end)>15.f)
            turn*=clampf(s->expected_turn/end,-1.35f,1.35f);
    }
    if(fabsf(turn)>.0001f) {
        cmd->flags|=RM_CONTROL_TURN;
        cmd->turn_degrees=clampf(turn,-35.f,35.f);
    }
}
static void forms(Actor *s,const View *v,Cmd *cmd) {
    const Frame *f=&v->base;
    bool flare=s->charged || (s->rage_active && f->move!=M_ANGER);
    bool raising=(f->move==M_ANGER && f->sample>=20 && f->sample<33)||
                 (f->move==M_FIRE_CHARGE&&!s->rage_active&&f->sample>=33&&f->sample<46);
    if(f->move==M_ANGER)flare=f->sample>=33;
    if(f->move==M_FIRE_CHARGE && f->sample>=33)flare=true;
    if(f->move==M_RECOVER||SLAIN(f))flare=f->sample<25 && (s->charged||s->rage_active);
    if(ENTRY(f) && (f->move==M_FIRE_CHARGE || (s->ticks && fin_keys[s->view.base.move].close>=0 &&
       s->view.base.sample>=fin_keys[s->view.base.move].close)))s->sails=0;
    const FinKey *fin=fin_keys+f->move;
    if(fin->open>=0 && f->sample>=fin->open)s->sails=1;
    if(fin->close>=0 && f->sample>=fin->close+30)s->sails=0;
    if(s->exhausted && f->move!=M_RECOVER)s->sails=0;
    bool sail=f->move==M_ANGER?(f->sample>=20 && f->sample<321):s->sails;
    if(!s->charged && !s->rage_active && fin->close<0 && f->move!=M_ANGER &&
       f->move!=M_FIRE_CHARGE && !HURT(f)){sail=false;s->sails=0;}
#ifdef ANJA_MEDIA
    if(action_enabled)advance_forms(s,f,&flare,&raising,&sail);
#endif
    // em100/00 group 90 covers the iris, 95 leaves the eye socket open.
    // The lid is independent of the inflatable nose and sail state.
    bool closed=false;
    for(unsigned i=0;i<LENGTH(lid_intervals);i++) {
        const LidInterval *k=lid_intervals+i;
        if(k->move==f->move && f->sample>=k->first && f->sample<k->stop){closed=true;break;}
    }
    // 100 is shared. The two extra meshes are mutually exclusive; 101
    // carries the eight-frame open/close, 102 is the fully raised pose.
    bool folding=f->move==M_RECOVER || SLAIN(f) ||
                 f->move==M_CAPTURE_PIT || f->move==M_CAPTURE_SHOCK;
    int start=f->move==M_ANGER?20:f->move==M_FIRE_CHARGE?33:-1;
    bool lifting=start>=0 && f->sample>=start && f->sample<start+8;
    bool lowering=folding && f->sample<8 && s->draw!=DEFAULT &&
                  (s->draw&(BIT(16)|BIT(17)));
    bool raised=!folding && ((start>=0 && f->sample>=start+8) || flare);
    unsigned quills=s->detached?0:(lifting||lowering)?BIT(16):raised?BIT(17):0;
#ifdef ANJA_MEDIA
    if(action_enabled)quills=s->track.phase.tail_group;
#endif
    unsigned mask=BIT(0) | quills | (sail?BIT(1):0) | (raising?BIT(3):flare?BIT(4):BIT(2)) |
                  (closed?BIT(5):BIT(6)) | (s->detached?BIT(11):BIT(7)) |
                  (s->head?BIT(13)|BIT(12):BIT(8)) |
                  (s->legs[1]?BIT(14):BIT(9)) | (s->legs[0]?BIT(15):BIT(10));
    if(mask!=s->draw||ENTRY(f)){
        if(mask!=s->draw)TRACE("Anja parts mask=%04x sail=%u nose=%u frame=%.1f",mask,sail,raising?1:flare?2:0,f->sample);
        cmd->draw_mask=0x3ffffu;cmd->draw_visible=mask;
        s->draw=mask;
    }
    unsigned gate=(flare?0:2)|(sail?0:4)|(s->charged?0:8);
    if(gate!=s->gates||(f->broken_parts&14)!=gate) {
        cmd->gate_mask=14;cmd->gate_set=gate;s->gates=gate;
    }
    unsigned alt=(s->legs[0]?BIT(4):0)|(s->legs[1]?BIT(5):0);
    if(alt!=s->zones||ENTRY(f)) {
        cmd->flags|=RM_CONTROL_ZONES;cmd->alt_zones=alt;s->zones=alt;
    }
}
static void anatomy(Actor *s,const View *v,Cmd *cmd) {
    const Frame *f=&v->base;
    bool new_tail=(f->broken_parts&1)!=0 && !s->detached;
    if(new_tail) {
        s->detached=1;s->detaching=0;
        report("Anja tail detached at joint 94");
    }
    if(s->ticks==0) {
        memcpy(s->durability,v->remaining,sizeof(s->durability));
        memcpy(s->lanes,v->lanes,sizeof(s->lanes));
    }
    for(unsigned i=0;i<8;++i) {
        bool stage=v->breaks[i]>s->breaks[i];
        bool stagger=v->staggers[i]>s->staggers[i];
        if(stage||stagger||v->remaining[i]!=s->durability[i]||v->lanes[0][i]!=s->lanes[0][i]||
                v->lanes[1][i]!=s->lanes[1][i]) {
            TRACE("Anja part=%u hp=%d breakLeft=%d lane0=%d lane1=%d count=%u break=%u mask=%x loss=%u",
                  i,v->remaining[i],v->break_remaining[i],v->lanes[0][i],v->lanes[1][i],v->staggers[i],v->breaks[i],
                  f->broken_parts,f->damage);
            if(i==0 && s->charged && v->remaining[i]!=s->durability[i])
                s->jaw_damage+=(float)f->damage;
        }
        if(i==6 && v->breaks[i] && !s->detached)s->detaching=1;
        if(i==0 && v->breaks[i])s->head=1;
        if((i==4||i==5)&&v->breaks[i])s->legs[i-4]=1;
        if(stage||stagger) {
            s->reaction_pose=i==6 && stage?M_DAMAGE_TAIL:i==0?M_DAMAGE_HEAD:
                    i==4?M_DOWN_L:i==5?M_DOWN_R:M_HIT_HIGH;
        }
    }
    if(s->detaching && !SLAIN(f)){
        cmd->flags|=RM_CONTROL_DETACH;cmd->tail_joint=94;
    }
    if((s->view.base.flags&RM_MONSTER_RIDING) && !(f->flags&RM_MONSTER_RIDING)) {
        s->brain.running=0;s->queue=DEFAULT;s->action=0;
    }
    if(HURT(f)&&ENTRY(f)) {
        s->brain.running=0;s->queue=DEFAULT;
        unsigned pose=s->reaction_pose;
        // GU 0x2755b4 dispatches the stamina-drain reactions to 0x2a3198.
        // Apply the Iceborne 150-point penalty once when that proc begins.
        if((f->action&255u)==27u || (f->action&255u)==28u){
            s->stamina=fmaxf(0.f,s->stamina-150.f);
            pose=(f->action&255u)==27u?M_FLINCH_L:M_FLINCH_R;
        }
        unsigned slot=f->action&255u;
        if(slot==155)pose=M_HIT_HIGH;
        else if(slot==187)pose=M_FLINCH;
        else if(slot>=161 && slot<=165)pose=M_FLINCH_L;
        else if(f->flags&RM_MONSTER_RIDING)pose=struggle(s,f);
        else if(slot==167||slot==168)pose=slot==167?M_RIDE_DOWN_L:M_RIDE_DOWN_R;
        else if(slot==171)pose=M_FLINCH_R;
        if(v->trap_left>0){
            bool shock=(v->signals&RM_MONSTER_SHOCK_TRAP)!=0;
            pose=shock?M_PARALYSIS:M_TRAP;
        }
        else if(v->signals&RM_MONSTER_ASLEEP)pose=M_SLEEP;
        else if(v->signals&RM_MONSTER_PARALYZED)pose=M_PARALYSIS;
        else if(v->ailment_left>0)pose=f->bearing<0.f?M_STUN_R:M_STUN;
        if(s->charged && (s->jaw_damage>=JAW_LIMIT || (v->reaction_part==0 && v->breaks[0]>s->breaks[0]))) {
            s->charged=s->charging=0;s->jaw_damage=0;s->brain.reg[0]=0;
            pose=M_DAMAGE_NOSE;
            if(s->materials<3 && (v->joint_mask&1)){
                ++s->materials;cmd->flags|=RM_CONTROL_DROP;cmd->drop_watch=0;
            }
        }
        if(new_tail||s->detaching)pose=M_DAMAGE_TAIL;
        cmd->flags|=RM_CONTROL_REACTION;cmd->reaction_move=pose;
        s->reaction_pose=M_FLINCH;
        TRACE("Anja reaction %u part %u pose %s trap %.1f ailment %.1f",f->action&255,v->reaction_part,
              move_names[pose],v->trap_left,v->ailment_left);
    }
    memcpy(s->staggers,v->staggers,sizeof s->staggers);memcpy(s->breaks,v->breaks,sizeof s->breaks);
    memcpy(s->lanes,v->lanes,sizeof s->lanes);memcpy(s->durability,v->remaining,sizeof s->durability);
}
// Read live status each frame. Catch branch 0x2a is latched only when the
// hunter actually takes a bite in GU's own hit window and enters hitstun.
// A miss, blocked hit or trap interrupt must never play the throw branch.
static bool is_catch(unsigned move){
    return move==M_CATCH||move==M_CATCH_L||move==M_CATCH_R;
}
static void sense(Actor *s,const View *v) {
    const Frame *f=&v->base;
    bool hunter=TARGET(f)&&(v->signals&RM_HUNTER_ACTIVE)&&v->hunter_hp;
    // The 205/211 and 270/273 pairs differ in local Z by ~700 units
    // between the two feet. Avoid swapping stance during a crossover.
    if((v->joint_mask&(BIT(8)|BIT(9)))==(BIT(8)|BIT(9))){
        float yaw=f->yaw*.01745329252f;
        float dz=(v->joint[8][0]-v->joint[9][0])*sinf(yaw)+
                 (v->joint[8][2]-v->joint[9][2])*cosf(yaw);
        if(fabsf(dz)>40.f)s->reversed=dz<0;
    }
    unsigned group=v->hunter_action>>16,slot=v->hunter_action&65535;
    if(!(f->flags&RM_MONSTER_RIDING)||ENTRY(f))s->rider_stabbed=0;
    if((f->flags&RM_MONSTER_RIDING)&&group==16&&(slot==804 || slot==805) &&
       s->view.hunter_action!=v->hunter_action)s->rider_stabbed=1;
    s->rider_finisher=(f->flags&RM_MONSTER_RIDING)&&group==1&&slot==69;
    s->airborne=hunter&&(v->signals&RM_HUNTER_AIRBORNE);
    s->wounded=hunter&&((v->signals&RM_HUNTER_RESTRAINED)||(group==64&&(slot==25||slot==26)));
    if(!hunter||HURT(f)||!is_catch(f->move)||ENTRY(f))s->held=s->connected=0;
    if(hunter&&!HURT(f)&&is_catch(f->move)&&!ENTRY(f)&&
       (f->open_channels||s->view.base.open_channels)&&
#ifdef ANJA_MEDIA
       (!action_enabled||(v->signals&RM_HUNTER_HIT))&&
#endif
       (s->view.signals&RM_HUNTER_ACTIVE)&&s->view.hunter_hp>v->hunter_hp)s->connected=1;
    if(s->connected && group==64 && !s->held) {
        s->held=s->carrying=1;
        TRACE("Anja catch connected, action=%u:%u sample=%.1f",group,slot,f->sample);
    }
    bool throwing=f->move==M_THROW||(f->move>=M_THROW_L&&f->move<=M_THROW_BACK_R);
    if(s->carrying && (!hunter||group!=64||HURT(f)||(!is_catch(f->move)&&!throwing)||
                       (throwing&&f->sample>=226))) {
        TRACE("Anja grip released move=%u sample=%.1f hunter=%u:%u",f->move,f->sample,group,slot);
        s->carrying=0;
    }
    bool blind=(v->signals&RM_MONSTER_BLIND)!=0;
    if(blind!=s->blind){
        s->blind=blind;
        s->brain.running=0;s->queue=DEFAULT;
        if(!blind)s->pending=37;
        else if(s->pending==37)s->pending=0;
        TRACE("Anja flash state=%u",s->blind);
    }
}
static void update_state(Actor *s,const View *v,Cmd *cmd) {
    const Frame *f=&v->base;
    if(SLAIN(f))return;
    sense(s,v);
    float step=clampf(f->delta,0.f,8.f);
    s->age+=step;
    if(f->damage)++s->hits;
    if(s->rage_active) {
        s->rage-=step;
        if(s->rage<=0) {
            s->rage_active=0;s->pending=8;s->heat=0;
            cmd->flags|=RM_CONTROL_RAGE;cmd->rage_frames=0;
        }
    } else if(s->exhausted) {
        s->tired-=step;
        if(s->tired<=0) {
            s->exhausted=0;s->stamina=STAMINA_MAX;s->pending=10;
        }
    } else {
        s->heat+=(float)f->damage;
        if(s->heat>=RAGE_LIMIT) s->pending_rage=1;
        if(s->stamina<=0)s->pending_tired=1;
    }
    if(f->move==M_FIRE_CHARGE && crossed(s,f,33)) {
        s->charged=1;s->charging=0;s->jaw_damage=0;
        TRACE("Anja throat charged sample=%.1f",f->sample);
    }
    bool mr=(f->move>=M_MR_FIRE_L && f->move<=M_MR_FIRE_ALT_R)||
            (f->move>=M_MR_FIRE_ALT_SIDE_R&&f->move<=M_MR_FIRE_ALT_BACK_L);
    int release=250;
#ifdef ANJA_MEDIA
    if(action_enabled)release=charge_release[f->move];
#endif
    if((mr && f->sample>=120)||
       (f->move>=M_FLAME_L && f->move<=M_FLAME_BACK_R && release>=0 && f->sample>=release)||
       (f->move==M_RECOVER && f->sample>=25)) {
        s->charging=0;s->charged=0;s->jaw_damage=0;
    }
}
static unsigned select_next(Actor *s,const Frame *f,Cmd *cmd) {
    if((f->flags&RM_MONSTER_RIDING)&&DECIDE(f)){
        cmd->flags|=RM_CONTROL_REACTION;cmd->reaction_move=struggle(s,f);
        s->moves++;s->sounded=0;
        return DEFAULT;
    }
    if(SLAIN(f)||HURT(f))return DEFAULT;
    if(!TARGET(f)) {
        if(s->combat){s->combat=0;s->brain.running=0;s->entry=2;s->queue=DEFAULT;}
        return DECIDE(f)?M_READY:DEFAULT;
    }
    s->combat=1;
    bool arrive=f->move==M_DASH||f->move==M_WALK||f->move==M_WARY||f->move==M_DASH_TIRED||f->move==M_TIRED_WALK;
    const ActionTune *t=act_tune+(s->action<LENGTH(act_tune)?s->action:0);
    float limit=t->arrival>0?t->arrival:800,turn=t->turn>0?t->turn:70;
    float at=s->focus>0?clampf(s->focus,limit,2500.f):limit;
    bool chase=arrive && (f->distance<=at||fabsf(f->bearing)>turn);
    bool bite=is_catch(f->move)&&s->held&&f->sample>=162;
    if(!DECIDE(f)&&!(f->move==M_READY&&f->sample>=10.f)&&!(chase&&f->sample>=26)&&!bite)return DEFAULT;
    if(s->pending_rage && !s->exhausted && !bite) {
        s->rage_active=1;s->pending_rage=0;s->rage=RAGE_TIME;
        s->pending=7;s->heat=0;
        cmd->flags|=RM_CONTROL_RAGE;cmd->rage_frames=RAGE_TIME;
    } else if(s->pending_tired && !s->rage_active && s->pending!=8 && !bite) {
        s->exhausted=1;s->pending_tired=0;s->tired=EXHAUST_TIME;s->pending=9;
        s->charged=s->charging=0;
    }
    if(s->pending==0 && s->charging && !s->charged && f->move!=M_ANGER &&
       f->move!=M_FIRE_CHARGE && s->queue!=M_FIRE_CHARGE) {
        return bind_action(s,f,91);
    }
    s->expected_turn=f->bearing;
    unsigned next=plan(s,f);
    if(next!=M_READY || DECIDE(f))return next;
    return DEFAULT;
}
