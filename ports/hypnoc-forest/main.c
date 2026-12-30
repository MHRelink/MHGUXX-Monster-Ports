#include "mod_native.h"
#include "mod_native_monster.h"
#include "mod_native_pcm.h"
#include "rmod_wasm.h"
#include "hunt.h"

#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
#define DEG (360.f / 65536.f)
static RmMonsterExchangeV2 exchange;
static RmMonsterPoseV1 pose = {.size=sizeof pose, .version=1};
static int16_t pcm[SAMPLES+1];
static int voiced;

typedef struct {
    uint32_t instance, rng, anger, active, hits, n, pending, followed;
    float angle, height, traveled, reach, vy;
    uint8_t type[4];
    RmSceneVertexV1 mist[4*12];
} Bird;
static Bird birds[8];

RM_EXPORT("rmod_init") int init(void) {
    unsigned count = SAMPLES;
    RmPcmV1 page = {.size=sizeof page, .op=RM_PCM_STORE, .count=count, .samples=pcm};
    if (count*2+2 != sizeof pcm || rm_asset_read(RM_STR("voice.pcm"),pcm,sizeof pcm) != (int)(count*2)) return 1;
    voiced = !rm_pcm_v1(&page);
    if (!voiced) rm_log(1,RM_STR("voice bank unavailable"));
    if (rm_event_add(RM_STR("host.frame"),0,RM_STR("draw_mist")) < 1) return 2;
    return rm_register_monsters_v2(RM_STR(content), &exchange);
}

static unsigned form(uint32_t species) {
    return species==174 ? 0u : species==430 ? 1u : species==686 ? 2u : 3u;
}

static void voice(const RmMonsterFrameV1 *f, int clip) {
    if (!voiced) return;
    RmPcmV1 v = {.size=sizeof v, .op=RM_PCM_STOP, .actor=f->instance};
    if (clip >= 0) {
        v.op=RM_PCM_PLAY;
        unsigned k=form(f->species);
        v.first=sounds[k][clip][0]; v.count=sounds[k][clip][1]; v.rate=48000;
        v.left=v.right=0.62f/(1.f+f->distance/3500.f);
    }
    if (rm_pcm_v1(&v) < 0) rm_log(1,RM_STR("voice command declined"));
}

// Fold degrees into the first quadrant; wasm32 has no native sine instruction.
static float sine(float d) {
    d -= 360.f*__builtin_floorf((d+180.f)/360.f);
    if (d>90) d=180-d;
    if (d<-90) d=-180-d;
    float x=d*0.01745329252f, u=x*x;
    return x*(1-u*(1/6.f-u*(1/120.f-u*(1/5040.f-u/362880.f))));
}
static float dot(const float a[3], const float b[3]) {
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
}
static void cross(float out[3], const float a[3], const float b[3]) {
    for (int i=0;i<3;i++) out[i]=a[(i+1)%3]*b[(i+2)%3]-a[(i+2)%3]*b[(i+1)%3];
}
static int unit(float v[3]) {
    float length=__builtin_sqrtf(dot(v,v));
    if (!(length>0.0001f)) return 0;
    for (int i=0;i<3;i++) v[i]/=length;
    return 1;
}
static void mist(Bird *b, const float pos[3], unsigned type) {
    if (!(pose.flags & RM_POSE_CAMERA_V1) || pose.aspect<=0 || pose.fov<=0 || pose.fov>=180) return;
    float dir[3], r[3], u[3], rel[3];
    for (int i=0;i<3;i++) {dir[i]=pose.target[i]-pose.eye[i]; rel[i]=pos[i]-pose.eye[i];}
    cross(r,dir,pose.up);
    if (!unit(dir) || !unit(r)) return;
    cross(u,r,dir);
    float w=dot(dir,rel), near=pose.near_z, far=pose.far_z;
    if (!(w>near && w<far)) return;
    float zoom=sine(90-pose.fov*.5f)/sine(pose.fov*.5f);
    float x=dot(r,rel), y=dot(u,rel), z=(w-near)*far/(far-near);
    static const int8_t corner[6][2]={{-1,1},{1,1},{-1,-1},{-1,-1},{1,1},{1,-1}};
    for (int j=0;j<2;j++) for (int k=0;k<6;k++) {
        float dx=corner[k][0],dy=corner[k][1],r=radius[type]*(j?.53f:1.18f);
        b->mist[b->n++]=(RmSceneVertexV1){
            {(x+r*dx)*zoom/pose.aspect,(y+r*dy)*zoom,z,w},{dx,dy},j?0xb9faffddu:0xa78bffa0u};
    }
}
RM_EXPORT("draw_mist") void draw(int kind) {
    if (kind!=1) return;
    for (int i=0;i<8;i++) {
        Bird *b=&birds[i];
        if (b->n) rm_scene_submit_v1(RM_SCENE_ADDITIVE_V1|RM_SCENE_RADIAL_V1,b->mist,b->n,0);
        b->n=0;
    }
}

