// Wwise attenuation is inherited by each leaf, including overlapping layers
// of a single request. Camera pan and listener distance are separate in GU.
static float curve_shape(unsigned type,float t) {
    const float pi=3.14159265f;
    switch(type) {
    case 0:return 1.f-(1.f-t)*(1.f-t)*(1.f-t);
    case 1:return sinf(t*pi*.5f);
    case 2:return .5f*t*(3.f-t);
    case 3:return t<.5f?.5f*sinf(t*pi):1.f-.5f*sinf((1.f-t)*pi);
    case 4:return t;
    case 5:return .5f-.5f*cosf(pi*t);
    case 6:return .5f*t*(1.f+t);
    case 7:return 1.f-cosf(pi*.5f*t);
    case 8:return t*t*t;
    default:return 0.f; // 9: hold the left endpoint
    }
}
static float sample_curve(const AirPoint *p,unsigned length,float distance) {
    if(!length)return 0.f;
    if(distance<p[0].x)return p[0].y;
    for(unsigned i=1;i<length;i++) {
        if(distance>=p[i].x)continue;
        const AirPoint *a=p+i-1,*b=a+1;
        float u=(distance-a->x)/(b->x-a->x);
        return a->y+(b->y-a->y)*curve_shape(a->shape,u);
    }
    return p[length-1].y;
}
static float curve_at(unsigned start,unsigned length,float distance) {
    return sample_curve(air_points+start,length,distance);
}
static float control(Control c,float value) {
    return sample_curve(rtpc_points+c.first,c.count,value);
}
typedef struct {float distance,pan,angle,azimuth;} Listener;
typedef struct { ReVec origin,axis; } Emitter;
static Emitter emitter_pose(const View *v,int j,int bone,ReVec shift) {
    const Frame *f=&v->base;
    ReVec origin=vec3(f->position);
    if(j>=0 && (v->joint_mask&BIT(j)))origin=vec3(v->joint[j]);
    float yaw=f->yaw*.01745329252f;
    ReVec axis=re_vec(sinf(yaw),0,cosf(yaw));
    origin.x+=shift.x*axis.z+shift.z*axis.x;
    origin.y+=shift.y;
    origin.z+=shift.z*axis.z-shift.x*axis.x;
    if((bone==254||bone==3||bone==4||bone==120||bone==400||bone==401) &&
       (v->joint_mask&3)==3) {
        ReVec dir=re_mad(vec3(v->joint[1]),vec3(v->joint[0]),-1.f);
        if(re_normalize(&dir))axis=dir;
    }
    // WWEV bone 254 uses em100.WSPL row 2000, expressed in head space.
    if(bone==254 && j>=0 && (v->joint_mask&BIT(j))) {
        ReVec right=re_cross(re_vec(0,1,0),axis);
        if(re_normalize(&right)) {
            ReVec up=re_cross(axis,right);
            origin=re_mad(re_mad(origin,up,voice_offset_y),axis,voice_offset_z);
            axis=re_mad(re_mad(re_vec(0,0,0),axis,voice_axis_z),up,voice_axis_y);
        }
    }
    return (Emitter){origin,axis};
}
static Listener locate(const Actor *s,const View *v,Emitter e) {
    const Frame *f=&v->base;
    ReVec origin=e.origin,axis=e.axis;
    const RmMonsterObservationV1 *a=&s->audio_view;
    if(a->instance==f->instance && (a->flags&RM_OBS_LISTENER)) {
        RmMonsterSpatialV1 spatial;
        const float source[3]={origin.x,origin.y,origin.z};
        if(!rm_monster_spatial_v1(a,source,125.f,&spatial)){
            float d=spatial.distance;
            float angle=d>1.f?acosf(clampf(re_dot(vec3(spatial.to_listener),axis)/d,-1.f,1.f))*57.2957795f:0.f;
            return (Listener){d,clampf(spatial.pan,-.97f,.97f),angle,spatial.azimuth};
        }
    }
    float pan=0.f,azimuth=0.f;
    if(camera_ready) {
        ReVec ray=re_mad(origin,canvas.view.eye,-1.f);
        if(re_normalize(&ray)) {
            float side=re_dot(ray,canvas.view.x),forward=re_dot(ray,canvas.view.z);
            pan=clampf(side,-.97f,.97f);
            azimuth=atan2f(side,forward)*57.2957795f;
        }
    }
    if(!TARGET(f) && !camera_ready)return (Listener){.distance=1000.f};
    ReVec ear=TARGET(f)?vec3(f->target):canvas.view.eye;
    if(TARGET(f))ear.y+=125.f; // GU's target point is at ground level
    ReVec to=re_mad(ear,origin,-1.f);
    float distance=sqrtf(re_dot(to,to));
    if(!isfinite(distance))return (Listener){.distance=1000.f};
    float angle=0.f;
    if(distance>1.f)angle=acosf(clampf(re_dot(to,axis)/distance,-1.f,1.f))*57.2957795f;
    return (Listener){distance,pan,angle,azimuth};
}
typedef struct {float left,right,lp,hp,send[2];} Stereo;
static Stereo spatial_mix(const Profile *p,Listener l) {
    float d=l.distance;
    float level=clampf(1.f+curve_at(p->vol,p->nvol,d),0.f,2.f);
    level*=clampf(1.f+control(rtpc_bearing,l.azimuth),0.f,1.f);
    // The authored cone angles span both sides of the forward vector.
    float edge=p->outside>p->inside?clampf((2.f*l.angle-p->inside)/(p->outside-p->inside),0.f,1.f):0.f;
    if(edge>0.f)level*=powf(10.f,edge*p->db*.05f);
    float spread=curve_at(p->spr,p->nspr,d)*.01f;
    float focus=curve_at(p->focus,p->nfocus,d)*.01f;
    float pan=l.pan*(1.f-spread*(1.f-focus));
    float lp=fmaxf(curve_at(p->lp,p->nlp,d),edge*p->cone_lp);
    float hp=fmaxf(curve_at(p->hp,p->nhp,d),edge*p->cone_hp);
    return (Stereo){level*sqrtf(1.f-pan),level*sqrtf(1.f+pan),lp,hp,{0.f,0.f}};
}
static Stereo route_mix(const SoundNode *n,Listener l,bool bus) {
    Stereo m=spatial_mix(sound_profiles+n->profile,l);
    m.lp=clampf(m.lp+n->lp,0.f,100.f);
    m.hp=clampf(m.hp+n->hp,0.f,100.f);
    float dry=route_gain*(bus?1.f:fallback_trim);
    if(bus && (n->near_send>0.f || n->far_send)) {
        float power=sqrtf(.5f*(m.left*m.left+m.right*m.right));
        m.send[0]=power*n->near_send*aux_gain[0];
        float distant=n->far_send?clampf(1.f+control(rtpc_far_send,l.distance),0.f,1.f):0.f;
        m.send[1]=power*distant*aux_gain[1];
        // Matrix 0 is wet-only. Matrix 1 has a direct component, opened
        // by the bank only past the authored distance threshold.
        dry+=n->near_send*aux_gain[0]*aux_direct[0]+distant*aux_gain[1]*aux_direct[1];
    }
    m.left*=dry;m.right*=dry;
    return m;
}
