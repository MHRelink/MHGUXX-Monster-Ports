// Host-side ABI 17 test for GU 1.4.0. No game data is required.
#include <assert.h>
#include <string.h>
#include "mod_native.h"
#include "beam_guard.h"
#include "beam_shell.h"

enum {
    BASE=0x200000, SHOT=0x10000, REQ=0x20000, OWNER=0x30000, STEP=0x40000,
    MANAGER=0x50000, VT=0x60000, STOCK=0x70000, PRIVATE=0x80000,
    LOOKUP=BASE+0x3def58, DIRECT=BASE+0xbcba9c, SET=BASE+0x4a1c84, DROP=BASE+0x887660
};
typedef struct { uint32_t addr,value; } Word;
static const Word initial[]={
    {SHOT,BASE+0x17a0420},{SHOT+0x1384,STOCK},
    {REQ,BASE+0x17565ec},{REQ+4,111},{REQ+8,1},{REQ+12,OWNER},
    {OWNER+12,1},{OWNER+0xb5f0,261},{OWNER+0xb5f4,261},{OWNER+0xcad0,111},
    {OWNER+0xcac0,0x90000},{0x9005c,0},
    {OWNER+0x73e0,0x4907},{OWNER+0x1428,STEP},{STEP+0x1a0,1<<8},
    {BASE+0x2126a64,MANAGER},{MANAGER,VT},{VT+0x38,LOOKUP},
    {STOCK,BASE+0x17632e0},{STOCK+0x50,1},{STOCK+0x58,0x05249fa3},{STOCK+0x5c,0x4aa69872},
    {PRIVATE,BASE+0x17632e0},{PRIVATE+0x50,1},{PRIVATE+0x58,0x22427b58},{PRIVATE+0x5c,0x4aa69872}
};
#define COUNT(a) (sizeof(a)/sizeof((a)[0]))
static Word memory[COUNT(initial)];
static unsigned lookups,sets,drops,stock_refs,private_refs,notes;
static uint32_t fail_call,fail_read;
static int missing,fail_arg;

static uint32_t *word(uint32_t p){
    for(size_t i=0;i<COUNT(memory);i++)if(memory[i].addr==p)return &memory[i].value;
    return NULL;
}
static void reset(void){
    memcpy(memory,initial,sizeof memory);
    notes=lookups=sets=drops=fail_read=fail_call=missing=0;
    fail_arg=-1;
    stock_refs=2;   // Manager and the just-created projectile.
    private_refs=1; // The archive holds its own reference.
}
static uint32_t base(const RmHostApi *a){(void)a;return BASE;}
static void note(const RmHostApi *a,int level,const char *s){
    (void)a;(void)level;
    assert(s && *s);
    notes++;
}
static int arg(const RmHostApi *a,RmCallHandle *c,int n,uint32_t *out){
    (void)a;(void)c;
    if(n==fail_arg || (n!=0 && n!=1))return -1;
    *out=n?REQ:SHOT;
    return 0;
}
static int read_word(const RmHostApi *a,uint32_t p,uint32_t *out){
    (void)a;
    uint32_t *v=word(p);
    if(!v||p==fail_read)return -1;
    *out=*v;
    return 0;
}
static int invoke(const RmHostApi *a,uint32_t fn,const uint32_t *args,int n,uint32_t *out){
    (void)a;
    *out=0;
    switch(fn){
    case LOOKUP: case DIRECT:
        assert(n==4 && args[0]==MANAGER && args[1]==fn && fn==*word(VT+0x38));
        assert(args[2]==0x22427b58 && args[3]==0x4aa69872);
        lookups++;
        if(fail_call==fn)return -1;
        if(!missing){private_refs++;*out=PRIVATE;}
        break;
    case SET:
        assert(n==2 && args[0]==SHOT && args[1]==PRIVATE);
        assert(*word(SHOT+0x1384)==STOCK && private_refs==2);
        sets++;
        if(fail_call==fn)return -1;
        stock_refs--;
        private_refs++;
        *word(SHOT+0x1384)=PRIVATE;
        break;
    case DROP:
        assert(n==1 && args[0]==PRIVATE && private_refs>1);
        drops++;
        private_refs--;
        break;
    default:assert(0 && "unexpected guest call");
    }
    return 0;
}
static void check(unsigned queries,unsigned binds,unsigned releases,unsigned bound){
    const RmHostApi api={.game_base=base,.guest_read_u32=read_word,
                         .guest_call=invoke,.call_arg=arg,.log=note};
    shell_before(NULL,&api,NULL);
    assert(lookups==queries && sets==binds && drops==releases);
    assert(*word(SHOT+0x1384)==(bound?PRIVATE:STOCK));
    assert(stock_refs==2-bound && private_refs==1+bound);
}
int main(void){
    for(unsigned mode=1;mode<=2;mode++){
        reset();
        *word(REQ+8)=mode;
        if(mode==2){
            *word(OWNER+0x73e0)=0x5907;
            *word(OWNER+12)=2;
            *word(VT+0x38)=DIRECT;
        }
        check(1,1,1,1);
        check(1,1,1,1); // A second callback cannot bind the same shot twice.
        reset();
        *word(REQ+8)=mode;
        *word(OWNER+0xb5f0)=*word(OWNER+0xb5f4)=5;
        check(0,0,0,0);
        assert(notes==1);
        *word(STOCK+0x58)=0x12345678; // Another mod owns this resource.
        check(0,0,0,0);
        assert(notes==2);
    }
    reset();*word(REQ+8)=0;check(0,0,0,0);assert(!notes);
    *word(OWNER+0xb5f0)=*word(OWNER+0xb5f4)=5;
    check(0,0,0,0);assert(!notes);
    const Word skip[]={
        {REQ+8,3},{REQ+4,110},{REQ+12,0},{REQ+12,UINT32_MAX},
        {OWNER+0xb5f0,5},{OWNER+0xb5f4,5},{OWNER+0xcad0,110},{OWNER+12,3},
        {OWNER+0x73e0,0x5a07},{STEP+0x1a0,0},{0x9005c,1},{SHOT,0},{REQ,0},
        {STOCK,0},{STOCK+0x50,0},{STOCK+0x58,0},{STOCK+0x5c,0},
        {BASE+0x2126a64,0},{VT+0x38,LOOKUP+4}
    };
    for(size_t i=0;i<COUNT(skip);i++){
        reset();*word(skip[i].addr)=skip[i].value;check(0,0,0,0);
    }
    for(int i=0;i<2;i++){reset();fail_arg=i;check(0,0,0,0);}
    reset();fail_read=REQ+8;check(0,0,0,0);
    reset();fail_call=LOOKUP;check(1,0,0,0);
    reset();missing=1;check(1,0,0,0);
    const Word invalid[]={
        {PRIVATE,0},{PRIVATE+0x50,0},{PRIVATE+0x50,0x11},{PRIVATE+0x50,0x41},
        {PRIVATE+0x58,0x05249fa3},{PRIVATE+0x5c,0}
    };
    for(size_t i=0;i<COUNT(invalid);i++){
        reset();*word(invalid[i].addr)=invalid[i].value;check(1,0,1,0);
    }
    reset();fail_read=PRIVATE+0x58;check(1,0,1,0);
    reset();fail_call=SET;check(1,1,1,0);
    return 0;
}