// PC field types 41/42/43: impact, attached breath, and a large ground cloud.
static void cloud(Bird *b, const RmMonsterFrameV1 *f, unsigned i, unsigned k, const float origin[3]) {
    RmMonsterActionV1 a={.size=sizeof a,.version=1,.slot=i,.kind=RM_ACTION_LAUNCH,
        .data.attack={.row=FIELD_ROW+k,.radius=radius[2+k],.frames=duration[k],.flags=RM_ACTION_PIERCE}};
    if (k==1) {
        a.kind=RM_ACTION_ATTACK;
        a.data.attack.flags=RM_ACTION_JOINT;
        a.data.attack.joint=34;
    } else {
        // A stationary launch keeps a single GU contact serial across animation changes.
        float *p=a.data.attack.start;
        for (int j=0;j<3;j++) p[j]=origin[j];
        if (k==2) {
            // shortcut: keep the initial midpoint fixed after impact; GU launches cannot be reshaped.
            RmMonsterTraceV1 ray={.size=sizeof ray,.version=1};
            RmMonsterTraceResultV1 floor={.size=sizeof floor,.version=1};
            for (int j=0;j<3;j+=2) p[j]=ray.start[j]=ray.end[j]=(p[j]+f->position[j])*midpoint;
            ray.start[1]=p[1]+800; ray.end[1]=p[1]-1000;
            if (!rm_monster_trace_v1(&ray,&floor) && (floor.flags&RM_TRACE_HIT)) p[1]=floor.position[1];
        }
    }
    if (rm_monster_action_v1(&a)) {rm_log(1,RM_STR("sleep cloud not queued"));return;}
    b->active|=1u<<i;
    b->type[i]=2+k;
    if (k==1) voice(f,1);
}

static void breath(Bird *b, const RmMonsterViewV2 *v) {
    const RmMonsterFrameV1 *f=&v->base;
    uint32_t shoot=f->markers & 15u;
    if (!(b->active|shoot)) return;
    int posed=!rm_monster_pose_v1(&pose);
    const float (*mouth)[3]=posed?rm_monster_pose_joint(&pose,0):NULL;
    for (unsigned i=0;i<4;i++) {
        unsigned bit=1u<<i;
        if (!((b->active|shoot)&bit)) continue;
        RmMonsterActionStateV1 s={.size=sizeof s,.version=1};
        if (rm_monster_action_state_v1(i,&s)) continue;
        if (s.status==RM_ACTION_ACTIVE) {
            if (posed) mist(b,s.end,b->type[i]);
            continue;
        }
        if (b->active&bit) {
            b->active&=~bit;
            if (s.status==RM_ACTION_HIT) rm_log(0,RM_STR("sleep shot: GU contact"));
            if (s.status==RM_ACTION_REJECTED) rm_log(1,RM_STR("sleep shot rejected"));
            if (s.status==RM_ACTION_TERRAIN && b->type[i]<2 && !(f->flags&RM_MONSTER_REACTION)) {
                cloud(b,f,i,2*b->type[i],s.end);
                continue;
            }
        }
        if (!(shoot&bit) || (f->flags&RM_MONSTER_REACTION)) continue;
        if (i==3) {cloud(b,f,i,1,NULL);continue;}
        if (!mouth && !(v->joint_mask&1)) continue;
        const int *shot=NULL;
        for (unsigned k=0;k<COUNT(rounds);k++) {
            if ((unsigned)rounds[k][0]==f->move && (unsigned)rounds[k][1]==i) shot=rounds[k];
        }
        if (!shot) continue;
        float yaw=f->yaw+shot[3]*DEG, pitch=shot[4]*DEG;
        if (f->move==108) {
            unsigned j=0;
            while (j+1<COUNT(aim) && (unsigned)f->distance>(unsigned)aim[j][0]) j++;
            pitch=aim[j][1];
        }
        float speed=30*sine(90-pitch);
        RmMonsterActionV1 a={.size=sizeof a,.version=1,.kind=RM_ACTION_LAUNCH,.slot=i,
            .data.attack={.row=SHOT_ROW+shot[2],.velocity={speed*sine(yaw),-30*sine(pitch),speed*sine(90-yaw)},
                          .radius=radius[shot[2]],.frames=98,.gravity=-.75f}};
        for (int j=0;j<3;j++) a.data.attack.start[j]=mouth?mouth[3][j]+100*mouth[2][j]:v->joint[0][j];
        if (!rm_monster_action_v1(&a)) {
            b->active|=bit;
            b->type[i]=shot[2];
            if (posed) mist(b,a.data.attack.start,b->type[i]);
            voice(f,1);
        } else rm_log(1,RM_STR("sleep shot not queued"));
    }
}

