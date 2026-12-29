#include "mod_native_pcm.h"
static RmNativePcmV1 pcm;
static RmPcmV1 sounds[3];
static unsigned read32(const RmHostApi *a,unsigned p){
    unsigned v=0;
    if(p>=0x10000)a->guest_read_u32(a,p,&v);
    return v;
}
static int load_sounds(const RmHostApi *a){
    RmNativeSymbol sym=rm_native_lookup(a,"rm_native_pcm_v1");
    if(!sym)return -1;
    memcpy(&pcm,&sym,sizeof pcm);
    void *buf=NULL;
    int size=0;
    if(a->asset_read(a,"dust.pcm",&buf,&size))return -1;
    int rc=-1;
    unsigned char *p=buf;
    for(unsigned i=0;i<3;i++){
        if(size<8)goto end;
        uint32_t count,rate;
        memcpy(&count,p,4);memcpy(&rate,p+4,4);
        if(!count||count>(unsigned)(size-8)/2||rate<4000||rate>192000)goto end;
        RmPcmV1 c={.size=sizeof c,.op=RM_PCM_STORE,.page=i,.count=count,.rate=rate,.samples=(const int16_t*)(p+8)};
        if(pcm(a,&c))goto end;
        c.op=RM_PCM_PLAY;c.tag=i+1;c.samples=NULL;
        sounds[i]=c;
        p+=8+2*count;size-=8+2*count;
    }
    rc=size?-1:0;
end:
    a->asset_free(buf);
    return rc;
}
static void frame(const RmHostApi *a,void *user,const char *name,double dt){
    (void)user;(void)name;(void)dt;
    static unsigned last,clip,playing;
    static float previous;
    unsigned em=read32(a,0x1a51fe0),hunter=read32(a,read32(a,0x1a85b58)+28),actor=0;
    if(em&&hunter)for(unsigned i=0;i<10;i++){
        unsigned x=read32(a,em+28+4*i);
        if(x&&read32(a,x+0xb5f0)==544){actor=x;break;}
    }
    unsigned motion=0;
    float f=0;
    if(actor && (!read32(a,read32(a,actor+0x1428)+0x370) ||
       ((read32(a,hunter+0x1054)^read32(a,actor+0x1054))&255) ||
       a->guest_read_bytes(a,actor+1280,&f,4)))actor=0;
    if(actor)motion=read32(a,actor+1204)&65535;
    if(last!=actor||clip!=motion||f<previous){
        if(playing){
            RmPcmV1 stop={.size=sizeof stop,.op=RM_PCM_STOP,.actor=last};
            pcm(a,&stop);playing=0;
        }
        previous=f-1;
    }
    last=actor;clip=motion;
    if(!actor)return;
    static const unsigned cues[][3]={
#include "dust.inc"
    };
    for(unsigned i=0;i<sizeof cues/sizeof *cues;i++){
        if(motion!=cues[i][0]||previous>=cues[i][1]||f<cues[i][1])continue;
        float m[3],p[3];
        if(a->guest_read_bytes(a,actor+64,m,12)||a->guest_read_bytes(a,hunter+64,p,12))continue;
        float x=m[0]-p[0],z=m[2]-p[2];
        RmPcmV1 cmd=sounds[cues[i][2]];
        cmd.actor=actor;cmd.left=cmd.right=(cues[i][2]? .68f:.28f)/(1.f+(x*x+z*z)/5000000.f);
        if(pcm(a,&cmd))a->log(a,2,"Molten Tigrex: PCM voice unavailable");
        else playing=1;
    }
    previous=f;
}
