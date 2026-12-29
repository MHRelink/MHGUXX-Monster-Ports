// Compile the repository's unmodified menu into a local ABI 17 counter fixture.
#include <assert.h>
#include "collections.c"

enum { UI=0x1000, GC=0x4000, SCR=0x6000, SAVE=0x8000, BASE=0x100000, MGR=0x9000 };
static unsigned char ram[0x10000];
static int enabled, rank, wrong, added, removed, skipped, regular, reject_hook;
static Word args[5];
static uint32_t game_base(Api *api) { return BASE; }
static int loaded(Api *api, const char *id) {
    return enabled && !strcmp(id,"hypnoc-forest");
}
static int file(const char *path,void **out,int *n,int max) {
    FILE *f=fopen(path,"rb");
    if (!f) return -1;
    *out=malloc(max+1);
    assert(*out);
    *n=(int)fread(*out,1,max+1,f);
    assert(!ferror(f) && *n>0 && *n<=max);
    fclose(f);
    return 0;
}
static int asset(Api *api,const char *path,void **out,int *n) {
    assert(!strcmp(path,"hunts.tsv"));
    return file(path,out,n,32768);
}
static int rom(Api *api,const char *path,void **out,int *n,int max) {
    assert(!strncmp(path,"nativeNX/loc/quest/questData/",strlen("nativeNX/loc/quest/questData/")));
    assert(max==369);
    if (file(strrchr(path,'/')+1,out,n,max)) return -1;
    if (wrong && strstr(path,"11974002")) ((unsigned char*)*out)[20]=17;
    return 0;
}
static void message(Api *api,int level,const char *s) { assert(level==1 && *s); }
static int read_word(Api *api,Word addr,Word *v) {
    if (addr==BASE+0x188ca48) *v=GC;
    else if (addr==BASE+0x188ae38) *v=MGR;
    else if (addr==BASE+0x1897f78) *v=SAVE;
    else { assert(addr<=sizeof ram-4); memcpy(v,ram+addr,4); }
    return 0;
}
static int read_block(Api *api,Word addr,void *out,int n) {
    assert(n>=0 && (size_t)addr+n<=sizeof ram);memcpy(out,ram+addr,n);return 0;
}
static int write_block(Api *api,Word addr,const void *data,int n) {
    assert(n>=0 && (size_t)addr+n<=sizeof ram);memcpy(ram+addr,data,n);return 0;
}
static int call(Api *api,Word addr,const Word *a,int n,Word *v) {
    switch(addr-BASE) {
    case 0x54af8c: *v=(a[0]<11974001 || a[0]>11974003 || a[0]-11974000<=(Word)rank);break;
    case 0x3ba50c: assert(a[0]==MGR);*v=a[1]+100;break;
    case 0x523da4: assert(a[0]==SAVE+1068);*v=a[1]==11974002;break;
    case 0x54edec: ram[a[0]+14]=(uint8_t)a[1];*v=0;break;
    default:assert(0);
    }
    return 0;
}
static int arg_get(Api *api,Call *c,int i,Word *v) { assert(i>=0 && i<5);*v=args[i];return 0; }
static int arg_set(Api *api,Call *c,int i,Word v) { assert(0);return -1; }
static int next(Api *api,Call *c) { regular++;return 0; }
static int skip(Api *api,Call *c,Word v) { skipped++;return 0; }
static Word reserve(Api *api,Word size) { assert(SCR+size<SAVE);return SCR; }
static int release(Api *api,Word addr) { assert(addr==SCR);return 0; }
static int fp(Api *api,Word addr,const Word *a,int n,const float *f,int nf,
              const double *d,int nd,Word *r,float *rf,double *rd) { assert(0);return -1; }
