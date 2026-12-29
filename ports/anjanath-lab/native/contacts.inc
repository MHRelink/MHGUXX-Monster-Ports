// The body graph and legacy HTS graph never run together. Every contact
// retains the live HDE row (including guarding, knockback, element and stun).
static void action_problem(Actor *s,const Frame *f,const char *what,unsigned key) {
    if(!s->track.warned)
        report("Anja actions: %s instance=%u move=%u sample=%.2f index=%u",what,s->id,f->move,f->sample,key);
    s->track.warned=true;
}
static Edit edit_at(unsigned kind,unsigned slot) {
    return (Edit){.size=sizeof(Edit),.version=1,.kind=kind,.slot=slot};
}
static bool issue(Actor *s,const View *v,const Edit *e) {
    if(s->track.issued>=RM_ACTION_LIMIT||send_action(host,v,e)){
        action_problem(s,&v->base,"command refused",e->kind);
        return false;
    }
    ++s->track.issued;
    return true;
}
static const float *watched(const Actor *s,const View *v,unsigned i){
    if(i<16)return (v->joint_mask&BIT(i))?v->joint[i]:NULL;
    return s->audio_clock?rm_monster_extra_joint(&s->audio_view,i-16):NULL;
}
static void interpolate_xyz(float dst[3],const float *a,const float *b,float t) {
    for(int i=0;i<3;++i)dst[i]=a[i]+(b[i]-a[i])*t;
}
static float span_xyz(const float *a,const float *b) {
    float x=b[0]-a[0],y=b[1]-a[1],z=b[2]-a[2];
    return sqrtf(x*x+y*y+z*z);
}
static bool col_position(const Actor *s,const View *v,unsigned i,float xyz[3]){
    const CollisionPoint *p=col_points+i;
    const float *a=watched(s,v,p->a),*b=watched(s,v,p->b);
    if(!a||!b)return false;
    interpolate_xyz(xyz,a,b,p->t);
    return true;
}
static void abandon(Actor *s,const View *v,unsigned slot) {
    Edit cancel=edit_at(RM_ACTION_CANCEL,slot);
    if(issue(s,v,&cancel))s->track.slots[slot]=(HitSlot){0};
}
static void refresh_slots(Actor *s,const View *v) {
    ActionTrack *a=&s->track;
    for(unsigned i=0;i<RM_ACTION_SLOTS;i++) {
        HitSlot *live=a->slots+i;
        if(!live->kind)continue;
        Snapshot st={.size=sizeof st,.version=1};
        if(read_action(host,v,i,&st)||st.instance!=s->id||st.slot!=i) {
            action_problem(s,&v->base,"missing slot",i);
            continue;
        }
        bool current=live->epoch==a->epoch;
        const CollisionKey *key=col_keys+live->key;
        if(st.status==RM_ACTION_REJECTED)action_problem(s,&v->base,"HDE rejected",key->row);
        // The old action host needs a per-window latch. On PR43 this is
        // diagnostic only: GU owns the serial and each receiver's history.
        // Ignore the previous move's detached front in both cases.
        if(current&&st.contact!=255){
            if(trace_terrain||!(a->hit&BIT(key->latch)))
                TRACE("Anja contact move=%u t=%.2f row=%u key=%u part=%u slot=%u receiver=%u hp=%u",
                      v->base.move,v->base.sample,key->row,live->key,live->part,i,st.contact,v->hunter_hp);
            a->hit|=BIT(key->latch);
        }
        if(current&&live->kind==FRONT) {
            Jet *j=&a->jet;
            if(st.status==RM_ACTION_TERRAIN || st.status==RM_ACTION_EXPIRED ||
               st.status==RM_ACTION_HIT) {
                j->arrived=true;
                memcpy(j->to,st.end,sizeof j->to);
                if(st.status==RM_ACTION_TERRAIN) {
                    j->wall=true;
                    j->limit=span_xyz(j->from,st.end);
                }
            }
        }
        if(st.status!=RM_ACTION_ACTIVE){
            TRACE("Anja finish move=%u key=%u slot=%u type=%u result=%u receiver=%u p=%.1f,%.1f,%.1f",
                  v->base.move,live->key,i,live->kind,st.status,st.contact,st.end[0],st.end[1],st.end[2]);
            *live=(HitSlot){0};
        }
    }
}
static bool in_window(const Actor *s,const Frame *f,const CollisionKey *k) {
    if(SLAIN(f)||HURT(f)||(f->flags&RM_MONSTER_RIDING))return false;
    unsigned gates=(s->detached?1:0)|(s->charged?0:8);
    if((gates&k->require)!=k->require||(gates&k->exclude))return false;
    if(!trace_terrain&&(s->track.hit&BIT(k->latch)))return false;
    if(f->sample<k->start)return false;
    if(f->sample<k->stop)return true;
    // Deliver a narrow window once if a fast real step crossed both keys.
    // Never replay all earlier contacts on entry, a seek or an area change.
    return !ENTRY(f)&&!(f->flags&(RM_MONSTER_SEEK|RM_MONSTER_AREA_CHANGED))&&
           s->prev>=0&&s->prev<k->start&&f->sample-s->prev<=24.f;
}
static unsigned slot_for(Actor *s,const View *v,unsigned key,unsigned part,unsigned reserved) {
    ActionTrack *a=&s->track;
    unsigned empty=RM_ACTION_SLOTS;
    for(unsigned i=0;i<RM_ACTION_SLOTS;i++){
        HitSlot *live=a->slots+i;
        if(reserved&BIT(i))continue;
        if(live->kind==ATTACHED&&live->epoch==a->epoch&&live->key==key&&live->part==part)return i;
        if(!live->kind&&empty==RM_ACTION_SLOTS)empty=i;
    }
    if(empty==RM_ACTION_SLOTS)action_problem(s,&v->base,"contact pool full",key);
    return empty;
}
static bool emit_volume(Actor *s,const View *v,Edit *e,unsigned kind,unsigned key,unsigned part,
                        unsigned *reserved) {
    ActionTrack *a=&s->track;
    unsigned slot=slot_for(s,v,key,part,*reserved);
    if(slot>=RM_ACTION_SLOTS)return false;
    e->slot=slot;
    e->kind=kind==ATTACHED?(a->slots[slot].kind?RM_ACTION_RESHAPE:RM_ACTION_ATTACK):RM_ACTION_LAUNCH;
    // Only the PR43 export guarantees support for the extended flag bits.
    // A reshape already owns its GU serial, rank and terrain clipping mode.
    if(trace_terrain && e->kind!=RM_ACTION_RESHAPE){
        const CollisionKey *member=col_keys+key;
        const CollisionRow *row=col_rows+member->row;
        if(rm_monster_hit_group(e,member->latch+1u,row->priority)){
            action_problem(s,&v->base,"invalid hit group",key);
            return false;
        }
        if(kind==ATTACHED&&row->shell&&row->shell!=6)
            e->data.attack.flags|=RM_ACTION_CLIP_TERRAIN;
        TRACE("Anja strike move=%u key=%u row=%u slot=%u group=%u priority=%u clip=%u",
              v->base.move,key,member->row,slot,member->latch+1u,row->priority,
              !!(e->data.attack.flags&RM_ACTION_CLIP_TERRAIN));
    }
    if(!issue(s,v,e))return false;
    a->slots[slot]=(HitSlot){a->epoch,(uint8_t)kind,(uint8_t)key,(uint8_t)part};
    *reserved|=BIT(slot);
    if(e->kind!=RM_ACTION_RESHAPE)
        TRACE("Anja volume move=%u t=%.2f row=%u key=%u part=%u slot=%u kind=%u radius=%.1f frames=%.2f a=%.0f,%.0f,%.0f b=%.0f,%.0f,%.0f",
              v->base.move,v->base.sample,e->data.attack.row,key,part,slot,kind,e->data.attack.radius,e->data.attack.frames,
              e->data.attack.start[0],e->data.attack.start[1],e->data.attack.start[2],
              e->data.attack.end[0],e->data.attack.end[1],e->data.attack.end[2]);
    return true;
}
static void breath_front(Actor *s,const View *v,unsigned k,unsigned *reserved,float step,float scale){
    ActionTrack *a=&s->track;
    const CollisionKey *key=col_keys+k;
    const CollisionRow *row=col_rows+key->row;
    Jet *j=&a->jet;
    *j=(Jet){.scale=scale,.limit=3000.f*scale};
    memcpy(j->from,v->joint[0],sizeof j->from);
    memcpy(j->to,v->joint[1],sizeof j->to);
    // The 11 -> 17 impact cue is two source samples after ignition. Use
    // that lead for all jets, in scene ticks, including the launch scan.
    // The front is independent of any head turn or interrupt after release.
    float frames=fmaxf(2.f/step, j->limit/4000.f);
    Edit e=edit_at(0,0);
    e.data.attack.row=key->row;
    e.data.attack.radius=col_volumes[row->first].radius*scale;
    e.data.attack.frames=frames;
    e.data.attack.flags=RM_ACTION_PIERCE;
    for(unsigned axis=0;axis<3;axis++) {
        e.data.attack.start[axis]=j->from[axis];
        e.data.attack.velocity[axis]=(j->to[axis]-j->from[axis])/frames;
    }
    if(emit_volume(s,v,&e,FRONT,k,255,reserved)){
        a->fired|=BIT(key->latch);
        j->ready=true;
    }
}
static void breath_impact(Actor *s,const View *v,unsigned k,unsigned *reserved,float step) {
    ActionTrack *a=&s->track;
    const CollisionKey *key=col_keys+k;
    const CollisionRow *row=col_rows+key->row;
    const Jet *j=&a->jet;
    // The broad 17 is a stationary blast at the clipped end of 11. Never
    // sweep its large radius from the mouth or re-aim it toward a hunter.
    if((a->fired&BIT(key->latch))||!j->ready||!j->arrived)return;
    Edit e=edit_at(0,0);
    e.data.attack.row=key->row;
    e.data.attack.radius=col_volumes[row->first].radius*j->scale;
    e.data.attack.frames=fmaxf(1.f,(key->stop-v->base.sample)/step);
    memcpy(e.data.attack.start,j->to,sizeof j->to);
    if(emit_volume(s,v,&e,BLAST,k,255,reserved))a->fired|=BIT(key->latch);
}
static bool terrain_query(const View *v,const float *from,const float *to,float radius,
                          RmMonsterTraceResultV1 *hit){
    RmMonsterTraceV1 path={.size=sizeof path,.version=1,.radius=radius};
    memcpy(path.start,from,sizeof path.start);
    memcpy(path.end,to,sizeof path.end);
    *hit=(RmMonsterTraceResultV1){.size=sizeof *hit,.version=1};
    if(trace_terrain(host,v,&path,hit) || !isfinite(hit->fraction)){
        TRACE("Anja terrain unavailable move=%u sample=%.2f radius=%.1f",v->base.move,v->base.sample,radius);
        return false;
    }
    TRACE("Anja probe move=%u f=%.2f r=%.1f flags=%u dist=%.2f normal=%.3f,%.3f,%.3f",
          v->base.move,v->base.sample,radius,hit->flags,hit->distance,
          hit->normal[0],hit->normal[1],hit->normal[2]);
    return true;
}
// Flame can run along the floor up to the center-line impact. Treating
// a broad, shallow jet as a rigid sphere on the ground removes much of
// its reach. Only a face steeper than 45 degrees or an overhang blocks
// the outside of the jet. The center ray still stops at any surface.
static float into_face(const RmMonsterTraceResultV1 *h,const float *p,const float *q){
    // A sweep at a triangle seam can return just a horizontal normal
    // (HIT|NORMAL), even on a continuous floor. Only classify a confirmed
    // face as a wall. The axis ray still bounds the jet at an unknown edge.
    const unsigned required=RM_TRACE_HIT|RM_TRACE_NORMAL|RM_TRACE_SURFACE;
    if((h->flags&required)!=required)return 0.f;
    const float *n=h->normal;
    if(n[1]>0.f && n[1]*n[1]>=n[0]*n[0]+n[2]*n[2])return 0.f;
    float d=0.f;
    for(unsigned axis=0;axis<3;axis++)d+=(p[axis]-q[axis])*n[axis];
    return fmaxf(d,0.f);
}
// Only trim the open end of the sustained jet. The airborne front and
// shell 17 keep their world-space path. A whole-axis ray must precede
// subdivision or a section can start on the far side of a wall.
static float jet_range(const View *v,const CollisionRow *row,float scale,const Jet *j){
    float legacy=j->wall?clampf(j->limit/(scale*3000.f),0.f,1.f):1.f;
    if(!trace_terrain)return legacy;
    const float *p=v->joint[0],*q=v->joint[1];
    RmMonsterTraceResultV1 h;
    if(!terrain_query(v,p,q,0,&h))return legacy;
    float ray=clampf(h.fraction,0.f,1.f),cap=ray;
    float wall=into_face(&h,p,q);
    // Shell 11 widens in four steps. If a wider section starts inside
    // the approaching face, try the preceding, narrower one. Never turn
    // a muzzle touching the floor into a zero-length shot on departure.
    // At most one ray, three stationary probes and one sweep (8/16).
    for(int i=(int)row->count-1;i>=0;--i){
        float u=(float)i/row->count;
        if(u>=cap)continue;
        float a[3],b[3],radius=col_volumes[row->first+i].radius*scale;
        // The sphere sweep reports initial floor contact if the jaw is
        // low. In that case the ray's wall normal still bounds the tip.
        float stop=wall>0.f?fminf(cap,ray-radius/wall):cap;
        if(stop<=u){cap=u;continue;}
        interpolate_xyz(a,p,q,u);
        interpolate_xyz(b,p,q,cap);
        if(i>0){
            if(!terrain_query(v,a,a,radius,&h))break;
            if(h.flags&RM_TRACE_HIT){
                float approach=into_face(&h,p,q);
                TRACE("Anja overlap move=%u f=%.2f part=%d r=%.1f inward=%.2f",
                      v->base.move,v->base.sample,i,radius,approach);
                if(approach<=0.f){cap=stop;break;}
                cap=u;
                continue;
            }
        }
        if(terrain_query(v,a,b,radius,&h) && !(h.flags&RM_TRACE_INITIAL) && into_face(&h,p,q)>0.f)
            stop=fminf(stop,u+(cap-u)*clampf(h.fraction,0.f,1.f));
        cap=stop;
        break;
    }
    TRACE("Anja terrain move=%u f=%.2f launch=%.2f ray=%.2f end=%.2f wall=%.1f",v->base.move,v->base.sample,
          j->limit,ray*3000.f*scale,cap*3000.f*scale,wall);
    return cap;
}
static void contacts(Actor *s,const View *v,const Cmd *cmd) {
    ActionTrack *a=&s->track;
    const Frame *f=&v->base;
    a->issued=0;
    if(ENTRY(f)||!a->epoch||(f->flags&RM_MONSTER_AREA_CHANGED)) {
        ++a->epoch;
        a->hit=a->fired=0;
        a->jet=(Jet){0};
    }
    refresh_slots(s,v);
    unsigned reserved=0;
    const CollisionSpan range=col_spans[f->move];
    float scale=(v->joint_mask&3)==3?span_xyz(v->joint[0],v->joint[1])/3000.f:0;
    float step=clampf(cmd->speed,.15f,3.f);
    for(unsigned index=0;index<range.count;++index) {
        unsigned k=range.first+index;
#ifdef ANJA_DEBUG
        // Reverse the original order in the isolated competition test.
        if(getenv("ANJA_REVERSE_HITS"))k=range.first+range.count-1-index;
#endif
        const CollisionKey *key=col_keys+k;
        if(!in_window(s,f,key))continue;
        const CollisionRow *row=col_rows+key->row;
        unsigned shell=row->shell;
        if(shell==17) {
            breath_impact(s,v,k,&reserved,step);
            continue;
        }
        if(!(scale>.16f&&scale<2.8f)){
            action_problem(s,f,"invalid joint scale",k);
            continue;
        }
        float cap=1.f;
        if(shell&&shell!=6){
            if(!(a->fired&BIT(key->latch)))breath_front(s,v,k,&reserved,step,scale);
            if(!a->jet.arrived)continue;
            cap=jet_range(v,row,scale,&a->jet);
        }
        for(unsigned i=0;i<row->count;i++){
            const CollisionShape *vol=col_volumes+row->first+i;
            Edit e=edit_at(0,0);
            e.data.attack.row=key->row;
            e.data.attack.radius=vol->radius*scale;
            // Renewable watchdog. Stop on the exact stop sample below.
            e.data.attack.frames=10.f;
            float *p=e.data.attack.start,*q=e.data.attack.end;
            if(!shell){
                if(!col_position(s,v,vol->a,p)||!col_position(s,v,vol->b,q)){
                    action_problem(s,f,"missing COL anchor",k);
                    continue;
                }
            }else if(shell==6){
                memcpy(p,v->joint[0],3*sizeof(float));
                memcpy(q,p,3*sizeof(float));
            }else{
                // Sustained flame follows the current emitter after the
                // independent front. MR keeps its four original COL radii.
                float u=(float)i/row->count;
                if(u>=cap)continue;
                interpolate_xyz(p,v->joint[0],v->joint[1],u);
                interpolate_xyz(q,v->joint[0],v->joint[1],fminf(cap,(float)(i+1)/row->count));
            }
            emit_volume(s,v,&e,ATTACHED,k,i,&reserved);
        }
    }
    // Do not recycle the slot on the cancellation tick. Independent
    // projectiles finish in world space, even across a new motion entry.
    for(unsigned i=0;i<RM_ACTION_SLOTS;++i)
        if(a->slots[i].kind==ATTACHED && !(reserved&BIT(i)))abandon(s,v,i);
}
