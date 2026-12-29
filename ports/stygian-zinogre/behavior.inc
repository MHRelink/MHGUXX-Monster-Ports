#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
struct site { uint32_t offset, first, second, fn, resume; };
#include "behavior.h"
#define COUNT(x) (sizeof(x)/sizeof((x)[0]))
static uint32_t guest;
static int tried, installed, handles[COUNT(sites)];
static const RmHostApi *host;
static void release_behavior(void){
    if(size_hook>=0){host->hook_remove(host,size_hook);size_hook=-1;}
    while(installed>0)host->patch_remove(host,handles[--installed]);
    if(guest)host->guest_free(host,guest);
    guest=0;
}
static char issue[192];
static int setup(const RmHostApi *a){
    host=a;tried=0;
    const uint32_t game=a->game_base(a);
    error="Unsupported MHGU executable";
    if(game!=0x200000)return -1;
    for(unsigned i=0;i<COUNT(sites);i++){
        const struct site *s=sites+i;
        uint32_t pair[2]={0};
        if(a->guest_read_bytes(a,game+s->offset,pair,8)||pair[0]!=s->first||pair[1]!=s->second){
            snprintf(issue,sizeof issue,"SZ incompatible entry %x: %x %x",s->offset,pair[0],pair[1]);
            error=issue;return -1;
        }
    }
    error="Stygian combat initialization failed";
    guest=a->guest_alloc(a,sizeof behavior);
    if(!guest)return -1;
    uint32_t *w=malloc(sizeof behavior);
    if(!w)return -1;
    memcpy(w,behavior,sizeof behavior);
#define AT(i) w[(i)/4]
    // A private copy of GU's attack interface, including its RTTI prefix.
    // Keep stock timing if the supported table or update has been replaced.
    uint32_t vt[10],start[2];
    if(!a->guest_read_bytes(a,0x193eb24,vt,sizeof vt)&&vt[8]==0x36919c&&
       !a->guest_read_bytes(a,vt[8],start,sizeof start)&&
       start[0]==0xe92d4830&&start[1]==0xe1a04000){
        vt[8]=guest+0x1e000;
        memcpy(&AT(0x1e900),vt,sizeof vt);
        a->log(a,1,"SZ 313: em049 local attack clock ready");
    }else a->log(a,2,"SZ 313: using host attack clock (nonstandard interface)");
    AT(0x17790)=game;
    for(unsigned i=0x169dc;i<0x169e8;i+=4)AT(i)+=guest;
    for(unsigned i=0x18004;i<0x18000+12*MOVES;i+=12)AT(i)+=guest;
    for(unsigned i=0x16488;i<0x164c8;i+=4)if(AT(i))AT(i)+=game;
    for(unsigned i=0;i<COUNT(sites);i++){
        const struct site *s=sites+i;
        if(s->resume){
            unsigned j=0x180+i*16;
            AT(j)=s->first;AT(j+4)=s->second;
            AT(j+8)=0xe51ff004;AT(j+12)=game+s->offset+8;
            AT(s->resume)=guest+j;
        }
    }
    for(unsigned i=0;i<sizeof behavior;i+=4096){
        if(a->guest_write_bytes(a,guest+i,&AT(i),4096)){free(w);return -1;}
    }
    free(w);
#undef AT
    return 0;
}
static int activate(const RmHostApi *a){
    uint32_t result=0,game=a->game_base(a);
    error="Relink guest block unavailable";
    if(a->guest_exec(a,guest+0x1e930,NULL,0,&result)||result!=313)return -1;
    for(unsigned i=0;i<COUNT(sites);i++){
        const struct site *s=sites+i;
        // Other clients may have changed a shared entry between init and first frame.
        uint32_t live[2];
        if(a->guest_read_bytes(a,game+s->offset,live,8)||live[0]!=s->first||live[1]!=s->second){
            snprintf(issue,sizeof issue,"Stygian combat cancelled: conflict at +%x",s->offset);
            error=issue;return -1;
        }
        uint32_t branch[]={0xe51ff004,guest+s->fn};
        if(a->patch_add(a,game+s->offset,branch,8,"Stygian combat",&handles[i])){
            snprintf(issue,sizeof issue,"SZ %x: %.130s",s->offset,a->last_error(a));error=issue;return -1;
        }
        installed++;
    }
    char msg[128];snprintf(msg,sizeof msg,"SZ 313: combat ready, %u combat sites, %u action entries",(unsigned)COUNT(sites),MOVES);a->log(a,1,msg);
    return 0;
}
static void frame(const RmHostApi *a,void *user,const char *event,double dt){
    (void)user;(void)event;(void)dt;

    if(tried)return;
    tried=1;
    if(activate(a)){
        a->log(a,3,error);
        release_behavior();
    }else error=NULL;
}