static int hook(Api *api,Word addr,int phase,int priority,RmHookFn fn,void *user,int flags,int *out) {
    assert(added<7 && addr==BASE+hooks[added].offset && hooks[added].handler==fn && !flags);
    if (reject_hook && added==3) return -1;
    *out=++added; return 0;
}
static int unhook(Api *api,int handle) { assert(handle==added-removed);removed++;return 0; }
static const RmHostApi mock={
    .version=17,.size=sizeof(RmHostApi),.game_base=game_base,.mod_loaded=loaded,.asset_read=asset,
    .asset_free=free,.romfs_read=rom,.log=message,.guest_read_u32=read_word,.guest_read_bytes=read_block,
    .guest_write_bytes=write_block,.guest_call=call,.guest_call_fp=fp,.guest_alloc=reserve,.guest_free=release,
    .call_arg=arg_get,.call_set_arg=arg_set,.call_next=next,.call_skip=skip,.hook_add_addr=hook,.hook_remove=unhook
};
static void counter(int level,int installed,int incompatible) {
    enabled=installed;rank=level;wrong=incompatible;
    resolved=0;
    memset(registered,0,sizeof registered);
    memset(g_rank,0,sizeof g_rank);
    memset(ram,0,sizeof ram);
    ram[GC+76]=7;ram[GC+0xa5]=8;
    ram[UI+RANK_CURSOR+14]=5;
    args[0]=UI;args[1]=UI+PANEL;
    rebuild(NULL,&mock,NULL);
    unsigned available = enabled ? ACTIVE_FORMS & ((1u<<level)-1) & ~(wrong ? 2u : 0u) : 0;
    unsigned count = (available&1) + ((available>>1)&1) + ((available>>2)&1);
    const Row *old=&board.rows[ERA_LEGACY];
    assert(old->total==count && board.rows[ERA_MODERN].total==0);
    assert(old->done==!!(available&2));
    assert(old->g==count);
    if (!count) { assert(!board.panel && ram[UI+RANK_CURSOR+14]==5);return; }
    assert(board.panel==UI+PANEL && ram[UI+RANK_CURSOR+14]==7);
    const char *text=(const char*)(ram+row_addr(ERA_LEGACY));
    assert(strstr(text,"旧时代怪物") && strstr(text+64,"G 级任务"));
    open_stars(UI,ERA_LEGACY);
    int seen[3]={0};
    const Word expected[]={11974001,11974002,11974003};
    const unsigned stars[]={1,2,3};
    for (unsigned i=0;i<old->nstars;i++) {
        Word panel=UI+PANEL;
        ram[panel+STAR_INDEX]=i;
        unsigned n=fill(panel,0,0,0);
        assert(n==1 && ram[panel+10]==n);
        for (unsigned j=0;j<n;j++) {
            Word id=word(panel+12+4*j);
            size_t k=0;while(k<3 && expected[k]!=id) k++;
            assert(k<3 && stars[k]==old->stars[i] && !seen[k]);
            assert(word(panel+56+4*j)==id+100 && ram[panel+4428+j]==1);
            assert(ram[panel+4428+PAGE_SIZE+j]==(id==11974002));
            seen[k]=1;
        }
        assert(fill(panel,0,1,0)==n && ram[panel+10]==0 && word(panel+12)==0);
    }
    for (unsigned k=0;k<3;k++) {
        assert(seen[k]==!!(available&(1u<<k)));
        skipped=regular=0;args[1]=expected[k];insert_quest(NULL,&mock,NULL);
        assert(skipped==(!!(ACTIVE_FORMS&(1u<<k)) && !(wrong && k==1)) && regular+skipped==1);
    }
}
int main(void) {
    RmHostApi incompatible=mock;incompatible.version=16;
    assert(rmod_init(&incompatible)==-1 && !added);
    reject_hook=1;assert(rmod_init(&mock)==-1 && added==3 && removed==3 && !scratch);
    added=removed=reject_hook=0;
    assert(rmod_init(&mock)==0 && added==7 && !rmod_last_error());
    unsigned active = 0;
    for (unsigned i=0; i<routes.count; ++i) {
        unsigned id = routes.hunts[i].id;
        if (id>=11974001 && id<=11974003) active |= 1u<<(id-11974001);
    }
    assert(active==ACTIVE_FORMS);
    for(int i=0;i<=3;i++) counter(i,1,0);
    counter(3,1,1);counter(3,0,0);
    Registry r;
    const char *dup="x 11974001 174 mh.legacy 1 78\ny 11974001 430 mh.legacy 2 78";
    assert(!parse_registry(&r,dup,(int)strlen(dup)));
    rmod_shutdown();assert(!scratch);
    printf("PASS: ABI 17 menu, active mask %u, rollback, levels 0-3, fallback, ranks, lists, clears, pages, duplicate and wrong map\n",active);
    return 0;
}
