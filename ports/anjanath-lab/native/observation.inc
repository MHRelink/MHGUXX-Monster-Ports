// The observation extension is independent of the V2 controller ABI. Older
// GU manifest readers reject unknown fields before the first quest callback.
static RmNativeMonsterObservationV1 observe_monster;

// V2 does not tell us why END was raised. Cache only explicit move limits
// from this mod's generated graph at registration. Ignore nested hit/marker
// fields. The host still owns validation and parsing of the full manifest.
static uint32_t legacy_limit[MOVE_COUNT];
static void read_move_limits(const char *json) {
    memset(legacy_limit,0,sizeof legacy_limit);
    const char *p=strstr(json,"\"moves\"");
    if(!p||!(p=strchr(p,'[')))return;
    unsigned depth=0,id=MOVE_COUNT,limit=0;
    while(*++p) {
        if(*p=='"') {
            const char *key=++p;
            for(;*p&&*p!='"';p++)if(*p=='\\'&&p[1])p++;
            if(!*p)return;
            if(depth!=1)continue;
            const char *value=p+1+strspn(p+1," \r\n\t");
            if(*value!=':')continue;
            if(p-key==2&&!memcmp(key,"id",2))id=(unsigned)strtoul(value+1,NULL,10);
            if(p-key==3&&!memcmp(key,"end",3))limit=(unsigned)strtoul(value+1,NULL,10);
        } else if(*p=='{') {
            if(!depth){id=MOVE_COUNT;limit=0;}
            depth++;
        } else if(*p=='}') {
            if(!depth)return;
            if(!--depth&&id<MOVE_COUNT)legacy_limit[id]=limit;
        } else if(*p==']'&&!depth)return;
    }
}

static int register_audio_controller(RmNativeRegisterMonstersV2 reg,const char *json,
                                     uint32_t len,RmMonsterThinkV2 think) {
    EXT_SYMBOL("rm_native_monster_observation_v1",observe_monster);
    // The action graph already owns its extra collision joints. Add an
    // empty observation request only to the portable V2 graph on PR36.
    static const char key[]="\"watch_joints\"";
    static const char add[]="\"observations\":{},";
    const uint32_t extra=sizeof add-1;
    char *copy=malloc((size_t)len+sizeof add);
    if(!copy){failure="Cannot allocate Anjanath controller manifest";return -1;}
    memcpy(copy,json,len);copy[len]='\0';
    read_move_limits(copy);
    if(!observe_monster) {
        free(copy);
        report("Anja audio v0.9: V2, local solo listener fallback");
        return reg(host,json,len,think);
    }
    char *at=strstr(copy,key);
    if(!at||strstr(at+sizeof key-1,key)||memchr(copy,0,len)){
        failure="Expected one Anjanath watch_joints field";
        free(copy);return -1;
    }
    if(!strstr(copy,"\"observations\"")){
        if(len>65536u-extra){failure="Anjanath observation manifest too large";free(copy);return -1;}
        memmove(at+extra,at,len-(size_t)(at-copy)+1);
        memcpy(at,add,extra);len+=extra;
    }
    int rc=reg(host,copy,len,think);
    free(copy); // registration copies the bytes synchronously
    if(!rc)report("Anja audio v0.9: V2 + observation v1, local listener and cue clock");
    return rc;
}

// GU 1.4.0 offline Arena. On a V2-only host the AI target disappears during
// reactions and terminal clips. Read the local solo slot on this tick only,
// including during long status loops. Never retain a guest address.
static bool solo_listener(const Frame *f,float p[3]) {
    if(!host||!RM_HOST_HAS_FIELD(host,guest_read_bytes)||!host->guest_read_bytes||
       !f->area||f->area>255)return false;
    uint32_t manager=0,hunter=0;
    uint8_t area=0;
    if(host->guest_read_bytes(host,0x1a85b58u,&manager,sizeof manager)||
       !manager||manager>UINT32_MAX-0x20u||
       host->guest_read_bytes(host,manager+0x1cu,&hunter,sizeof hunter)||
       !hunter||hunter>UINT32_MAX-0x1055u||
       host->guest_read_bytes(host,hunter+0x1054u,&area,sizeof area)||area!=f->area||
       host->guest_read_bytes(host,hunter+0x40u,p,3*sizeof(float)))return false;
    return isfinite(p[0])&&isfinite(p[1])&&isfinite(p[2]);
}

static void sample_audio_view(Actor *s,const View *v) {
    const Frame *f=&v->base;
    RmMonsterObservationV1 *a=&s->audio_view;
    *a=(RmMonsterObservationV1){.size=sizeof *a,.version=1};
    s->audio_clock=observe_monster && !observe_monster(host,v,a) &&
                   a->size==sizeof *a && a->version==1 && a->instance==f->instance;
    if(!s->audio_clock) {
        *a=(RmMonsterObservationV1){.size=sizeof *a,.version=1,.instance=f->instance};
        if(!TARGET(f)&&solo_listener(f,a->listener))a->flags=RM_OBS_LISTENER;
    }
    if(!(a->flags&RM_OBS_CAMERA)&&camera_ready) {
        a->flags|=RM_OBS_CAMERA;
        memcpy(a->eye,&canvas.view.eye,sizeof a->eye);
        memcpy(a->right,&canvas.view.x,sizeof a->right);
        memcpy(a->forward,&canvas.view.z,sizeof a->forward);
    }
#ifdef ANJA_DEBUG
    if(ENTRY(f)||f->flags&RM_MONSTER_SEEK)
        TRACE("Anja hearing move=%u flags=%u target=%d observed=%d local=%d area=%u ear=%.1f,%.1f,%.1f",
              f->move,f->flags,TARGET(f),s->audio_clock,!!(a->flags&RM_OBS_LISTENER),f->area,
              a->listener[0],a->listener[1],a->listener[2]);
#endif
}
