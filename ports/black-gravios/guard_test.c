// Host-side guard checks. Build manually with the ABI 17 SDK include directory.
#include <assert.h>
#include "mod_native.h"
#include "beam.h"

static unsigned sounds, frame=140, shots=1, lost;
static int play(const RmHostApi *a,const RmPcmV1 *fx){
    (void)a;
    assert(fx->actor==0x10000 && fx->op==RM_PCM_PLAY && fx->first+fx->count<=VENT_SAMPLES);
    assert(fx->tag==(frame==29?264u:frame==100?262u:frame==122?263u:261u));
    sounds++;
    return 0;
}
static unsigned species=261, variant=261, phase=1, action=0x4907, state, crossing, hits, row;
static uint32_t base(const RmHostApi *api){(void)api;return 0x200000;}
static int arg(const RmHostApi *a,RmCallHandle *c,int n,uint32_t *out){
    (void)a;(void)c;assert(n==0);*out=0x10000;return 0;
}
static int read_word(const RmHostApi *a,uint32_t p,uint32_t *v){
    (void)a;
    switch(p){
        case 0x1b5f0:*v=species;break;
        case 0x1b5f4:*v=variant;break;
        case 0x173e0:*v=action;break;
        case 0x11428:*v=0x30000;break;
        case 0x301a0:*v=(phase<<8)|(shots<<16);break;
        case 0x1cac0:*v=0x40000;break;
        case 0x4005c:*v=lost;break;
        case 0x40024:*v=state;break;
        default:return -1;
    }
    return 0;
}
static int gate(const RmHostApi *a,uint32_t p,const uint32_t *args,int n,
                const float *f,int nf,const double *d,int nd,uint32_t *r,float *o,double *z){
    assert(p==base(a)+0xb0a30 && n==1 && args[0]==0x10000);
    assert(nf==1 && (*f==140||*f==29||*f==100||*f==122) && !d && !nd && !o && !z);
    *r=crossing && *f==frame;return 0;
}
static int post(const RmHostApi *a,uint32_t p,const uint32_t *args,int n,uint32_t *r){
    assert(p==base(a)+0x7dc2c && n==4 && args[0]==0x10000 && args[1]==0 && args[3]==4096);
    row=args[2];*r=1;hits++;return 0;
}
static void note(const RmHostApi *a,int level,const char *s){(void)a;assert(level==1 && s);}
static void tick(void){
    RmHostApi a={.call_arg=arg,.game_base=base,.guest_read_u32=read_word,
                 .guest_call=post,.guest_call_fp=gate,.log=note};
    beam_before(NULL,&a,NULL);
}
int main(void){
    tick();crossing=1;species=5;tick();species=261;variant=5;tick();variant=261;
    phase=0;tick();phase=2;tick();phase=1;action=0x5a07;tick();assert(!hits);
    action=0x4907;tick();assert(hits==1 && row==26);
    action=0x5907;state=4;tick();assert(hits==2 && row==57);
    crossing=0;tick();assert(hits==2);
    vent_pcm=play;
    crossing=1;
    frame=29;tick();frame=100;tick();frame=122;tick();
    assert(sounds==3 && hits==2);
    frame=140;tick();assert(sounds==4 && hits==3);
    species=5;tick();assert(sounds==4 && hits==3);
    species=261;shots=0;tick();assert(sounds==4 && hits==3);
    frame=122;tick();assert(sounds==4);
    lost=1;frame=29;tick();assert(sounds==4);
    lost=0;tick();assert(sounds==5);
    lost=1;shots=1;frame=140;tick();assert(sounds==6 && hits==4);
}
