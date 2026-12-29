/* The same Hub quest can use another map and area. Read the active room,
 * not the destination or the next area. 0 is camp and ff is unloaded.
 * Relink's player matching uses sGameControl +30 for the local slot. */
static uint16_t encounter_room(const RmHostApi *a,uint32_t actor,uint32_t *hunter) {
    *hunter=0;
    if (!actor || read32(a,actor+0xb5f0)!=544) return 0;
    uint32_t quest=read32(a,0x1a8ad90);
    if (!quest || read32(a,quest+224)!=12000544 || (read32(a,quest+80)&255)!=2) return 0;
    uint32_t game=read32(a,0x1a8ca48),players=read32(a,0x1a85b58),slot;
    uint8_t scene[5];
    if (!game || !players || a->guest_read_bytes(a,game+0x30,&slot,sizeof slot) || slot>=4 ||
        a->guest_read_bytes(a,game+0x48,scene,sizeof scene) || scene[4]!=255 ||
        scene[0]==255 || !scene[1] || scene[1]==255) return 0;
    uint32_t local=read32(a,players+28+4*slot);
    if (!local || (read32(a,local+0x1054)&255)!=scene[1] ||
        (read32(a,actor+0x1054)&255)!=scene[1]) return 0;
    *hunter=local;
    return (uint16_t)(scene[0] | (scene[1]<<8));
}