static float clamp(float x, float cap) {
    return x>cap ? cap : x < -cap ? -cap : x;
}

// Interpolate PC height and forward displacement; GU owns contact and the per-tick travel cap.
static void flight(Bird *b,const RmMonsterFrameV1 *f,RmMonsterControlV2 *o) {
    const float (*values)[3];
    unsigned last;
    if (f->move==18) {values=path18; last=COUNT(path18)-1;}
    else if (f->move==40) {values=path40; last=COUNT(path40)-1;}
    else if (f->move==52) {values=path52; last=COUNT(path52)-1;}
    else return;
    if (f->flags&RM_MONSTER_ENTRY) {
        b->height=b->traveled=b->vy=0;
        b->reach=f->distance;
    }
    float t=f->sample;
    if (f->delta<=0 || t<=values[1][0]) return;
    unsigned i=2;
    while (i<last && t>values[i][0]) i++;
    const float *a=values[i-1], *d=values[i];
    float k=clamp((t-a[0])/(d[0]-a[0]),1);
    float h=a[1]+k*(d[1]-a[1]), z=a[2]+k*(d[2]-a[2]);
    if (f->move==18) {
        // AIR_STEP resets to the floor on clip entry. Full flight survives into 11's landing.
        float vy=clamp((h-b->height)/f->delta,95);
        RmMonsterActionV1 lift={.size=sizeof lift,.version=1,.kind=RM_ACTION_FLIGHT,
            .data.flight={.mode=vy>0?RM_FLIGHT_TAKEOFF:RM_FLIGHT_MOVE,.velocity={0,vy,0}}};
        if (!rm_monster_action_v1(&lift)) b->height+=vy*f->delta;
        return;
    }
    if (f->move==40) {
        if (b->traveled>=b->reach) {
            b->vy+=dive_gravity*f->delta;
            h=b->height+b->vy*f->delta;
        } else b->vy=(d[1]-a[1])/(d[0]-a[0]);
        // shortcut: finish an out-of-range dive within the GU clip's last ten frames.
        if (t>path40[last][0]) h=path40[last][1]*(1-(t-path40[last][0])/9);
    }
    float dz=clamp(z-b->traveled,95*f->delta);
    if (dz!=0) {
        o->flags|=RM_CONTROL_TRAVEL;
        o->travel_x=dz*sine(f->yaw); o->travel_z=dz*sine(90-f->yaw);
        b->traveled+=dz;
    }
    float dy=clamp(h-b->height,190.f*f->delta);
    RmMonsterActionV1 jump={.size=sizeof jump,.version=1,.kind=RM_ACTION_AIR_STEP,
        .data.air={.dy=dy,.probe=h<=0?4:-1}};
    if (!rm_monster_action_v1(&jump)) b->height+=dy;
}

