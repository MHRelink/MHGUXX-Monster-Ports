/* MHGU 1.4.0. The 189/190 resource entries belong to GU and may be null
 * for form 02. Follow 68C4F0's allocation and ownership protocol with a
 * local rShell reference, without swapping anything in sShell's table. */
#ifndef MOLTEN_POWDER_FACTORY_H
#define MOLTEN_POWDER_FACTORY_H

static uint32_t powder_call(const RmHostApi *a, uint32_t fn, const uint32_t *args, int n) {
    uint32_t result = 0;
    if (fn < 0x200000 || fn >= 0x1600000 || a->guest_call(a,fn,args,n,&result)) {
        a->log(a,2,"Molten Tigrex private projectile call unavailable");
        return 0;
    }
    return result;
}

static void release_cloud(const RmHostApi *a,uint32_t res) {
    if (res) powder_call(a,0xa87660,&res,1);
}

static uint32_t open_shell(const RmHostApi *a,const char *name) {
    size_t size=strlen(name)+1;
    const uint32_t manager=read32(a,0x2326a64);
    uint32_t dti=read32(a,0x1a3d7a0), load=read32(a,read32(a,manager)+48);
    if (!manager || !dti || read32(a,dti+28)!=0x4aa69872 || load!=0x5def38) return 0;
    uint32_t path=a->guest_alloc(a,size);
    if (!path) return 0;
    uint32_t res=0;
    if (!a->guest_write_bytes(a,path,name,size)) {
        const uint32_t args[]={manager,dti,path,1};
        res=powder_call(a,load,args,4);
    }
    a->guest_free(a,path);
    if (!res) return 0;
    if ((read32(a,res+80)&0x51)!=1 || read32(a,res)!=0x19632e0) {
        release_cloud(a,res);
        return 0;
    }
    return res;
}

enum ShellKind { CLOUD, SHOCK, MUZZLE, BOULDER };
static int radial_shell(enum ShellKind kind) {
    return kind==SHOCK || kind==MUZZLE;
}

static uint32_t emit_shell(const RmHostApi *a,uint32_t actor,const float xyz[3],
                           uint16_t heading,uint16_t pitch,uint16_t serial,enum ShellKind kind) {
    static const char *const paths[]={
        "shell\\em\\em032_02_shell80\\em032_02_80",
        "shell\\em\\em032_02_shell01\\em032_02_01",
        "shell\\em\\em032_02_shell81\\em032_02_81",
        "shell\\em\\em032_02_shell82\\em032_02_82"
    };
    const int radial=radial_shell(kind);
    const uint32_t type=radial?190:189;
    const uint32_t mgr=read32(a,0x1a92550), scene=read32(a,read32(a,0x1a38d2c));
    const uint32_t table=read32(a,0x1a3d854);
    uint32_t dti=read32(a,table+type*12), vt=read32(a,radial?0x1a3cd48:0x1a3cd28)+8;
    const uint32_t create=radial?0x69d388:0x69d324;
    if (!actor || read32(a,actor+0xb5f0)!=544 || (read32(a,actor+12)&7)-1>=2 ||
        !mgr || !scene || !table || !dti || vt!=(radial?0x19556a0:0x19554e8) ||
        read32(a,dti+28)!=(radial?0x2327bf98:0x54208f0e) ||
        read32(a,read32(a,dti)+8)!=create) return 0;
    /* 1024AE0 submits 190 even when its resource is unavailable. Let a
     * successful native request own the entire wave when that slot exists. */
    if (kind==SHOCK && (read32(a,actor+0xcac4)!=type || read32(a,mgr+28+4*type))) return 0;
    uint32_t slots[144];
    if (a->guest_read_bytes(a,mgr+0x6d8c,slots,sizeof slots)) return 0;
    unsigned i=0;
    while(i<144 && slots[i])++i;
    if (i==144) return 0;
    uint32_t packet[16]={vt,type,0,actor};
    memcpy(packet+4,xyz,12);
    if (radial) {
        if (a->guest_read_bytes(a,actor+0xfe8,packet+12,12)) return 0;
        if (kind==MUZZLE) {packet[12]=pitch;packet[13]=heading;}
        packet[15]=serial;
    } else {
        packet[8]=pitch;
        packet[9]=heading;
        packet[11]=(uint32_t)serial<<16;
    }
    uint32_t res=open_shell(a,paths[kind]);
    if (!res) return 0;
    uint32_t alloc[]={radial?0x40:0x30,16};
    uint32_t req=powder_call(a,radial?0x5faf28:0x5f94a8,alloc,2);
    if (!req) {release_cloud(a,res);return 0;}
    const uint32_t destroy=read32(a,vt+4);
    if (a->guest_write_bytes(a,req,packet,alloc[0])) {
        powder_call(a,destroy,&req,1);
        release_cloud(a,res);
        return 0;
    }
    uint32_t shot=powder_call(a,create,&dti,1);
    if (!shot) {
        powder_call(a,destroy,&req,1);
        release_cloud(a,res);
        return 0;
    }
    uint32_t bind[]={shot,res},init[]={shot,req};
    powder_call(a,0x6a1c84,bind,2);
    release_cloud(a,res);
    /* The native init takes the request, releasing it on failure. */
    if (powder_call(a,radial?0x5fb104:0x5f97ec,init,2)!=1) return 0;
    const uint32_t add[]={scene,18,shot,0,0,0}, register_shot[]={mgr,shot};
    powder_call(a,0xe067ec,add,6);
    powder_call(a,0x68c6c8,register_shot,2);
    return shot;
}
#endif
