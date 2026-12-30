// Load the exact release module with Relink's vendored WebAssembly interpreter.
// The game-specific services below are test doubles, with byte-accurate inputs.
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include "mod_native_monster.h"
#include "wasm_export.h"

static wasm_module_inst_t inst;
static wasm_exec_env_t env;
static wasm_function_inst_t think;
static uint32_t exchange, samples, launches, flights, plays, stops, active, calls;
static uint8_t *read_all(const char *path,uint32_t *size) {
    FILE *f=fopen(path,"rb");assert(f);
    assert(fseek(f,0,SEEK_END)==0);
    long n=ftell(f);
    assert(n>0 && n<8*1024*1024);
    rewind(f);
    uint8_t *data=malloc(n);
    assert(data && fread(data,1,n,f)==(size_t)n && !fclose(f));
    *size=(uint32_t)n;return data;
}
static void *memory(uint32_t addr,uint32_t size) {
    assert(addr && wasm_runtime_validate_app_addr(inst,addr,size));
    void *ptr=wasm_runtime_addr_app_to_native(inst,addr);
    assert(ptr);return ptr;
}
static int matches(uint64_t p,uint64_t n,const char *text) {
    return n==strlen(text) && !memcmp(memory(p,n),text,n);
}
static void asset(wasm_exec_env_t e,uint64_t *a) {
    assert(matches(a[0],a[1],"voice.pcm"));
    uint32_t n;uint8_t *raw=read_all("voice.pcm",&n);
    assert(a[3]==n+2 && n%2==0);
    memcpy(memory(a[2],n+2),raw,n);free(raw);
    samples=n/2;a[0]=n;
}
static void pcm(wasm_exec_env_t e,uint64_t *a) {
    uint32_t *p=memory(a[0],52);assert(p[0]==52);
    if (p[1]==1) {assert(p[6]==samples);memory(p[12],samples*2);}
    else if(p[1]==2){assert(p[2] && p[6] && p[5]+p[6]<=samples && p[7]==48000);plays++;}
    else {assert(p[1]==3);stops++;}
    a[0]=0;
}
static void event(wasm_exec_env_t e,uint64_t *a) {
    assert(matches(a[0],a[1],"host.frame") && matches(a[3],a[4],"draw_mist"));
    a[0]=1;
}
static void submit(wasm_exec_env_t e,uint64_t *a) {
    uint32_t n;uint8_t *raw=read_all("content.json",&n);
    assert(n==a[1] && !memcmp(raw,memory(a[0],n),n));free(raw);
    exchange=a[2];assert(!(exchange&3));memory(exchange,sizeof(RmMonsterExchangeV2));
    a[0]=0;
}
static void message(wasm_exec_env_t e,uint64_t *a) {
    assert(!a[0]);
    if(matches(a[1],a[2],"em174_00: active"))active|=1;
    if(matches(a[1],a[2],"em174_01: active"))active|=2;
    if(matches(a[1],a[2],"em174_02: active"))active|=4;
}
static void unavailable(wasm_exec_env_t e,uint64_t *a){a[0]=UINT32_MAX;}
static void ok(wasm_exec_env_t e,uint64_t *a){a[0]=0;}
static void action(wasm_exec_env_t e,uint64_t *a){
    RmMonsterActionV1 *p=memory(a[0],sizeof *p);
    assert(p->size==sizeof *p && p->version==1);
    if (p->kind==RM_ACTION_LAUNCH){
        assert(p->data.attack.row==14 && p->data.attack.radius==150);
        launches++;
    } else {
        assert(p->kind==RM_ACTION_FLIGHT);
        const float *v=p->data.flight.velocity;
        assert(v[0]*v[0]+v[1]*v[1]+v[2]*v[2]<=96*96);
        flights++;
    }
    a[0]=0;
}
static NativeSymbol imports[]={
    {"rm_asset_read",asset,NULL,NULL},{"rm_event_add",event,NULL,NULL},{"rm_log",message,NULL,NULL},
    {"rm_pcm_v1",pcm,"(i)i",NULL},{"rm_register_monsters_v2",submit,"(iii)i",NULL},
    {"rm_monster_action_v1",action,"(i)i",NULL},{"rm_monster_action_state_v1",ok,"(ii)i",NULL},
    {"rm_monster_pose_v1",unavailable,"(i)i",NULL},{"rm_monster_trace_v1",unavailable,"(ii)i",NULL},
    {"rm_scene_submit_v1",ok,"(iiif)i",NULL}
};
static uint32_t tick(uint32_t sid,uint32_t move,uint32_t flags,float sample,uint32_t marker,uint32_t sig) {
    RmMonsterExchangeV2 *x=memory(exchange,sizeof *x);
    *x=(RmMonsterExchangeV2){.view={.size=sizeof(RmMonsterViewV2),.version=2,.joint_mask=1,.signals=sig,
        .base={.size=sizeof(RmMonsterFrameV1),.version=1,.instance=sid+7,.species=sid,.flags=flags,
               .area=7,.move=move,.clip=move,.sample=sample,.delta=1,.distance=1200,.markers=marker,
               .hp=10000,.max_hp=10000}}};
    uint32_t a=exchange;
    assert(wasm_runtime_call_wasm(env,think,1,&a));
    calls++;
    return a;
}
int main(void){
    _Static_assert(sizeof(RmMonsterExchangeV2)==500,"Relink exchange ABI");
    assert(wasm_runtime_init());
    assert(wasm_runtime_register_natives_raw("rm",imports,sizeof imports/sizeof *imports));
    char error[512]={0};
    uint32_t n;
    uint8_t *code=read_all("mod.wasm",&n);
    wasm_module_t module=wasm_runtime_load(code,n,error,sizeof error);
    if(!module){fprintf(stderr,"%s\n",error);return 1;}
    inst=wasm_runtime_instantiate(module,65536,65536,error,sizeof error);
    if(!inst){fprintf(stderr,"%s\n",error);return 1;}
    env=wasm_runtime_create_exec_env(inst,65536);
    wasm_function_inst_t init=wasm_runtime_lookup_function(inst,"rmod_init");
    think=wasm_runtime_lookup_function(inst,"rmod_monster_think_v2");
    assert(env && init && think && wasm_runtime_lookup_function(inst,"draw_mist"));
    uint32_t a=99;
    assert(wasm_runtime_call_wasm(env,init,0,&a) && a==0 && exchange && samples);
    unsigned forms=(ACTIVE_FORMS&1)+((ACTIVE_FORMS>>1)&1)+((ACTIVE_FORMS>>2)&1);
    for(int round=0;round<10;round++){
        for(uint32_t s=174;s<=686;s+=256){
            assert(tick(s,1,517,0,0,0)==UINT32_MAX);
            if (!(ACTIVE_FORMS & (1u<<(s>>8)))) {
                assert(tick(s,1,4,2,0,0)==UINT32_MAX);
                continue;
            }
            assert(tick(s,1,4,2,0,0)!=UINT32_MAX);
            assert(tick(s,108,4,108,1,0)==UINT32_MAX);
        }
        if (ACTIVE_FORMS & 4) {
            for(int i=0;i<=138;i++)assert(tick(686,120,i?4:5,i,0,0)==UINT32_MAX);
            assert(tick(686,121,4,19,0,RM_MONSTER_LANDED)==122);
            assert(tick(686,122,5,0,0,0)==UINT32_MAX);
            assert(tick(686,122,4,42,0,0)==126);
        }
        for(uint32_t s=174;s<=686;s+=256)assert(tick(s,68,128,0,0,0)==UINT32_MAX);
    }
    assert(launches==10*forms && active==ACTIVE_FORMS && stops==10*forms);
    assert((ACTIVE_FORMS & 4) ? flights>700 : flights==0);
    assert(plays==20*forms + ((ACTIVE_FORMS & 4) ? 10 : 0));
    wasm_runtime_destroy_exec_env(env);
    wasm_runtime_deinstantiate(inst);
    wasm_runtime_unload(module);
    wasm_runtime_destroy();free(code);
    printf("PASS: WAMR ABI, 10 cycles, %u callbacks, %u shots, %u flight commands, PCM store/play/stop\n",calls,launches,flights);
    return 0;
}