// em082 group 3:37. Commit to the target at lift-off, then leave terrain
// and contact checks to GU. Fit the ascent to 120 and use 121 for descent.
static void silver_leap(Bird *b, const RmMonsterFrameV1 *f) {
    if (f->flags&RM_MONSTER_ENTRY) {
        b->height=b->traveled=0;
        b->reach=-1;
    }
    if (f->sample<lift_at || !(f->delta>0)) return;
    if (b->reach<0) {
        b->reach=(f->flags&RM_MONSTER_TARGET) ? clamp(f->distance,leap_limit) : 0;
        b->angle=f->yaw+f->bearing;
    }
    float t=clamp((f->sample-lift_at+f->delta)/(138.f-lift_at),1);
    float vy=clamp((1500.f*t*(2-t)-b->height)/f->delta,43.f);
    float dz=clamp((b->reach*t-b->traveled)/f->delta,78.f);
    if (vy<=0 && dz<=0) return;
    RmMonsterActionV1 lift={.size=sizeof lift,.version=1,.kind=RM_ACTION_FLIGHT,
        .data.flight={.mode=vy>0 ? RM_FLIGHT_TAKEOFF : RM_FLIGHT_MOVE,
                      .velocity={dz*sine(b->angle),vy,dz*sine(90-b->angle)}}};
    if (rm_monster_action_v1(&lift)==0) {
        b->height+=vy*f->delta;
        b->traveled+=dz*f->delta;
    }
}

static unsigned face(float angle) {
    if (__builtin_fabsf(angle)<=turn[1]*DEG) return turn[2];
    return angle<0?turn[3]:turn[4];
}

static unsigned reaction(const RmMonsterViewV2 *v) {
    unsigned slot=v->base.action&255;
    if (slot==29 || slot==30 || (v->signals & RM_MONSTER_ASLEEP)) return 31;
    if (slot==31 || (v->signals & RM_MONSTER_PARALYZED)) return 76;
    if (slot==32 || slot==167 || (v->signals & RM_MONSTER_STUNNED)) return 70;
    if ((slot>=96 && slot<=102) || v->trap_left>0) return 96;
    return slot==0?60:66;
}

