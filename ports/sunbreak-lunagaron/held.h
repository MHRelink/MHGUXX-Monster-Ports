// The hunter keeps GU's damage action, clock and exit conditions. These
// samples only reach the skeleton under the guest's live ownership checks.
#include "hunter.inc"
typedef struct {float x,y,z,w;} HumanQuat;
static HumanQuat unit_q(HumanQuat q){
    float m=sqrtf(q.x*q.x+q.y*q.y+q.z*q.z+q.w*q.w);
    if(!(m>1.e-6f))return (HumanQuat){0,0,0,1};
    return (HumanQuat){q.x/m,q.y/m,q.z/m,q.w/m};
}
static HumanQuat product_q(HumanQuat p,HumanQuat q){
    return (HumanQuat){
        p.w*q.x+p.x*q.w+p.y*q.z-p.z*q.y,p.w*q.y-p.x*q.z+p.y*q.w+p.z*q.x,
        p.w*q.z+p.x*q.y-p.y*q.x+p.z*q.w,p.w*q.w-p.x*q.x-p.y*q.y-p.z*q.z};
}
static HumanQuat sample_q(const int16_t *p,const int16_t *q,float t){
    float s=((float)p[0]*q[0]+(float)p[1]*q[1]+(float)p[2]*q[2]+(float)p[3]*q[3])<0?-t:t;
    return unit_q((HumanQuat){p[0]*(1-t)+q[0]*s,p[1]*(1-t)+q[1]*s,
                              p[2]*(1-t)+q[2]*s,p[3]*(1-t)+q[3]*s});
}
static bool finger_basis(const View *v,HumanQuat *q){
    RmMonsterObservationV1 o={.size=sizeof o,.version=1};
    if(observation(host,v,&o))return false;
    const float *point=rm_monster_extra_joint(&o,hand_basis[0]);
    if(!point)return false;
    float r[3][3];
    for(unsigned k=0;k<3;k++){
        const float *tip=rm_monster_extra_joint(&o,hand_basis[k+1]);
        if(!tip)return false;
        float len=0;
        for(unsigned j=0;j<3;j++){float d=tip[j]-point[j];r[j][k]=d;len+=d*d;}
        if(!(len>1))return false;
        for(unsigned j=0;j<3;j++)r[j][k]/=sqrtf(len);
    }
    float tr=r[0][0]+r[1][1]+r[2][2];
    HumanQuat rot;
    if(tr>0){
        float t=2*sqrtf(1+tr);
        rot=(HumanQuat){(r[2][1]-r[1][2])/t,(r[0][2]-r[2][0])/t,(r[1][0]-r[0][1])/t,t*.25f};
    }else{
        unsigned i=r[1][1]>r[0][0]?1:0;
        if(r[2][2]>r[i][i])i=2;
        unsigned j=(i+1)%3,k=(i+2)%3;
        float t=2*sqrtf(1+r[i][i]-r[j][j]-r[k][k]);
        if(!(t>0))return false;
        float xyz[3];xyz[i]=.25f*t;xyz[j]=(r[j][i]+r[i][j])/t;xyz[k]=(r[k][i]+r[i][k])/t;
        rot=(HumanQuat){xyz[0],xyz[1],xyz[2],(r[k][j]-r[j][k])/t};
    }
    // CatchConstBegin applies the 270-degree Z rotation in finger space.
    *q=unit_q(product_q(rot,(HumanQuat){0,0,-.70710678f,.70710678f}));
    return true;
}
static void held_pose(Actor *a,const View *v){
    const Frame *f=&v->base;
    if((f->flags&(RM_MONSTER_REACTION|RM_MONSTER_SLAIN))||
       !(v->signals&(RM_HUNTER_GUIDED|RM_HUNTER_SLAMMED))||!v->hunter_hp){
        a->hold_part=0;a->hold_age=0;return;
    }
    unsigned part;
    if(v->signals&RM_HUNTER_SLAMMED)part=4;
    else if(f->move==M_PIN&&f->sample>=LUNA_RELEASE)part=3;
    else if(f->move==M_PIN&&f->sample>=LUNA_BIND)part=2;
    else if(f->move==M_POSITION||f->move==M_PIN||motion[f->move].action==33)
        part=a->hold_part<=2&&a->hold_part?a->hold_part-1:((v->hunter_action&65535)==36);
    else return;
    if(part+1!=a->hold_part){
        a->hold_part=part+1;a->hold_age=0;
        TRACE("Luna hunter pose=%u action=%x t=%.2f",part,v->hunter_action,f->sample);
    }
    float age=a->hold_age;
    a->hold_age+=f->delta;
    float weight=part==4?clamp((178.f-age)/18.f,0,1):1;
    if(part<3)weight=clamp((age+1)/10.f,0,1);
    if(weight<=0)return;
    if(part==4&&age>human_parts[4][1]){age-=human_parts[4][1];part=5;}
    const unsigned short *meta=human_parts[part];
    float s=meta[2]?fmodf(age,meta[1]):fminf(age,meta[1]);
    unsigned i=(unsigned)s;
    const int16_t *prev=human_samples[meta[0]+i],*next=human_samples[meta[0]+i+(i<meta[1])];
    float t=s-i;
    float yaw=(f->yaw+(part<2?180:0))*DEG*.5f;
    HumanQuat facing={0,sinf(yaw),0,cosf(yaw)};
    if(part==2&&!finger_basis(v,&facing))return;
    for(unsigned j=0;j<COUNT(human_bones);++j){
        HumanQuat q=sample_q(prev+3+j*4,next+3+j*4,t);
        RmMonsterActionV1 cmd={.size=sizeof cmd,.version=1,.kind=RM_ACTION_GRIP_JOINT,
                               .slot=human_bones[j],.data.grip.weight=weight};
        if(!j){
            q=product_q(facing,q);
            HumanQuat p={0,0,0,0};
            p.x=(prev[0]+t*(next[0]-prev[0]))*.01f;
            p.y=(prev[1]+t*(next[1]-prev[1]))*.01f;
            p.z=(prev[2]+t*(next[2]-prev[2]))*.01f;
            p=product_q(product_q(facing,p),(HumanQuat){-facing.x,-facing.y,-facing.z,facing.w});
            cmd.data.grip.offset[0]=p.x;
            cmd.data.grip.offset[1]=p.y+(part==2?50:0);
            cmd.data.grip.offset[2]=p.z;
        }
        memcpy(cmd.data.grip.rotation,&q,sizeof q);
        if(action(host,v,&cmd)){
            report("Luna hunter pose rejected part=%u bone=%u",part,j);return;
        }
    }
}
