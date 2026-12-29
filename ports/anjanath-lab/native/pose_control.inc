// Independent em100 body layers. The main LMT already contains the v0.7
// poses. Send only their residual in GU joint-local coordinates.
static void advance_forms(Actor *s,const Frame *f,bool *flare,bool *raising,bool *sail) {
    FormPhase *p=&s->track.phase;
    float dt=clampf(f->delta,0,8);
    bool terminal=authored_fall[f->move]||SLAIN(f);
    bool angry=f->move==M_ANGER,charge=f->move==M_FIRE_CHARGE;
    bool want_nose=(*flare||*raising)&&!terminal;
    bool open_now=(angry&&crossed(s,f,20))||(charge&&crossed(s,f,HEAT_CUE));
    float nose_start=angry?20.f:(float)HEAT_CUE;
    // The raised cards already have a different mesh. A charge immediately
    // following rage must not replay the transitional mesh a second time.
    bool quills=!s->detached&&!terminal&&(want_nose||s->charged);
    if(s->detached){
        p->quill=0;p->tail_group=0;
    }else if(quills){
        if(open_now&&!p->bristled&&p->quill==0)p->quill=clampf(f->sample-nose_start,0,8);
        else if(!p->initialized)p->quill=8;
        else if(p->bristled&&p->quill<8&&(angry||charge)&&f->sample>=nose_start)
            p->quill=clampf(f->sample-nose_start,0,8);
        else p->quill=fminf(8,p->quill+dt);
        p->tail_group=p->quill>=8?BIT(17):BIT(16);
    }else{
        if(p->bristled&&terminal)p->quill=fmaxf(0,p->quill-f->sample);
        else if(!p->bristled)p->quill=fmaxf(0,p->quill-dt);
        p->tail_group=p->quill>0?BIT(16):0;
    }
    p->bristled=quills;
    if(want_nose) {
        if(!p->nose_visible) {
            p->nose=open_now?clampf(f->sample-nose_start,0,36):p->initialized?0.f:36.f;
        }else if(p->closing)p->nose=clampf(37.f-p->nose,0,36);
        else if((angry||(charge&&!s->rage_active))&&f->sample>=nose_start&&p->nose<36.f)
            p->nose=clampf(f->sample-nose_start,0,36);
        else p->nose=fminf(36,p->nose+dt);
        p->closing=false;p->nose_visible=true;
    }else if(p->nose_visible){
        if(!p->closing){
            p->nose=p->nose>=36.f?0.f:clampf(37.f-p->nose,0,37);
            if(terminal)p->nose=fmaxf(p->nose,f->sample);
            p->closing=true;
        }else p->nose=fminf(37,p->nose+dt);
        p->nose_visible=p->nose<37.f;
    }
    // ModelPartsCtrl changes the mesh before the full 36-sample pose
    // settles. Keep the intermediate surface through an interrupted raise.
    float rise=p->closing?37.f-p->nose:p->nose;
    *raising=p->nose_visible&&rise<13.f;
    *flare=p->nose_visible&&(!*raising||s->charged);

    const FinKey *key=fin_keys+f->move;
    bool close=terminal||s->exhausted||(key->close>=0 && f->sample>=key->close);
    bool want_fin=*sail&&!close;
    if(angry) {
        // The roar has its own fully authored deformation. Do not layer a
        // second 6.1 over it or keep stale transforms after its last frame.
        p->fin_visible=false;p->tucking=false;p->fade=0;
    }else{
        bool reverse=p->fin_visible&&(want_fin==p->tucking);
        if(reverse){
            memcpy(p->fin_from,p->fin_last,sizeof p->fin_from);
            p->fade=6.f;
        }else p->fade=fmaxf(0,p->fade-dt);
        if(want_fin) {
            if(!p->fin_visible||p->tucking) {
                p->fin=key->open>=0?fmaxf(0,f->sample-key->open):p->initialized?0.f:48.f;
                p->tucking=false;
            }else if(key->open>=0&&f->sample>=key->open)p->fin=f->sample-key->open;
            else p->fin+=dt;
            if(p->fin>198.f)p->fin=48.f+fmodf(p->fin-48.f,150.f);
            p->fin_visible=true;
        }else if(p->fin_visible){
            if(!p->tucking) {
                p->tucking=true;
                p->fin=key->close>=0&&f->sample>=key->close?f->sample-key->close:0.f;
            }else p->fin+=dt;
            p->fin_visible=p->fin<30.f;
            if(!p->fin_visible)p->fade=0;
        }
        *sail=p->fin_visible;
    }
    bool heated=s->charged&&!terminal&&!s->exhausted;
    if(!heated)p->heat=p->flash=0;
    else if(charge&&f->sample>=HEAT_CUE){
        float t=f->sample-HEAT_CUE;
        p->flash=fmaxf(0,blaze_length-t);
        p->heat=fmodf(fmaxf(t-blaze_length,0),heat_period);
    }else if(p->heated) {
        float step=fminf(p->flash,dt);
        p->flash-=step;
        p->heat=fmodf(p->heat+dt-step,heat_period);
    }
    p->heated=heated;
    p->initialized=true;
}
static LayerPose mix_pose(const LayerPose *a,const LayerPose *b,float t) {
    LayerPose r;
    float dot=0,n=0;
    for(int i=0;i<4;i++)dot+=a->q[i]*b->q[i];
    for(int i=0;i<4;i++){
        r.q[i]=a->q[i]*(1.f-t)+(dot<0?-t:t)*b->q[i];
        n+=r.q[i]*r.q[i];
    }
    float inv=1.f/sqrtf(n);
    for(int i=0;i<4;i++)r.q[i]*=inv;
    interpolate_xyz(r.p,a->p,b->p,t);
    return r;
}
typedef struct {const LayerPose *data;float sample;unsigned count,end;} Layer;
static LayerPose sample_pose(Layer l,unsigned index){
    float at=clampf(l.sample,0.f,(float)l.end);
    unsigned n=(unsigned)floorf(at);
    const LayerPose *p=l.data+n*l.count+index;
    if(n>=l.end||at==n)return *p;
    return mix_pose(p,p+l.count,at-n);
}
static Layer nose_layer(bool close,float t){
    return (Layer){close?nostril_fall:nostril_rise,t,LENGTH(nostril_bones),close?37:36};
}
static Layer sail_layer(bool close,float t){
    if(close)return (Layer){fin_fall,t,LENGTH(fin_bones),30};
    if(t<=48.f)return (Layer){fin_rise,t,LENGTH(fin_bones),48};
    return (Layer){fin_loop,fmodf(t-48.f,150.f),LENGTH(fin_bones),150};
}
static void bone_difference(Actor *s,const View *v,unsigned bone,LayerPose src,LayerPose dst){
    // inverse(src) * dst = [Rsrc^T Rdst, Rsrc^T (pdst - psrc)].
    // Both samples include all affected parents in a common local frame.
    float ax=src.q[0],ay=src.q[1],az=src.q[2],aw=src.q[3];
    float bx=dst.q[0],by=dst.q[1],bz=dst.q[2],bw=dst.q[3];
    float x=aw*bx-ax*bw-ay*bz+az*by,y=aw*by-ay*bw-az*bx+ax*bz;
    float z=aw*bz-az*bw-ax*by+ay*bx,w=aw*bw+ax*bx+ay*by+az*bz;
    float dx=dst.p[0]-src.p[0],dy=dst.p[1]-src.p[1],dz=dst.p[2]-src.p[2];
    if(x*x+y*y+z*z<1.e-10f && dx*dx+dy*dy+dz*dz<1.e-6f)return;
    float u=2*(az*dy-ay*dz),b=2*(ax*dz-az*dx),c=2*(ay*dx-ax*dy);
    Edit e=edit_at(RM_ACTION_BONE,bone);
    e.data.bone.offset[0]=dx+aw*u+az*b-ay*c;
    e.data.bone.offset[1]=dy+aw*b+ax*c-az*u;
    e.data.bone.offset[2]=dz+aw*c+ay*u-ax*b;
    e.data.bone.rotation[0]=atan2f(2*(w*x+y*z),1-2*(x*x+y*y));
    e.data.bone.rotation[1]=asinf(clampf(2*(w*y-z*x),-1,1));
    e.data.bone.rotation[2]=atan2f(2*(w*z+x*y),1-2*(y*y+z*z));
    for(int i=0;i<3;i++)e.data.bone.scale[i]=1.f;
    if(s->track.issued<RM_ACTION_LIMIT)issue(s,v,&e);
}
static LayerPose quill_pose(unsigned frame,unsigned i){
    const int16_t *r=quill_poses[frame*LENGTH(quill_bones)+i];
    LayerPose out={0};
    float n=0;
    for(unsigned j=0;j<4;j++){out.q[j]=(float)r[j];n+=out.q[j]*out.q[j];}
    float inv=1.f/sqrtf(n);
    for(unsigned j=0;j<4;j++)out.q[j]*=inv;
    return out;
}
static void animate_quills(Actor *s,const View *v,const FormPhase *p){
    if(!p->tail_group||s->detached)return;
    const Frame *f=&v->base;
    bool folded=p->tail_group==BIT(16);
    float first=f->move==M_ANGER?20.f:f->move==M_FIRE_CHARGE?HEAT_CUE:0;
    float authored=f->sample-first;
    bool layer=(f->move==M_ANGER||f->move==M_FIRE_CHARGE||authored_fall[f->move])&&
               authored>=0.f&&authored<8.f;
    if(!folded&&!layer)return;
    float target=p->bristled?p->quill:8.f-p->quill;
    if(folded&&layer&&p->bristled!=authored_fall[f->move]&&fabsf(target-authored)<.0001f&&authored<=7.f)return;
    unsigned a=0,b=0;
    float mix=0;
    for(unsigned k=0;k<LENGTH(quill_spans);++k){
        const QuillSpan *r=quill_spans+k;
        if(r->move!=f->move||f->sample<r->start||f->sample>=r->stop)continue;
        float at=r->moving?f->sample-r->start:0;
        a=r->first+(unsigned)floorf(at);
        b=a+(r->moving&&f->sample+1<r->stop);
        mix=at-floorf(at);
        break;
    }
    for(unsigned i=0;i<LENGTH(quill_bones);i++){
        // 100/111 are weighted on the raised skin only. The other fourteen
        // are used only by the transition and can be left alone at rest.
        unsigned bone=quill_bones[i];
        if((bone==100||bone==111)==folded)continue;
        LayerPose x=quill_pose(a,i),y=quill_pose(b,i);
        LayerPose src=mix_pose(&x,&y,mix),dst=src;
        if(layer){
            unsigned index=(authored_fall[f->move]?9u:0u)+(unsigned)floorf(authored);
            x=quill_pose(index,i);
            y=authored>=7?src:quill_pose(index+1,i);
            src=mix_pose(&x,&y,authored-floorf(authored));
        }
        if(folded){
            unsigned index=(p->bristled?0u:9u)+(unsigned)floorf(target);
            x=quill_pose(index,i);
            y=target>=8?x:quill_pose(index+1,i);
            dst=mix_pose(&x,&y,target-floorf(target));
        }
        bone_difference(s,v,bone,src,dst);
    }
}
static void throat_color(Actor *s,const View *v,const FormPhase *p) {
    if(!p->heated)return;
    Edit e=edit_at(RM_ACTION_MATERIAL,THROAT);
    e.data.material.flags=RM_MATERIAL_BASE_MAP|RM_MATERIAL_LIGHT;
    bool flash=p->flash>0;
    e.data.material.source=flash?BLAZE_SOURCE:HEAT_SOURCE;
    // The texture already contains the per-pixel EM response. Animate the
    // remaining LDR light component only on the separate throat triangles.
    const HeatRGB *c=heat_rgb+(p->heat>=heat_rgb[1].frame);
    const HeatGain *g=heat_gain+(p->heat>=heat_gain[1].frame);
    float u=ease((p->heat-c[0].frame)/(c[1].frame-c[0].frame));
    float t=ease((p->heat-g[0].frame)/(g[1].frame-g[0].frame));
    float power=g[0].gain+(g[1].gain-g[0].gain)*t;
    const float base[3]={1.f,.988f,.986f};
    for(unsigned i=0;i<3;i++){
        float rgb=c[0].rgb[i]+(c[1].rgb[i]-c[0].rgb[i])*u;
        float gain=(power*rgb-heat_gain[0].gain*heat_rgb[0].rgb[i])/(20.f*255.f);
        e.data.material.light[i]=base[i]*(flash?1.f:1.f+.23f*gain);
    }
    issue(s,v,&e);
}
static void animate_parts(Actor *s,const View *v){
    const Frame *f=&v->base;
    FormPhase *p=&s->track.phase;
    throat_color(s,v,p);
    int special=authored_nose[f->move];
    if(p->nose_visible&&(special<0||f->sample<special)){
        float at=f->move==M_ANGER?f->sample-20:f->move==M_FIRE_CHARGE?f->sample-HEAT_CUE:
                 authored_fall[f->move]?f->sample:36.f;
        Layer src=nose_layer(authored_fall[f->move]!=0,at);
        Layer dst=nose_layer(p->closing,p->nose);
        for(unsigned i=0;i<LENGTH(nostril_bones);i++){
            // The transitional crest uses 15..18. The inflated surface uses
            // 24..27 and shares 17 with the base mesh.
            if((s->draw&BIT(3))?i>=4:(i<4&&nostril_bones[i]!=17))continue;
            bone_difference(s,v,nostril_bones[i],sample_pose(src,i),sample_pose(dst,i));
        }
    }
    animate_quills(s,v,p);
    if(p->fin_visible){
        const FinKey *k=fin_keys+f->move;
        bool folding=k->close>=0&&f->sample>=k->close;
        float at=folding?f->sample-k->close:k->open>=0?f->sample-k->open:48.f+f->sample;
        Layer src=sail_layer(folding,at);
        if(k->open<0&&!folding)src=(Layer){fin_loop,fmodf(f->sample,150.f),LENGTH(fin_bones),150};
        Layer dst=sail_layer(p->tucking,p->fin);
        for(unsigned i=0;i<LENGTH(fin_bones);i++){
            LayerPose pose=sample_pose(dst,i);
            if(p->fade>0)pose=mix_pose(&p->fin_from[i],&pose,ease(1.f-p->fade/6.f));
            p->fin_last[i]=pose;
            bone_difference(s,v,fin_bones[i],sample_pose(src,i),pose);
        }
    }
}
