/* Own em032_02 model only. GU 1025530 calls the model group setters
 * for 00 and 04, skipping 02, then 1023764 still computes the original
 * rare-form mask in status +5CFC. The bits match CTR 6FA91C +7A14.
 * Match 272D34's bitmap layout. Do not replace GU eye/sleep selection,
 * change any resource shared with 00 or 04, or write actor state. */
static void update_parts(const RmHostApi *a, unsigned actor) {
    static const struct {
        uint16_t group, kind, show, arg, count;
    } rules[] = {
#include "visibility.inc"
    };
    unsigned state=read32(a,actor+0x1428);
    if (!state || !read32(a,actor+0x1420) ||
        read32(a,actor+0xb5f0)!=544 || ((read32(a,actor+0xb5f4)>>8)&255)!=2) return;
    unsigned flags=read32(a,state+0x5cfc);
    /* Incomplete or unexpected data: leave the engine's bitmap alone. */
    unsigned tier=flags & 0x4e;
    if ((flags & ~0x7ffu) || (tier!=6 && tier!=0x44 && tier!=8)) return;
    /* 2A3CB0 reads the cut flag. 29D428 reads the break counts with
     * 12-byte stride. Only the low bit of the former belongs to the tail. */
    uint8_t parts[81];
    uint32_t before[4];
    if (a->guest_read_bytes(a,state+0x3b4,parts,sizeof parts) ||
        a->guest_read_bytes(a,actor+0x110,before,sizeof before)) return;
    uint32_t body=before[0],tail=before[3];
    for (unsigned i=0;i<sizeof rules/sizeof *rules;++i) {
        unsigned condition;
        switch(rules[i].kind) {
        case 7: condition=!!(flags & rules[i].arg); break;
        case 6: condition=parts[8+12*rules[i].arg] >= rules[i].count; break;
        default: condition=!!(parts[0] & rules[i].arg); break;
        }
        unsigned id=rules[i].group;
        uint32_t *word=id==101 ? &tail : &body;
        uint32_t bit=1u<<(id&31);
        if (condition==rules[i].show) *word|=bit;
        else *word&=~bit;
    }
    if (body!=before[0]) a->guest_write_bytes(a,actor+0x110,&body,sizeof body);
    if (tail!=before[3]) a->guest_write_bytes(a,actor+0x11c,&tail,sizeof tail);
}
