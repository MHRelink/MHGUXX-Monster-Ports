// GU 1.4.0 uShellEm005_sp_13. The manager caches one rShell for type 111.
// Only the new projectile may own the private root, never the manager's slot.
#include <stdio.h>
static uint32_t shell_word(const RmHostApi *a,uint32_t p,unsigned off){
    uint32_t v;
    return p>=0x10000 && p<=UINT32_MAX-off-4 && !a->guest_read_u32(a,p+off,&v)?v:0;
}
static int shell_resource(const RmHostApi *a,uint32_t p,uint32_t hash){
    return shell_word(a,p,0)==a->game_base(a)+0x17632e0 &&
        (shell_word(a,p,0x50)&0x51)==1 && shell_word(a,p,0x58)==hash &&
        shell_word(a,p,0x5c)==0x4aa69872;
}
static void shell_note(const RmHostApi *a,uint32_t actor,unsigned species,unsigned param,const char *binding,int level){
    char msg[104];
    snprintf(msg,sizeof msg,"shell13 actor=%08x species=%u param=%u binding=%s",actor,species,param,binding);
    a->log(a,level,msg);
}
static void shell_before(RmCallHandle *call,const RmHostApi *a,void *unused){
    (void)unused;
    uint32_t shot,req;
    if(a->call_arg(a,call,0,&shot)||a->call_arg(a,call,1,&req)||shell_word(a,req,4)!=111)return;
    unsigned param=shell_word(a,req,8);
    if(param!=1&&param!=2)return; // 0 is the unmodified native sound request.
    uint32_t actor=shell_word(a,req,12),base=a->game_base(a);
    if((shell_word(a,actor,12)&7)-1u>=2 || shell_word(a,actor,0xcad0)!=111)return;
    uint32_t current=shell_word(a,shot,0x1384);
    if(shell_word(a,actor,0xb5f0)==5){
        int stock=shell_resource(a,current,0x05249fa3);
        shell_note(a,actor,5,param,stock?"stock":"external",stock?1:2);
        return;
    }
    if(!beam_active(a,actor))return;
    uint32_t manager=shell_word(a,base,0x2126a64);
    uint32_t lookup=shell_word(a,shell_word(a,manager,0),0x38);
    uint32_t args[]={manager,lookup,0x22427b58,0x4aa69872},res=0,out=0;
    int ok=0;
    if(shell_word(a,shot,0)==base+0x17a0420 && shell_word(a,req,0)==base+0x17565ec &&
       shell_resource(a,current,0x05249fa3) &&
       (lookup==base+0x3def58||lookup==base+0xbcba9c) &&
       !a->guest_call(a,lookup,args,4,&res)&&res){
        // Cache lookup retains one reference, the native setter retains its own.
        uint32_t bind[]={shot,res};
        ok=shell_resource(a,res,0x22427b58) &&
            !a->guest_call(a,base+0x4a1c84,bind,2,&out) && shell_word(a,shot,0x1384)==res;
        if(a->guest_call(a,base+0x887660,&res,1,&out))a->log(a,3,"shell13 release failed");
    }
    shell_note(a,actor,261,param,ok?"private":"fallback",ok?1:2);
}
