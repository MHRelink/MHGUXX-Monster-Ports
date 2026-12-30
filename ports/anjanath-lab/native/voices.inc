// Optional moving voices on the paired host. The game thread owns these
// handles. No game pointers are retained, no callbacks from the mixer.
typedef struct {
    uint32_t actor,request,ticks,node;
    int bone,profile;
    float level;
    bool fixed,bus;
    Emitter pose;
    ReVec shift;
    const JetRoute *jet;
    unsigned until;
    float fade;
} Playing;
static Playing playing[96];
static int spatial_available=-1,mix_available=-1;
static Emitter voice_pose(const View *v,int j,int bone,ReVec shift,const JetRoute *jet) {
    Emitter p=emitter_pose(v,j,bone,shift);
    if(jet && (v->joint_mask&3)==3)p.origin=re_mad(p.origin,p.axis,jet->along);
    return p;
}
#ifdef ANJA_DEBUG
static bool audit_pcm;
static uint32_t audit_tick;
static void audit_command(const RmPcmMixedV1 *cmd) {
    if(!audit_pcm)return;
    const RmPcmSpatialV1 *c=&cmd->sp;
    const RmPcmV1 *q=&c->base;
    TRACE("Anja pcm %u %u %u %u %u %u %u %u %.7f %.7f %.4f %.3f %.3f %.7f %.7f",
          audit_tick,q->op,q->actor,q->tag,q->page,q->first,q->count,q->rate,
          q->left,q->right,q->delay,c->lowpass_hz,c->highpass_hz,cmd->send[0],cmd->send[1]);
}
#else
#define audit_command(c) ((void)0)
#endif

static void clear_playing(uint32_t actor) {
    for(unsigned i=0;i<LENGTH(playing);++i)
        if(!actor || playing[i].actor==actor)playing[i].actor=0;
}
static void spatial_parameters(RmPcmMixedV1 *cmd,Stereo mix,const Playing *p) {
    RmPcmSpatialV1 *op=&cmd->sp;
    op->base.size=p->bus?sizeof *cmd:sizeof *op;
    float level=p->level*p->fade;
    op->base.left=clampf(mix.left*level,0.f,4.f);
    op->base.right=clampf(mix.right*level,0.f,4.f);
    for(int j=0;j<2;j++)cmd->send[j]=p->bus?clampf(mix.send[j]*level,0.f,4.f):0.f;
    // Wwise bank parameters use the 0..100 filter controls. Map them onto
    // a logarithmic frequency range for Relink's continuous mono filters.
    op->lowpass_hz=mix.lp>.001f?20000.f*exp2f(-.09965784f*mix.lp):0.f;
    op->highpass_hz=mix.hp>.001f?20.f*exp2f(.09965784f*mix.hp):0.f;
}
static int submit_voice(RmPcmV1 *c,const Playing *voice,Stereo mix) {
    if(spatial_available<=0)return c->left>0.f||c->right>0.f?pcm(host,c):1;
    for(unsigned i=0;i<LENGTH(playing);++i) {
        if(playing[i].actor)continue;
        RmPcmMixedV1 op={.sp.base=*c};
        op.sp.base.op=voice->bus?RM_PCM_PLAY_MIX:RM_PCM_PLAY_SPATIAL;
        op.sp.base.tag=0x80000000u|i;
        spatial_parameters(&op,mix,voice);
        int rc=pcm(host,&op.sp.base);
        if(!rc){playing[i]=*voice;audit_command(&op);}
        return rc;
    }
    return -1;
}
static void update_voices(Actor *s,const View *v) {
    // The initialization callback is only allowed to STORE pages. Probe
    // once after activation, before dispatching the first cue.
#ifdef ANJA_DEBUG
    audit_tick=s->ticks;
    if(spatial_available<0)audit_pcm=getenv("ANJA_PCM_AUDIT")!=NULL;
#endif
    if(spatial_available<0) {
        RmPcmV1 q={.size=sizeof q,.op=RM_PCM_QUERY_SPATIAL};
        spatial_available=pcm(host,&q)==0;
        q.op=RM_PCM_QUERY_MIX;
        mix_available=spatial_available && pcm(host,&q)==0;
        report("Anja PCM spatial=%d mix=%d: %zu bank profiles",spatial_available,mix_available,LENGTH(sound_profiles));
    }
    if(!spatial_available)return;
    if(mix_available && !s->mix_state) {
        RmPcmMixConfigV1 setup=mixer_config;
        setup.base.actor=s->id;
        s->mix_state=pcm(host,&setup.base)==0?1:2;
        report("Anja PCM actor bus=%d",s->mix_state==1);
    }
    for(unsigned i=0;i<LENGTH(playing);++i) {
        Playing *p=playing+i;
        if(p->actor!=s->id)continue;
        if(p->jet) {
            const Frame *f=&v->base;
            if(!p->fixed && (f->sample>=p->until || ENTRY(f) ||
                    (f->flags&(RM_MONSTER_SEEK|RM_MONSTER_AREA_CHANGED)) || f->move!=s->view.base.move)) {
                // Freeze the last active outlet. A stagger can change the
                // head pose abruptly, while the old jet is still decaying.
                p->fixed=true;
                TRACE("Anja jet release req=%u stop=%u frame=%.1f fade=%.3f",
                      p->request,p->jet->stop,f->sample,p->jet->seconds);
            }
            if(p->fixed) {
                p->fade=fmaxf(0.f,p->fade-f->delta/(60.f*p->jet->seconds));
                if(p->fade<=0.f) {
                    RmPcmMixedV1 stop={.sp.base={.size=sizeof(RmPcmV1),.op=RM_PCM_STOP,
                                                .actor=p->actor,.tag=0x80000000u|i}};
                    if(!pcm(host,&stop.sp.base))audit_command(&stop);
                    p->actor=0;
                    continue;
                }
            }
        }
        if(!p->fixed)p->pose=voice_pose(v,sound_joint(s,p->bone),p->bone,p->shift,p->jet);
        Listener l=locate(s,v,p->pose);
        Stereo m=route_mix(sound_nodes+p->node,l,p->bus);
        RmPcmMixedV1 op={.sp.base={.op=p->bus?RM_PCM_UPDATE_MIX:RM_PCM_UPDATE_SPATIAL,
                                   .actor=p->actor,.tag=0x80000000u|i}};
        spatial_parameters(&op,m,p);
        int rc=pcm(host,&op.sp.base);
        if(!rc)audit_command(&op);
        if(rc!=0) {
            p->actor=0;
            if(rc<0 && !(s->reported&8)){s->reported|=8;report("Anja invalid spatial update");}
            continue;
        }
#ifdef ANJA_DEBUG
        p->ticks++;
        if(p->ticks==1 || !(p->ticks%30))
            TRACE("Anja follow req=%u live=%u bone=%d fixed=%u tick=%u dist=%.1f pan=%.3f lr=%.5f,%.5f filter=%.0f,%.0f",
                  p->request,i,p->bone,p->fixed,p->ticks,l.distance,l.pan,op.sp.base.left,op.sp.base.right,
                  op.sp.lowpass_hz,op.sp.highpass_hz);
#endif
    }
}
