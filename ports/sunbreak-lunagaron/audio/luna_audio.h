#pragma once
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "mod_native_lookup.h"
#include "mod_native_monster.h"
#include "mod_native_pcm.h"

/* The bank contains only the local monster's MOT-linked requests. All times
 * are Switch MOT samples. A concatenated clip passes its current subclip ID
 * and local sample; a GU reaction seek must not replay the skipped interval. */
typedef struct { float x, y; unsigned shape; } LunaPoint;
typedef struct {
    unsigned gain, ngain, lp, nlp, hp, nhp, spread, nspread;
    float inside, outside, db;
} LunaProfile;
typedef struct {
    unsigned page, first, count, channels, profile;
    float min_db, max_db, min_pitch, max_pitch;
} LunaWave;
typedef struct { uint32_t target; } LunaStop;
typedef struct {
    uint32_t target;
    unsigned normal, normal_n, awake, awake_n, stop, nstop, joint, vocal;
    float delay;
    unsigned loop;
} LunaEvent;
typedef struct { unsigned id, first, count; float release; } LunaShellAudio;
typedef struct { float frame; uint16_t first, count; } LunaCue;
typedef struct { uint32_t id; uint16_t first, count; } LunaSequence;
#include "luna_audio_bank.inc"

#define LUNA_COUNT(a) (sizeof(a)/sizeof((a)[0]))
typedef struct {
    uint32_t tag;
    const LunaEvent *event;
    const LunaWave *wave;
    float level;
    unsigned channel, mixed;
    uint32_t owner;
    const LunaShellAudio *shell;
    float origin[3], remaining, fade;
} LunaPlaying;
typedef struct {
    uint32_t instance, key, move, flags, seed, tag, owner;
    unsigned cursor, end, mixed;
    float sample;
    uint8_t last[LUNA_COUNT(luna_waves)];
    LunaPlaying live[48];
    RmMonsterObservationV1 obs;
} LunaAudio;
static LunaAudio luna_actors[8];
static const RmHostApi *luna_api;
static RmNativeMonsterObservationV1 luna_obs;
static RmNativePcmV1 luna_pcm;
static int luna_spatial;

static int luna_audio_init(const RmHostApi *api, RmNativePcmV1 pcm) {
    luna_pcm = NULL;
    if (!api || !api->asset_read || !api->asset_free || !pcm) return 0;
    for (unsigned i=0; i<LUNA_COUNT(luna_pcm_sizes); ++i) {
        char name[40];
        void *buf = NULL;
        int size = 0;
        snprintf(name, sizeof name, "audio/luna%02u.pcm", i);
        if (api->asset_read(api, name, &buf, &size)) return 0;
        RmPcmV1 cmd = {.size=sizeof cmd, .op=RM_PCM_STORE, .page=i,
                       .count=luna_pcm_sizes[i]/2, .samples=buf};
        int ok = buf && size > 0 && (unsigned)size == luna_pcm_sizes[i] && !pcm(api, &cmd);
        api->asset_free(buf);
        if (!ok) return 0;
    }
    memset(luna_actors, 0, sizeof luna_actors);
    RmNativeSymbol sym = rm_native_lookup(api, "rm_native_monster_observation_v1");
    memcpy(&luna_obs, &sym, sizeof luna_obs);
    luna_api = api;
    luna_pcm = pcm;
    luna_spatial = -1; /* Queries are valid only after the mod becomes active. */
    return 1;
}

/* Only Lunagaron goes through this bus. Reacquire it after every
 * untagged stop, including hurt/slain entries with a sound on sample 0. */
static unsigned luna_open_bus(unsigned id) {
    RmPcmV1 q = {.size=sizeof q, .op=RM_PCM_QUERY_MIX};
    if (!luna_spatial || luna_pcm(luna_api, &q)) return 0;
    RmPcmMixConfigV1 bus = {
        .base={.size=sizeof bus, .op=RM_PCM_SET_MIX, .actor=id},
        .threshold_db=-5.2f, .ratio=10.f, .lookahead_s=.003f, .release_s=.100f
    };
#ifdef RM_PCM_MIX_GUARDED_V1
    bus.base.op=RM_PCM_SET_MIX_GUARDED;
    if (!luna_pcm(luna_api,&bus.base)) return 2;
    bus.base.op=RM_PCM_SET_MIX;
#endif
    /* Older hosts cannot see the available headroom at the final fold.
     * Preserve quieter sounds, leave more room for coincident GU impacts. */
    bus.threshold_db=-8.5f;
    bus.ratio=20.f;
    return !luna_pcm(luna_api,&bus.base);
}

