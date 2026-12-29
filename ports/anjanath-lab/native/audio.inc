#include "mod_native_pcm.h"
typedef struct {uint32_t page,first,count;} SampleRef;
typedef struct {
    uint16_t start,count,clip,mode,avoid,profile;
    float db,db0,db1,pitch,cents0,cents1,delay;
    float lp,hp,near_send;
    uint16_t far_send,step;
} SoundNode;
typedef struct {uint32_t child,weight;} AudioEdge;
typedef struct {uint16_t req,node;int16_t bone;uint16_t contact;} Request;
typedef struct {uint16_t req,stop,node;float along,seconds;} JetRoute;
typedef struct { float x,y; uint16_t shape; } AirPoint;
typedef struct { uint16_t first,count; } Control;
typedef struct {
    uint16_t vol,nvol,spr,nspr,focus,nfocus,lp,nlp,hp,nhp;
    float inside,outside,db,cone_lp,cone_hp;
} Profile;
#include "banks.inc"
#include "mixer.inc"
#include "spatial.inc"
static RmNativePcmV1 pcm;
static int sound_joint(const Actor *s,int bone);
#include "voices.inc"
static uint16_t last_variant[MAX_ACTORS][LENGTH(sound_nodes)];

static bool load_audio(void) {
    EXT_SYMBOL("rm_native_pcm_v1",pcm);
    if(!pcm)return false;
    for(unsigned i=0;i<LENGTH(page_sizes);++i) {
        char path[64];void *raw=NULL;int len=0;
        snprintf(path,sizeof path,"audio/%02u.pcm",i);
        if(host->asset_read(host,path,&raw,&len))return false;
        const RmPcmV1 c={.size=sizeof c,.op=RM_PCM_STORE,.page=i,.count=(uint32_t)len/2,.samples=raw};
        bool ok=raw&&len>0&&(uint32_t)len==page_sizes[i]&&!pcm(host,&c);
        host->asset_free(raw);
        if(!ok)return false;
    }
    memset(last_variant,0,sizeof last_variant);
    clear_playing(0);spatial_available=mix_available=-1;
    report("Anja audio: %u requests, %u source clips at 48 kHz",
           (unsigned)LENGTH(sound_requests),(unsigned)LENGTH(clips_pcm));
    return true;
}
static void stop_actor(uint32_t instance) {
    if(!pcm)return;
    RmPcmV1 c={.size=sizeof c,.op=RM_PCM_STOP,.actor=instance};
    pcm(host,&c);
    clear_playing(instance);
    Actor *s=find_actor(instance,false);
    if(s) {
        memset(last_variant[s-actors],0,sizeof last_variant[0]);
        s->mix_state=0;
    }
}
static void close_audio(void) {clear_playing(0);spatial_available=mix_available=-1;pcm=NULL;observe_monster=NULL;}
static float variation(Actor *s,float lo,float hi) {
    return lo==hi?lo:lo+(hi-lo)*(float)draw_rng(&s->sound_seed,65536)/65535.f;
}
typedef struct {
    float db,cents,delay,step,timeline_gain;
    Listener listener;
    Emitter pose;
    ReVec shift;
    unsigned request,until;
    int bone;
    bool fixed,sustain;
    const JetRoute *jet;
} SourceGain;
static unsigned play_node(Actor *s,unsigned id,SourceGain g,unsigned depth) {
    if(depth>20||id>=LENGTH(sound_nodes))return 0;
    const SoundNode *n=sound_nodes+id;
    if(g.jet && id==g.jet->node)g.sustain=true;
    g.db+=n->db+variation(s,n->db0,n->db1);
    g.cents+=n->pitch+variation(s,n->cents0,n->cents1);
    g.delay+=n->delay;
    if(!n->count) {
        const SampleRef *r=clips_pcm+n->clip;
        float gain=.54f*powf(10.f,g.db*.05f)*g.timeline_gain;
        if(n->step) {
            // Only the selected ground layer is controlled by em_fs_variation_move.
            // Preserve the independently pitched body and claw sounds.
            gain*=1.f+control(rtpc_step_gain,g.step);
            g.cents+=control(rtpc_step_tune,g.step);
            TRACE("Anja foot req=%u strength=%.3f pitch=%.2f gain=%.4f",g.request,g.step,g.cents,gain);
        }
        gain=clampf(gain,0.f,1.9f);
        Stereo mix=route_mix(n,g.listener,s->mix_state==1);
        float rate=clampf(48000.f*exp2f(g.cents/1200.f),4000.f,192000.f);
        RmPcmV1 c={.size=sizeof c,.op=RM_PCM_PLAY,.actor=s->id,.tag=g.request,
                   .page=r->page,.first=r->first,.count=r->count,.rate=(uint32_t)(rate+.5f),
                   .left=gain*mix.left,.right=gain*mix.right,.delay=g.delay};
        TRACE("Anja voice req=%u bone=%d id=%u profile=%u dist=%.1f pan=%.3f angle=%.1f rate=%u lr=%.5f,%.5f delay=%.3f",
              g.request,g.bone,n->clip,n->profile,g.listener.distance,g.listener.pan,g.listener.angle,
              c.rate,c.left,c.right,c.delay);
        Playing voice={.actor=s->id,.request=g.request,.bone=g.bone,.profile=n->profile,
                       .node=id,.level=gain,.pose=g.pose,.shift=g.shift,.bus=s->mix_state==1,
                       .fixed=g.fixed||(g.jet&&!g.sustain),.jet=g.sustain?g.jet:NULL,
                       .until=g.until,.fade=1.f};
        int rc=submit_voice(&c,&voice,mix);
        if(rc<0 && !(s->reported&1)){s->reported|=1;report("Anja mixer rejected request %u",g.request);}
        return rc==0;
    }
    const AudioEdge *e=sound_edges+n->start;
    if(n->mode) {
        uint16_t *last=&last_variant[s-actors][id];
        unsigned i=*last%n->count;
        if(n->mode==1) {
            unsigned avoid=n->avoid && n->count>1?*last:0;
            uint32_t total=0;
            for(unsigned j=0;j<n->count;++j)if(j+1!=avoid)total+=e[j].weight;
            uint32_t pick=draw_rng(&s->sound_seed,total);
            for(unsigned j=0;j<n->count;++j) {
                if(j+1==avoid)continue;
                if(pick<e[j].weight){i=j;break;}
                pick-=e[j].weight;
            }
        }
        *last=(uint16_t)(i+1);
        return play_node(s,e[i].child,g,depth+1);
    }
    unsigned count=0;
    for(unsigned i=0;i<n->count;++i)count+=play_node(s,e[i].child,g,depth+1);
    return count;
}
static int sound_joint(const Actor *s,int bone) {
    _Static_assert(LENGTH(sound_anchors)==LENGTH(s->view.joint),"joint mapping");
    for(int i=0;i<(int)LENGTH(sound_anchors);++i)
        if(bone==sound_anchors[i])return s->detached && bone==143 ? 2:i;
    return -1;
}
static float step_value(const SoundKey *k) {
    return !k||k->step_milli<0?step_default:k->step_milli*.001f;
}
static float timeline_gain(const SoundKey *k) {
    return !k||!k->volume_milli?base_gain:1.f+control(rtpc_timeline_volume,k->volume_milli*.001f);
}
static unsigned play_at(Actor *s,const View *v,unsigned req,int bone,const SoundKey *k) {
    ReVec shift=k?re_vec(k->x,k->y,k->z):re_vec(0,0,0);
    unsigned until=k&&!k->height?k->stop:0;
    unsigned lo=0,hi=LENGTH(sound_requests);
    while(lo<hi) {
        unsigned mid=(lo+hi)/2;
        if(sound_requests[mid].req<req)lo=mid+1;else hi=mid;
    }
    if(lo>=LENGTH(sound_requests)||sound_requests[lo].req!=req)return 0;
    const Request *r=sound_requests+lo;
    if(bone<0)bone=r->bone;
    int j=sound_joint(s,bone);
    if(bone==143 && s->detached)shift=re_vec(0,0,0);
    const JetRoute *jet=NULL;
    if(until)for(unsigned i=0;i<LENGTH(jet_routes);i++)
        if(jet_routes[i].req==req){jet=jet_routes+i;break;}
    Emitter pose=voice_pose(v,j,bone,shift,jet);
    SourceGain g={.step=step_value(k),.timeline_gain=timeline_gain(k),
                  .listener=locate(s,v,pose),.pose=pose,.shift=shift,.request=req,.bone=bone,
                  .jet=jet,.until=until,
                  .fixed=r->contact || req==7301 || req==7304 || req==7201};
    return play_node(s,r->node,g,0);
}
static unsigned play_request(Actor *s,const View *v,unsigned req,int bone) {
    return play_at(s,v,req,bone,NULL);
}
static bool sound_due(const Actor *s,const Frame *f,const SoundKey *k) {
    const Frame *old=&s->view.base;
    float tail=(k->stop&&!k->height)?0.f:4.f+clampf(fmaxf(old->delta,f->delta),1.f,4.f);
    if(s->audio_clock)
        return rm_monster_cue_v1(f,&s->audio_view,k->frame,tail)!=RM_CUE_NONE;
    // Unextended V2 has no end reason. Respect the baked exclusive end
    // and never carry a held END across samples, a seek or a change of area.
    unsigned limit=legacy_limit[k->move];
    if(f->flags&(RM_MONSTER_AREA_CHANGED|RM_MONSTER_SUSPEND|RM_MONSTER_RETIRED)||
       k->frame>=k->end||(limit&&k->frame>=limit))return false;
    if(f->flags&RM_MONSTER_SEEK)return k->frame==f->sample;
    if(s->ticks&&(old->move!=f->move||old->clip!=f->clip))return k->frame<=f->sample;
    if(!ENTRY(f)&&s->ticks&&DECIDE(old))return false;
    if(crossed(s,f,k->frame))return true;
    // GU may report motion_ended before the last sample (e.g. em100
    // 2.44 ends at 178.87/183, leaving request 1215 at 180). Flush only
    // the short unplayed end of the same motion. No future jet starts,
    // interruptions, seeks, area changes or arbitrary animation jumps.
    if(!DECIDE(f)||ENTRY(f)||!s->ticks||limit||
       f->flags&RM_MONSTER_DAMAGE||HURT(f)!=HURT(old)||!tail||f->sample<s->prev||
       k->frame<=f->sample||k->frame<=s->prev)return false;
    return (float)k->end-1.f-f->sample<=tail;
}
static void sound_keys(Actor *s,const View *v) {
    sample_audio_view(s,v);
    update_voices(s,v);
    const Frame *f=&v->base;
#ifdef ANJA_DEBUG
    if(audit_pcm)TRACE("SAMPLE %u %u %u %.2f %.2f %u %.1f %.1f %.1f %.1f %.1f %.1f %.1f %.1f",
        s->ticks,f->move,f->flags,f->sample,f->delta,v->joint_mask,
        f->position[1],v->joint[5][1],v->joint[8][1],v->joint[9][1],v->joint[10][1],v->joint[11][1],v->joint[14][1],f->distance);
#endif
    if(ENTRY(f)||(f->flags&RM_MONSTER_SEEK)||
       (!s->audio_clock&&s->ticks&&(s->view.base.move!=f->move||s->view.base.clip!=f->clip))||
       (s->audio_clock&&(s->audio_view.flags&RM_OBS_POSE_ENTRY)))s->sounded=0;
    if(s->ticks && !(f->flags&RM_MONSTER_AREA_CHANGED)) {
        static const unsigned parts[]={0,4,5};
        static const int sites[]={3,14,18};
        for(unsigned i=0;i<LENGTH(parts);i++) {
            unsigned part=parts[i];
            if(v->breaks[part]<=s->view.breaks[part])continue;
            unsigned voices=play_request(s,v,break_requests[i],sites[i]);
            TRACE("Anja break sound part=%u req=%u voices=%u",part,break_requests[i],voices);
            (void)voices;
        }
    }
    Index p=sounds[f->move];
    for(unsigned i=p.first;i<(unsigned)p.first+p.count;i++) {
        const SoundKey *k=audio_keys+i;
        uint64_t bit=UINT64_C(1)<<(i-p.first);
        // WCOL contacts are baked from the original pose inside their own
        // windows. A blended GU joint can stay above the source threshold
        // for the entire leap landing. Follow its position, not its height.
        if((s->sounded&bit)||!sound_due(s,f,k))continue;
        if((f->flags&RM_MONSTER_SEEK)&&k->frame<f->sample)continue;
        // Only explicit impact sites disappear on sever. This includes
        // the distal 7304 in a paired 142+143 EPVSP burst. The proximal
        // event and action sounds using WWEV's default joint still play.
        if(k->bone==143 && s->detached)continue;
        unsigned until=k->height?0:k->stop;
        if(until && f->sample>=until)continue;
        s->sounded|=bit;
        unsigned voices=play_at(s,v,k->req,k->bone,k);
        TRACE("Anja audio move=%u at=%u req=%u voices=%u sample=%.1f bone=%d",f->move,k->frame,k->req,voices,f->sample,k->bone);
        (void)voices;
    }
}
