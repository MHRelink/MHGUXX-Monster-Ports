// Translated MHW em100_{000,200}.efx particles. The projection is GU's real
// quest camera. Both the contact and the visible jet use mapped joints 123/124.
typedef struct {float u,v,w,h;} Rect;
typedef struct {uint16_t offset,count;} Flip;
typedef struct {
    int bank,sheet,limit,quantity,interval,frames,delay,fade_in,hold,fade_out,pattern,jitter;
    float fps,radius,rj,start,length,speed,sj,drag,offset,w,h,base,variation,rot,rj_angle,growth,gj,accel;
} FireEmitter;
#include "flame.inc"
static struct {
    RmSceneAtlasFnV1 atlas;
    RmSceneSubmitFnV1 submit;
    uint8_t *pixels;
    ReSceneSupport support;
    bool registered;
} fire;
static bool load_fire(void) {
    EXT_SYMBOL("camera_aspect",adjust_aspect);
    EXT_SYMBOL("camera_fovy",adjust_fov);
    EXT_SYMBOL("rm_native_scene_atlas_v1",fire.atlas);
    EXT_SYMBOL("rm_native_scene_submit_v1",fire.submit);
    if(!fire.atlas||!fire.submit)return false;
    const int half=2048*1024*4;
    fire.pixels=malloc(2*half);
    if(!fire.pixels)return false;
    for(int i=0;i<2;i++) {
        int n=0;void *raw=NULL;
        const char *name=i?"fire/atlas1.rgba":"fire/atlas0.rgba";
        int rc=host->asset_read(host,name,&raw,&n);
        if(rc||!raw||n!=half){
            if(raw)host->asset_free(raw);
            free(fire.pixels);fire.pixels=NULL;return false;
        }
        memcpy(fire.pixels+half*i,raw,n);
        host->asset_free(raw);
    }
    return true;
}
static void close_fire(void) {
    free(fire.pixels);
    memset(&fire,0,sizeof fire);
}
static bool start_fire(void) {
    if(fire.registered)return true;
    if(!fire.pixels)return false;
    RmSceneAtlasV1 atlas={sizeof atlas,1,2048,2048,2048*2048*4,fire.pixels};
    if(fire.atlas(host,&atlas))return false;
    fire.registered=true;
    free(fire.pixels);fire.pixels=NULL;
    TRACE("Anja flame atlas ready");
    return true;
}
static int flush_fx(Actor *s,bool add,ReVec point,float span) {
    if(!canvas.n)return 0;
    RmSceneBatchV1 batch={sizeof batch,1,RM_SCENE_TEXTURED_V1|(add?RM_SCENE_ADDITIVE_V1:0),
                          canvas.n,canvas.vertices};
    int rc=re_submit_scene(&fire.support,host,fire.submit,&batch,add?re_depth_span(&canvas.view,point,span):0);
    if(rc && !(s->reported&2)){report("Anja scene submission unavailable rc=%d",rc);s->reported|=2;}
    int count=rc?0:(int)canvas.n;
    canvas.n=0;
    return count;
}
static void sprite(ReVec p,unsigned sequence,float age,float w,float h,float angle,uint32_t color,float opacity) {
    if(!(opacity>.001f)||sequence>=LENGTH(flames))return;
    Flip s=flames[sequence];if(!s.count)return;
    float depth=re_dot(re_mad(p,canvas.view.eye,-1.f),canvas.view.z);
    // Avoid a flashing full-screen plane if the camera crosses the mouth.
    opacity*=re_unit((depth-canvas.view.near_z)/fmaxf(w*.65f,60.f));
    if(!(opacity>.001f))return;
    const Rect *r=flame_tiles+s.offset+(unsigned)fmaxf(age,0)%s.count;
    ReTile tile={.u=r->u,.v=r->v,.w=r->w,.h=r->h};
    uint32_t rgba=(color<<8)|(unsigned)(255.f*re_unit(opacity)+.5f);
    re_sprite(&canvas,p,w,h,angle,&tile,rgba);
}
static float uniform(uint32_t *u){return draw_rng(u,65536u)*(1.f/65536.f);}
static float integrated(float x,float factor) {
    return fabsf(factor-1.f)<1.e-5f?x:(1.f-powf(factor,x))/(1.f-factor);
}
static void jet_particles(unsigned bank,ReVec p,ReVec axis,ReVec side,ReVec up,float t,bool smoke) {
    for(unsigned e=0;e<LENGTH(jets);++e){
        const FireEmitter *a=jets+e;
        if((unsigned)a->bank!=bank||(a->sheet==9)!=smoke)continue;
        float clock=t-(float)a->delay;
        if(clock<0)continue;
        int step=a->interval?a->interval:1;
        int last=a->frames?(int)fminf((float)(a->frames-1),clock)/step:0;
        int per=a->quantity?a->quantity:1;
        int life=a->fade_in+a->hold+a->fade_out;
        for(int k=last*per+per-1,used=0;k>=0&&used<a->limit;--k,++used) {
            float age=clock-(float)(k/per*step);
            if(age>life)break;
            uint32_t seed=673993u+(e+3u)*3747u+(unsigned)(1+k)*111907u;
            float rim=(a->radius+a->rj*uniform(&seed))*sqrtf(uniform(&seed));
            float angle=uniform(&seed)*6.2831853f;
            float fwd=a->start+a->length*uniform(&seed)+a->offset;
            float travel=(a->speed+a->sj*uniform(&seed))*integrated(age,a->drag);
            float spread=rim+travel*(uniform(&seed)-.5f)*.16f;
            ReVec z=re_mad(p,axis,fminf(3020.f,fwd+travel));
            z=re_mad(re_mad(z,side,cosf(angle)*spread),up,sinf(angle)*spread);
            if(smoke)z.y+=age*3.f;
            float scale=a->base+a->variation*uniform(&seed)+(a->growth+a->gj*uniform(&seed))*integrated(age,a->accel);
            float rot=(a->rot+uniform(&seed)*a->rj_angle)*.0174532925f;
            float uv=(float)a->pattern+uniform(&seed)*(float)a->jitter+a->fps*age;
            float fade=a->fade_in?re_unit((age+1.f)/a->fade_in):1.f;
            if(a->fade_out)fade*=re_unit((life-age)/a->fade_out);
            sprite(z,a->sheet,uv,a->w*scale,a->h*scale,rot,smoke?0x956759:0x78300e,fade*(smoke?.21f:.053f));
        }
    }
}
static void core(ReVec p,ReVec axis,float t,float opacity) {
    for(unsigned i=0;i<22;++i) {
        float u=((float)i+.5f)/22.f;
        ReVec pt=re_mad(p,axis,3000.f*u);
        float x=t*1.32f+(float)i*2.1f;
        float size=(237.f+585.f*u)*(1.f+.09f*sinf(x));
        sprite(pt,i%2,6+fmodf(x,24),size,size,x*.14f,0x772604,opacity*(.57f-u*.24f));
    }
}
static void burst(ReVec p,float t,float radius,float alpha) {
    for(int i=0;i<13;++i){
        float a=(float)i*2.4f;
        float r=radius*(.15f+.6f*(float)i/13.f)*re_unit((t+1.f)/12.f);
        ReVec o=re_mad(re_mad(p,canvas.view.x,cosf(a)*r),canvas.view.y,sinf(a)*r*.88f);
        o.y+=t*2;
        float w=radius*(.8f+.34f*sinf(a)+.37f*re_unit(t/12.f));
        sprite(o,i%2?4:7,t*1.21f+(float)i,w,w,a,0x97330b,alpha*.50f);
    }
}
static void fire_keys(Actor *s,const View *v) {
    const Frame *f=&v->base;
    if(!camera_ready||(v->joint_mask&3)!=3||SLAIN(f))return;
    Index keys=shells[f->move];
    if(!s->charged&&!keys.count&&f->move!=M_FIRE_CHARGE&&f->move!=M_DAMAGE_NOSE)return;
    if(!start_fire())return;
    ReVec from=vec3(v->joint[0]),to=vec3(v->joint[1]);
    ReVec axis=re_mad(to,from,-1);
    float length=sqrtf(re_dot(axis,axis));
    if(!(length>500 && length<8500)||!re_normalize(&axis))return;
    ReVec side=re_cross(axis,re_vec(0,1,0));if(!re_normalize(&side))return;
    ReVec up=re_cross(side,axis);
    // Imported bosses inherit GU's per-quest size roll. Scale the complete
    // jet to its live, joint-space contact endpoints.
    float size=length/3000.f;
    ReVec ray=re_mul(axis,size);
    unsigned count=0;
    if(s->charged||(f->move==M_FIRE_CHARGE && f->sample>=15)) {
        ReVec jaw=re_mad(from,axis,-58.f);
        float pulse=.61f+.14f*sinf(s->age*.21f);
        sprite(jaw,6,fmodf(s->age*.82f,22.f),205,191,.26f,0x982c07,pulse);
        sprite(from,0,8+fmodf(s->age*.86f,24.f),123,136,-.65f,0xaf400b,.65f);
    }
    if(f->move==M_DAMAGE_NOSE && f->sample<32)burst(from,f->sample,360,re_unit(1-f->sample/32));
    for(unsigned j=keys.first;j<(unsigned)keys.first+keys.count;++j) {
        const EffectKey *k=effect_keys+j;
        float age=f->sample-k->frame;
        float life=(float)(k->end-k->frame);
        unsigned shell=k->shell;
        if(age< -4 || age>life+26||(shell==6&&!s->charged))continue;
        if(shell==7||shell==8||shell==11) {
            unsigned id=shell==11?200:0;
            float opacity=re_unit((age+4.f)*.25f)*re_unit(1.f-(age-life)/12.f);
            count+=flush_fx(s,true,from,12.f);
            jet_particles(id,from,ray,side,up,age+4.f,true);
            count+=flush_fx(s,false,from,0.f);
            if(age>=-3.f)core(from,ray,age+3.f,opacity);
            count+=flush_fx(s,false,from,0.f);
            jet_particles(id,from,ray,side,up,age+4.f,false);
        }else if(shell==17 && age>=0){
            count+=flush_fx(s,true,from,18.f);
            burst(to,age,800.f*size,re_unit(1.f-(age-life)/19.f));
            count+=flush_fx(s,false,to,0.f);
        }else if(shell==6 && age>=0){
            burst(from,age,201.f,re_unit(1.f-(age-life)/11.f));
        }else if(shell==10 && age>=0){
            sprite(from,6,age*.8f,310.f,283.f,0.f,0x863309,re_unit(1-age/32));
        }
        if(crossed(s,f,k->frame)) {
            TRACE("Anja camera eye=%.0f,%.0f,%.0f dir=%.3f,%.3f,%.3f sy=%.3f",
                  canvas.view.eye.x,canvas.view.eye.y,canvas.view.eye.z,canvas.view.z.x,canvas.view.z.y,
                  canvas.view.z.z,canvas.view.sy);
            TRACE("Anja shell=%u move=%u at=%.1f mouth=%.0f,%.0f,%.0f end=%.0f,%.0f,%.0f len=%.0f",
                  shell,f->move,f->sample,from.x,from.y,from.z,to.x,to.y,to.z,length);
        }
    }
    count+=flush_fx(s,true,from,18.f);
    if(count && !(s->reported&4)){
        s->reported|=4;
        TRACE("Anja scene accepted %u vertices",count);
    }
}