static void luna_halt(uint32_t id, uint32_t tag) {
    RmPcmV1 cmd = {.size=sizeof cmd, .op=RM_PCM_STOP, .actor=id, .tag=tag};
    luna_pcm(luna_api, &cmd);
}

static void luna_audio_stop(unsigned instance) {
    if (!luna_pcm || !instance) return;
    for (unsigned i=0; i<LUNA_COUNT(luna_actors); ++i) {
        if (luna_actors[i].instance == instance) {
            luna_halt(instance, 0);
            memset(&luna_actors[i], 0, sizeof luna_actors[i]);
            break;
        }
    }
}

static float luna_curve(unsigned first, unsigned count, float x) {
    const LunaPoint *p = &luna_points[first];
    if (!count) return 0;
    if (x <= p->x) return p->y;
    for (unsigned i=1; i<count; ++i) {
        const LunaPoint *a = p+i-1, *b = p+i;
        if (x >= b->x) continue;
        float u = (x-a->x)/(b->x-a->x);
        if (a->shape == 9) u = 0;
        if (a->shape == 1) u = sinf(1.570796327f*u);
        if (a->shape == 5) u = .5f-.5f*cosf(3.141592654f*u);
        return a->y + (b->y-a->y)*u;
    }
    return p[count-1].y;
}

static int luna_submit(const RmMonsterViewV2 *v, const RmMonsterObservationV1 *obs,
                       const LunaPlaying *voice, unsigned rate) {
    const RmMonsterFrameV1 *f = &v->base;
    const LunaWave *wave = voice->wave;
    const LunaProfile *p = &luna_profiles[wave->profile];
    unsigned joint = voice->event->joint;
    const float *origin = voice->shell ? voice->origin :
                          joint>=16 ? rm_monster_extra_joint(obs, joint-16) :
                          (v->joint_mask & (1u<<joint)) ? v->joint[joint] : NULL;
    if (!origin)
        origin = voice->event->vocal && (v->joint_mask&1u) ? v->joint[0] : f->position;
    RmMonsterSpatialV1 spatial = {0};
    if (rm_monster_spatial_v1(obs, origin, 125.f, &spatial))
        spatial.distance = (f->flags & RM_MONSTER_TARGET) ? f->distance : 1000.f;
    float d = spatial.distance;
    float level = voice->level * fmaxf(0.f, 1.f + luna_curve(p->gain, p->ngain, d));
    if (voice->fade>0.f) level *= voice->fade/voice->shell->release;
    if (d > 1.f && p->outside > p->inside) {
        float yaw = f->yaw*.01745329252f;
        float dot = spatial.to_listener[0]*sinf(yaw) + spatial.to_listener[2]*cosf(yaw);
        float angle = acosf(fmaxf(-1.f, fminf(1.f, dot/d))) * 114.591559f;
        float edge = fminf(1.f, fmaxf(0.f, (angle-p->inside)/(p->outside-p->inside)));
        level *= powf(10.f, edge*p->db*.05f);
    }
    float pan = spatial.pan * (1.f-.01f*luna_curve(p->spread, p->nspread, d));
    pan = fminf(.97f, fmaxf(-.97f, pan));
    float lp = luna_curve(p->lp, p->nlp, d), hp = luna_curve(p->hp, p->nhp, d);
    RmPcmMixedV1 op = {0};
    RmPcmV1 *c = &op.sp.base;
    c->size = voice->mixed ? sizeof op : luna_spatial ? sizeof op.sp : sizeof *c;
    if (voice->mixed) c->op = rate ? RM_PCM_PLAY_MIX : RM_PCM_UPDATE_MIX;
    else c->op = !rate ? RM_PCM_UPDATE_SPATIAL : luna_spatial ? RM_PCM_PLAY_SPATIAL : RM_PCM_PLAY;
    c->actor = f->instance;
    c->tag = voice->tag;
    if (voice->channel == 0) c->left = fminf(3.f, level*sqrtf(1.f-pan));
    if (wave->channels == 1 || voice->channel == 1) c->right = fminf(3.f, level*sqrtf(1.f+pan));
    /* Wwise gives 0..100 filter amounts; the host takes cutoff frequencies. */
    if (lp > 0.f) op.sp.lowpass_hz = 20000.f * exp2f(-lp*.1f);
    if (hp > 0.f) op.sp.highpass_hz = 20.f * exp2f(hp*.1f);
    if (rate) {
        c->page = wave->page;
        c->first = wave->first + voice->channel*wave->count;
        c->count = wave->count;
        c->rate = rate;
        c->delay = voice->event->delay;
    }
    return luna_pcm(luna_api, c);
}

