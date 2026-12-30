#include "mod_native_pcm.h"
static RmNativePcmV1 pcm;
static RmPcmV1 sounds[2];
static unsigned read32(const RmHostApi *a,unsigned p){
    unsigned v=0;
    if(p>=0x10000)a->guest_read_u32(a,p,&v);
    return v;
}
#include "encounter.h"
#include "visibility.h"
#include "powder.h"
#include "blast_clock.h"
static int load_sounds(const RmHostApi *a){
    RmNativeSymbol sym=rm_native_lookup(a,"rm_native_pcm_v1");
    if(!sym)return -1;
    memcpy(&pcm,&sym,sizeof pcm);
    void *buf=NULL;
    int size=0;
    if(a->asset_read(a,"dust.pcm",&buf,&size))return -1;
    int rc=-1;
    unsigned char *p=buf;
    for(unsigned i=0;i<2;i++){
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
    static unsigned last,clip,playing,serial;
    static float previous;
    static uint16_t last_room;
    unsigned em=read32(a,0x1a51fe0),hunter=0,actor=0;
    if(em)for(unsigned i=0;i<10;i++){
        unsigned x=read32(a,em+28+4*i);
        if(x&&read32(a,x+0xb5f0)==544){actor=x;break;}
    }
    unsigned motion=0;
    float f=0;
    uint16_t room=encounter_room(a,actor,&hunter);
    /* A synchronous warp can move both actors without an intermediate
     * mismatch. Fence old shells, pending status and PCM in that case. */
    if(!room || (last_room && room!=last_room) ||
       a->guest_read_bytes(a,actor+1280,&f,4))actor=0;
    last_room=room;
    if(actor){
        unsigned alive=read32(a,read32(a,actor+0x1428)+0x370);
        /* Commit the final normal-colour/cut mask once on death. */
        if(alive || actor==last)update_parts(a,actor);
        if(!alive)actor=0;
    }
    if(actor){
        /* 26F250 sets a GU-only G-rank first-anger discount. In 11025
         * damage 30/32/13/55 adds 150/160/65/275 in the second band.
         * 2BCD2C multiplies only the initial rage input by this field.
         * Leave the status, damage, second tier and quest scaling alone. */
        if(read32(a,actor+0xb61c)==0x3f44ec4f &&
           read32(a,read32(a,0x1a8ad90)+224)==12000544){
            const float one=1;
            a->guest_write_bytes(a,actor+0xb61c,&one,sizeof one);
        }
        motion=read32(a,actor+1204)&65535;
    }
    update_clouds(a,actor,(uint16_t)motion,f);
    update_blast_clock(a,actor,hunter);
    if(last!=actor||clip!=motion||f<previous){
        if(playing){
            RmPcmV1 stop={.size=sizeof stop,.op=RM_PCM_STOP,.actor=last};
            pcm(a,&stop);playing=serial=0;
        }
        previous=f-1;
    }
    last=actor;clip=motion;
    if(!actor)return;
    static const struct {float gain,pitch,delay;} request[]={
#include "voice.inc"
    };
    static const unsigned cues[][3]={
#include "dust.inc"
    };
    for(unsigned i=0;i<sizeof cues/sizeof *cues;i++){
        if(motion!=cues[i][0]||previous>=cues[i][1]||f<cues[i][1])continue;
        float m[3],p[3];
        if(a->guest_read_bytes(a,actor+64,m,12)||a->guest_read_bytes(a,hunter+64,p,12))continue;
        float x=m[0]-p[0],z=m[2]-p[2];
        // Two live pairs at most for this actor. Replace the oldest tail
        // without clearing a newer, still pending linked bomb.
        unsigned tag=1+(serial++&1u);
        if(serial>2){
            RmPcmV1 stop={.size=sizeof stop,.op=RM_PCM_STOP,.actor=actor,.tag=tag};
            pcm(a,&stop);
        }
        float level=.34f/(1.f+(x*x+z*z)/5000000.f);
        for(unsigned j=0;j<2;j++){
            RmPcmV1 cmd=sounds[j];
            cmd.actor=actor;cmd.tag=tag;
            cmd.rate=(unsigned)(cmd.rate*request[j].pitch+.5f);
            cmd.delay=request[j].delay;
            cmd.left=cmd.right=level*request[j].gain;
            if(pcm(a,&cmd)){
                a->log(a,2,"Molten Tigrex: PCM voice unavailable");
                break;
            }
            playing=1;
        }
    }
    previous=f;
}
