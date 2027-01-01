#ifndef GRAVIOS_BEAM_GUARD_H
#define GRAVIOS_BEAM_GUARD_H
// Validate again at presentation time. An action change may bypass beam_before.
static int beam_status(const RmHostApi *api,uint32_t actor,unsigned *fired){
    uint32_t id,kind,move,step;
    if(!actor || actor>UINT32_MAX-0xcac4 ||
       api->guest_read_u32(api,actor+0xb5f0,&id) || id!=261 ||
       api->guest_read_u32(api,actor+0xb5f4,&kind) || (kind&65535)!=261 ||
       api->guest_read_u32(api,actor+0x73e0,&move) ||
       ((move&65535)!=0x4907 && (move&65535)!=0x5907) ||
       api->guest_read_u32(api,actor+0x1428,&step) || !step || step>UINT32_MAX-0x1a4 ||
       api->guest_read_u32(api,step+0x1a0,&step) || ((step>>8)&255)!=1)return 0;
    // GU sets +0x5c when the target leaves the firing arc. +0x1a2
    // increments after launch. Never cancel an already emitted projectile.
    unsigned shots=(step>>16)&255;
    uint32_t state,abort_flag;
    if(!shots&&(api->guest_read_u32(api,actor+0xcac0,&state)||!state||
       state>UINT32_MAX-0x60||api->guest_read_u32(api,state+0x5c,&abort_flag)||
       (abort_flag&255)))return 0;
    if(fired)*fired=shots;
    return 1;
}
static inline int beam_active(const RmHostApi *api,uint32_t actor){
    return beam_status(api,actor,NULL);
}
#endif