static unsigned luna_random(LunaAudio *a) {
    a->seed = 1664525u * a->seed + 1013904223u;
    return a->seed >> 8;
}

static void luna_sound(LunaAudio *a, const RmMonsterViewV2 *v, const LunaEvent *e, unsigned form,
                       const LunaShellAudio *shell, const float *pos) {
    for (unsigned i=e->stop; i<e->stop+e->nstop; ++i) {
        for (unsigned j=0; j<LUNA_COUNT(a->live); ++j) {
            LunaPlaying *s = &a->live[j];
            if (s->tag && s->event->target == luna_stops[i].target) {
                luna_halt(a->instance, s->tag);
                s->tag = 0;
            }
        }
    }
    unsigned first = form==2 ? e->awake : e->normal;
    unsigned n = form==2 ? e->awake_n : e->normal_n;
    unsigned last = a->last[first];
    unsigned index = luna_random(a) % (n>1 && last ? n-1 : n);
    if (n>1 && last && index+1 >= last) ++index;
    a->last[first] = (uint8_t)(index+1);
    const LunaWave *w = &luna_waves[first+index];
    float db = w->min_db + (w->max_db-w->min_db) * (float)luna_random(a)/16777216.f;
    float cents = w->min_pitch + (w->max_pitch-w->min_pitch) * (float)luna_random(a)/16777216.f;
    unsigned rate = (unsigned)(48000.f * exp2f(cents/1200.f) + .5f);
    float level = (a->mixed ? 1.f : .72f) * powf(10.f, db*.05f);
    for (unsigned ch=0; ch<w->channels; ++ch) {
        if (!++a->tag) ++a->tag;
        LunaPlaying source = {.tag=a->tag, .event=e, .wave=w, .level=level, .channel=ch, .mixed=a->mixed,
                              .owner=shell ? a->owner : 0, .shell=shell,
                              .remaining=60.f*(e->delay+(float)w->count/(float)rate)};
        if (shell) memcpy(source.origin, pos, sizeof source.origin);
        int rc = luna_submit(v, &a->obs, &source, rate);
        if (!rc) {
            for (unsigned k=0; k<LUNA_COUNT(a->live); ++k) {
                if (!a->live[k].tag) {
                    a->live[k] = source;
                    source.tag = 0;
                    break;
                }
            }
            if (source.tag && e->loop) luna_halt(a->instance, source.tag);
        }
    }
}