RM_EXPORT("rmod_monster_think_v2") uint32_t think(RmMonsterExchangeV2 *x) {
    const RmMonsterViewV2 *v=&x->view;
    const RmMonsterFrameV1 *f=&v->base;
    RmMonsterControlV2 *o=&x->control;
    uint32_t flags=f->flags;
    if (v->size!=sizeof *v || v->version!=2 || !f->instance || flags&RM_MONSTER_REPLICA) return RM_MONSTER_DEFAULT;
    unsigned variant=form(f->species);
    if (variant>=3 || !(ACTIVE_FORMS & (1u<<variant))) return RM_MONSTER_DEFAULT;
    Bird *b=NULL;
    for (int i=0;i<8;i++) {
        if (birds[i].instance==f->instance) {b=&birds[i]; break;}
        if (!birds[i].instance) b=&birds[i];
    }
    if (!b) return RM_MONSTER_DEFAULT;
    b->n=0;
    if (!b->instance || flags&RM_MONSTER_SPAWN) {
        b->instance=f->instance; b->rng=f->instance^0xa3513eu; b->anger=b->active=b->hits=b->pending=b->followed=0; b->height=0;
    }
    if (flags&(RM_MONSTER_RETIRED|RM_MONSTER_SUSPEND|RM_MONSTER_SLAIN)) {
        b->active=b->hits=b->pending=b->followed=0;
        if (flags&(RM_MONSTER_RETIRED|RM_MONSTER_SUSPEND)) voice(f,-1);
        else if (flags&RM_MONSTER_ENTRY) voice(f,4);
        if (flags&RM_MONSTER_RETIRED) b->instance=0;
        return RM_MONSTER_DEFAULT;
    }
    if (flags&RM_MONSTER_SPAWN) {
        voice(f,0);
        if (variant==0) rm_log(0,RM_STR("em174_00: active"));
        else if (variant==1) rm_log(0,RM_STR("em174_01: active"));
        else rm_log(0,RM_STR("em174_02: active"));
    }
    if (flags&RM_MONSTER_AREA_CHANGED) b->active=b->hits=b->pending=b->followed=0;
    int angry=!!(flags&RM_MONSTER_ENRAGED);
    // shortcut: GU damage meter until this PC build's rank-specific EMD is available.
    if (!angry && b->anger<600) b->anger+=f->damage>600 ? 600 : f->damage;
    breath(b,v);
    o->flags=RM_CONTROL_SPEED; o->speed=1;
    if (flags&RM_MONSTER_REACTION) {
        b->hits=b->pending=b->followed=0;
        if (flags&RM_MONSTER_ENTRY) {
            o->flags|=RM_CONTROL_REACTION; o->reaction_move=reaction(v);
            if (o->reaction_move==31) {o->flags|=RM_CONTROL_RAGE; o->rage_frames=0; b->anger=0;}
        }
        return RM_MONSTER_DEFAULT;
    }
    if (f->open_channels & ~b->hits) voice(f,2);
    b->hits=f->open_channels;
    if ((flags&RM_MONSTER_ENTRY) && (f->move==18 || f->move==40)) voice(f,3);
    if (angry && f->move!=11 && f->move!=120 && f->move!=121 && f->move!=220) o->speed=1.3f;
    if (variant==2) {
        if (f->move==120) {
            if (flags&RM_MONSTER_ENTRY) voice(f,3);
            silver_leap(b,f);
        }
        if (f->move==121 && (v->signals&RM_MONSTER_LANDED)) return 122;
        if (f->move==122 && (flags&RM_MONSTER_ENTRY)) b->followed=0;
        if (f->move==122 && f->sample>=follow_at && !b->followed) {
            b->followed=1;
            if ((flags&RM_MONSTER_TARGET) && f->distance<=follow_range) {
                b->followed=0;
                return 126;
            }
        }
        if (f->move==122 && (flags&RM_MONSTER_END)) b->followed=0;
        // 3:39 only reacts during its thirty PC ticks. No second selector roll.
        if (f->move==220 && f->sample>=1 && !(flags&RM_MONSTER_END) &&
            (flags&RM_MONSTER_TARGET) && f->distance<=dodge_range) return dodge[b->rng%3];
    }
    if ((v->signals&RM_MONSTER_LANDED) && (f->move==40 || f->move==52))
        return f->move==40?41:57;
    flight(b,f,o);
    if (!(flags&RM_MONSTER_TARGET)) {
        b->pending=0;
        return RM_MONSTER_DEFAULT;
    }
    if (b->pending && (f->move==turn[2] || f->move==turn[3] || f->move==turn[4])) {
        const float duration=f->move==turn[2]?58.f:70.f;
        float step=clamp(b->angle,turn[0]*DEG*f->delta*o->speed/duration);
        o->flags|=RM_CONTROL_TURN; o->turn_degrees=step; b->angle-=step;
        if (!(flags&RM_MONSTER_END)) return RM_MONSTER_DEFAULT;
        if (__builtin_fabsf(b->angle)>2) return face(b->angle);
        unsigned next=b->pending; b->pending=0;
        return next;
    }
    for (unsigned i=0;i<COUNT(pursuit);i++) {
        const float *p=pursuit[i];
        if (f->move==p[0] && f->sample>=p[1] && f->sample<p[2] && f->distance>=p[4]) {
            o->flags|=RM_CONTROL_TURN;
            o->turn_degrees=clamp(f->bearing,p[3]*f->delta);
        }
    }
    if (f->move!=1 || f->sample<2) return RM_MONSTER_DEFAULT;
    if (!angry && b->anger>=600) {
        b->anger=0; angry=1;
        o->flags|=RM_CONTROL_RAGE; o->rage_frames=3600; o->speed=1.3f;
    }
    unsigned band=0;
    while (band<COUNT(limits[0]) && f->distance>=limits[variant][band]) band++;
    b->rng=b->rng*1664525u+1013904223u;
    const unsigned char *macro=attacks[choices[variant][angry][band][b->rng>>27]];
    if (!macro[1]) return macro[0];
    b->pending=macro[0]; b->angle=f->bearing;
    return face(b->angle);
}
