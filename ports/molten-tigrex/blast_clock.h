/* MH4G 1.2 B191D4..B192A4 uses the hunter's own game clock, warning
 * transitions 500/1000, timeout 1500 and 30 damage. GU 4A515C..4A5260
 * has 800/1600/2400 and 30. Let GU handle the hit, status, skill checks,
 * evasion, subsequent detonations, status removal and damage. Convert
 * only elapsed time for a confirmed application in our own Hub quest.
 */
typedef struct {
    uint32_t actor, hunter;
    float last;
    uint16_t amount;
    unsigned pending, owned;
} BlastClock;

static int received_powder(const RmHostApi *a, uint32_t actor, uint32_t hunter) {
    /* Resolve a pending packet, not just the current monster motion.
     * 4F3A48 consumes the s16 blast request at +3232. The first contact
     * of a charge may be plain even while channel 1 carries blast. */
    if ((read32(a,hunter+0x31e0)&255)!=1) return 0;
    uint8_t p[0x7a], hit[82];
    if (a->guest_read_bytes(a,hunter+0x31e0,p,sizeof p) || p[0]!=1 ||
        p[0x52]!=10 || p[0x53] || p[0x76]!=2 || p[0x78]!=1) return 0;
    /* This quest has one large monster. In a custom multi-monster room
     * leave GU's timer untouched rather than guess which hit won. */
    uint32_t em=read32(a,0x1a51fe0);
    if (!em) return 0;
    for (unsigned j=0;j<10;++j) {
        uint32_t other=read32(a,em+28+4*j);
        if (other && other!=actor) return 0;
    }
    uint32_t state=read32(a,actor+0x1428);
    if (!state) return 0;
    if (cloud_contact(a,actor,hunter,p)) return 1;
    for (unsigned i=0;i<2;++i) {
        uint32_t source;
        if (a->guest_read_bytes(a,state+2456+184*i,hit,sizeof hit)) continue;
        memcpy(&source,hit+12,sizeof source);
        if (source==actor && hit[5] && hit[58]==p[0x36] && hit[60]==p[0x37] &&
            (hit[74]&2) && hit[80]==10 && hit[81]==0) return 1;
    }
    return 0;
}

static void update_blast_clock(const RmHostApi *a, uint32_t actor, uint32_t hunter) {
    static BlastClock c;
    uint16_t amount;
    float time;
    if (!actor || !hunter || read32(a,actor+0xb5f0)!=544 ||
        read32(a,read32(a,0x1a8ad90)+224)!=12000544 ||
        a->guest_read_bytes(a,hunter+0x28e0,&amount,sizeof amount) ||
        a->guest_read_bytes(a,hunter+0x28e4,&time,sizeof time) ||
        !(time>=0 && time<2400)) {
        c=(BlastClock){0};
        return;
    }
    if (actor!=c.actor || hunter!=c.hunter)
        c=(BlastClock){.actor=actor,.hunter=hunter};
    if (!amount) {
        /* The packet must actually lead to a fresh status on the next
         * update. A blocked or countered hit cannot start a timer. */
        c.owned=0;
        c.last=0;
    } else if (!c.amount) {
        c.owned=c.pending && amount==10 && time<=8;
    } else if (c.amount!=amount && !(c.pending && c.amount+10==amount)) {
        c.owned=0;
    }
    c.amount=amount;
    c.pending=received_powder(a,actor,hunter);
    if (!c.owned) return;
    /* No host wall clock, periodic trigger, HP write or stale snapshot.
     * A reset, discontinuity or unrecognised stack returns control to GU. */
    float delta=time-c.last;
    if (delta<0 || delta>8) {c.owned=0;return;}
    if (delta==0) return;
    float next=time+delta*0.6f;
    if (a->guest_write_bytes(a,hunter+0x28e4,&next,sizeof next)) c.owned=0;
    c.last=next;
}