static void luna_audio_tick(const RmMonsterViewV2 *v, unsigned bank, unsigned mot,
                            float sample, unsigned form) {
    if (!luna_pcm || !v || !v->base.instance) return;
    const RmMonsterFrameV1 *f = &v->base;
    unsigned flags = f->flags;
    if (flags & (RM_MONSTER_RETIRED|RM_MONSTER_SUSPEND|RM_MONSTER_CAPTURED)) {
        luna_audio_stop(f->instance);
        return;
    }
    if (flags & (RM_MONSTER_AREA_CHANGED|RM_MONSTER_SPAWN)) luna_audio_stop(f->instance);
    if (!isfinite(sample) || sample < 0.f || bank>65535u || mot>65535u) return;
    if (luna_spatial < 0) {
        RmPcmV1 query = {.size=sizeof query, .op=RM_PCM_QUERY_SPATIAL};
        luna_spatial = !luna_pcm(luna_api, &query);
    }
    LunaAudio *a = NULL;
    for (unsigned i=0; i<LUNA_COUNT(luna_actors); ++i) {
        if (luna_actors[i].instance == f->instance) { a=&luna_actors[i]; break; }
        if (!a && !luna_actors[i].instance) a=&luna_actors[i];
    }
    if (!a) return;
    int fresh = !a->instance;
    if (fresh) {
        a->instance = f->instance;
        a->seed = f->instance ^ 0x133u;
    }
    a->obs = (RmMonsterObservationV1){.size=sizeof a->obs, .version=1};
    if (luna_obs) luna_obs(luna_api, v, &a->obs);
    uint32_t key = (bank<<16) | mot;
    int changed = fresh || key!=a->key || f->move!=a->move;
    int entry = (flags & RM_MONSTER_ENTRY) && (!(a->flags & RM_MONSTER_ENTRY) || sample!=a->sample);
    int seek = (flags & RM_MONSTER_SEEK) || (a->obs.flags & RM_OBS_REWIND);
    int rewind = !changed && sample<a->sample;
    int hurt = (flags & (RM_MONSTER_REACTION|RM_MONSTER_SLAIN)) &&
               ((flags & ~a->flags & (RM_MONSTER_REACTION|RM_MONSTER_SLAIN)) || entry);
    if (!fresh && (hurt || (a->obs.flags & RM_OBS_REPLACED))) {
        luna_halt(f->instance, 0);
        memset(a->live, 0, sizeof a->live);
    }
    if (fresh || hurt || (a->obs.flags & RM_OBS_REPLACED))
        a->mixed = luna_open_bus(f->instance);
    if (fresh && luna_api->log)
        luna_api->log(luna_api,1,a->mixed==2 ? "Luna PCM: guarded actor bus" :
                      a->mixed ? "Luna PCM: legacy actor bus" : "Luna PCM: basic source gain");
    for (unsigned i=0; i<LUNA_COUNT(a->live); ++i) {
        LunaPlaying *voice = &a->live[i];
        if (!voice->tag) continue;
        float delta = fminf(8.f, fmaxf(f->delta, 0.f));
        if (voice->fade>0.f && (voice->fade-=delta)<=0.f) {
            luna_halt(a->instance, voice->tag);
            voice->tag=0;
        } else if (luna_spatial) {
            if (luna_submit(v, &a->obs, voice, 0)) voice->tag=0;
        } else if ((voice->remaining-=delta)<=0.f) voice->tag=0;
    }
    if (changed || entry || rewind || (seek && sample!=a->sample)) {
        size_t lo=0, hi=LUNA_COUNT(luna_sequences);
        while (lo<hi) {
            size_t mid = lo+(hi-lo)/2;
            if (luna_sequences[mid].id < key) lo=mid+1;
            else hi=mid;
        }
        a->cursor = a->end = 0;
        if (lo<LUNA_COUNT(luna_sequences) && luna_sequences[lo].id==key) {
            const LunaSequence *seq = luna_sequences+lo;
            a->cursor = seq->first;
            a->end = a->cursor + seq->count;
            if (seek || (rewind && !entry) || (flags & RM_MONSTER_AREA_CHANGED)) {
                while (a->cursor<a->end && luna_cues[a->cursor].frame<sample) ++a->cursor;
            }
        }
    }
    a->key=key;
    a->move=f->move;
    a->sample=sample;
    a->flags=flags;
    while (a->cursor<a->end && luna_cues[a->cursor].frame<=sample) {
        const LunaCue *q = &luna_cues[a->cursor++];
        for (unsigned j=q->first; j<q->first+q->count; ++j)
            luna_sound(a, v, &luna_events[j], form, NULL, NULL);
    }
}

/* Keep a separate owner per successful launch, even for projectiles emitted
 * from the same mouth position on the same tick. A reused GU slot must not
 * retarget sounds that are already fading. */
static inline uint32_t luna_audio_shell(const RmMonsterViewV2 *v, unsigned id, const float *pos) {
    if (!luna_pcm || !v || !v->base.instance || !pos) return 0;
    const LunaShellAudio *route = NULL;
    for (unsigned i=0; i<LUNA_COUNT(luna_shells); ++i)
        if (luna_shells[i].id==id) route=&luna_shells[i];
    if (!route) return 0;
    for (unsigned i=0; i<LUNA_COUNT(luna_actors); ++i) {
        LunaAudio *a = &luna_actors[i];
        if (a->instance!=v->base.instance) continue;
        if (!++a->owner) ++a->owner;
        for (unsigned j=route->first; j<route->first+route->count; ++j)
            luna_sound(a, v, &luna_events[j], 0, route, pos);
        return a->owner;
    }
    return 0;
}

static inline void luna_audio_track(const RmMonsterViewV2 *v, uint32_t owner, int stop, const float *pos) {
    if (!owner || !v || !v->base.instance) return;
    for (unsigned i=0; i<LUNA_COUNT(luna_actors); ++i) {
        LunaAudio *a=&luna_actors[i];
        if (a->instance!=v->base.instance) continue;
        for (unsigned j=0; j<LUNA_COUNT(a->live); ++j) {
            LunaPlaying *s=&a->live[j];
            if (!s->tag || s->owner!=owner || !s->shell || s->fade>0.f) continue;
            if (pos) memcpy(s->origin, pos, sizeof s->origin);
            if (!stop) continue;
            if (!s->event->loop) { s->owner=0; continue; }
            if (luna_spatial && s->shell->release>0.f) s->fade=s->shell->release;
            else { luna_halt(a->instance, s->tag); s->tag=0; }
        }
        return;
    }
}

#undef LUNA_COUNT
