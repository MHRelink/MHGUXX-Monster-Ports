#include "mod_native.h"
#include "mod_native_monster.h"
#include "mod_native_pcm.h"
#include "rmod_wasm.h"
#include "hunt.h"
#include "trace.h"
#include "voice.h"

static RmMonsterExchangeV2 exchange;
static int16_t samples[SAMPLE_COUNT + 1];
static int voiced;
static void sound(const RmMonsterFrameV1 *, int);
#include "scene.h"

typedef struct {
    uint8_t pos, neg, turn, min_angle, skip_broken, probe;
} Macro;
#include "ai.h"

typedef struct {
    unsigned instance, channels, fury, seed, ticket, phase, follow, pending, runs;
    int angle, turned;
} Dragon;
static Dragon dragons[2];

RM_EXPORT("rmod_init") int init(void) {
    trace_init();
    if (rm_asset_read(RM_STR("em140.pcm"), samples, sizeof samples) != SAMPLE_COUNT * 2) return 1;
    RmPcmV1 page = {.size = sizeof page, .op = RM_PCM_STORE, .count = SAMPLE_COUNT, .samples = samples};
    voiced = rm_pcm_v1(&page) == 0;
    if (!voiced) rm_log(1, RM_STR("em140: no PCM page"));
    if (!load_particles()) return 1;
    return rm_register_monsters_v2(RM_STR(content), &exchange);
}

static void sound(const RmMonsterFrameV1 *f, int cue) {
    if (!voiced) return;
    RmPcmV1 cmd = {.size = sizeof cmd, .op = RM_PCM_STOP, .actor = f->instance};
    if (cue >= 0) {
        cmd.op = RM_PCM_PLAY;
        cmd.first = sounds[cue][0];
        cmd.count = sounds[cue][1];
        cmd.rate = sounds[cue][2];
        cmd.left = cmd.right = (sounds[cue][3] / 127.f) / (1 + f->distance / 3000.f);
    }
    if (rm_pcm_v1(&cmd) < 0)
        rm_log(1, RM_STR("em140: rejected PCM cue"));
    else if (tracing && cue >= 0)
        rm_log(0, RM_STR("em140: PCM accepted"));
}

// FZ advances the shared seed on action requests, not every clip. GU owns no FZ seed.
static unsigned request(Dragon *d, unsigned clip) {
    d->ticket = d->seed = (d->seed ? d->seed : 1) * 176u % 0xff53u;
    return clip;
}

static int obstructed(const RmMonsterFrameV1 *f) {
    if (f->distance < 0.01f) return 0;
    RmMonsterTraceV1 ray = {.size = sizeof ray, .version = 1};
    RmMonsterTraceResultV1 result = {.size = sizeof result, .version = 1};
    for (int i = 0; i < 3; i++) {
        ray.start[i] = ray.end[i] = f->position[i];
        if (i != 1) ray.end[i] += (f->target[i] - f->position[i]) * (trace_length / f->distance);
    }
    return !rm_monster_trace_v1(&ray, &result) && (result.flags & RM_TRACE_HIT);
}

// Both engines use a 16-bit circle. Round the original opcode thresholds before comparing.
static int units(float degrees) { return (int)(degrees * (65536.f / 360) + (degrees < 0 ? -0.5f : 0.5f)); }

static unsigned face(Dragon *d, float bearing, unsigned macro) {
    d->angle = units(bearing == 180 ? -180 : bearing);
    d->turned = 0;
    d->pending = macro;
    return request(d, d->angle >= -0x2aab && d->angle <= 0x2aab ? 7 : d->angle > 0 ? 8 : 9);
}

static unsigned release(Dragon *d, const RmMonsterFrameV1 *f, unsigned macro) {
    const Macro *m = &macros[macro];
    if (macro == 2 || (m->probe && obstructed(f))) {
        d->pending = macro;
        return request(d, 25);
    }
    d->pending = 0;
    // Opcodes 78/20 compare unsigned yaw, *after* the optional turn.
    unsigned clip = f->bearing < 0 && f->bearing > -180 ? m->neg : m->pos;
    if (clip == 21) d->runs = (unsigned)(f->distance / 2000.f);
    return request(d, clip);
}

static unsigned select_move(Dragon *d, const RmMonsterViewV2 *v, unsigned zen) {
    const RmMonsterFrameV1 *f = &v->base;
    unsigned broken = zen && (f->broken_parts & 1), profile = profiles[zen];
    if (v->signals & RM_MONSTER_BLIND) {
        while (broken && blind[zen][d->ticket & 31] == 151)
            d->ticket++;
        return request(d, blind[zen][d->ticket & 31]);
    }
    // Zenith query 4 returns 2 or 0, never 1. Query 0 is true with a local target.
    if (d->follow) {
        rm_log(0, RM_STR("em140: query4 -> macro 02"));
        return request(d, 131);
    }
    if (d->phase < 4 && f->max_hp && hp_steps[profile][d->phase] &&
        (uint64_t)f->hp * 100 <= (uint64_t)f->max_hp * hp_steps[profile][d->phase]) {
        d->phase++;
        rm_log(0, RM_STR("em140: HP phase"));
        return zen ? release(d, f, 24) : face(d, f->bearing, 2);
    }
    unsigned band = 0, rage = !!(f->flags & RM_MONSTER_ENRAGED);
    while (band < 4 && f->distance > limits[band])
        band++;
    int angle = units(__builtin_fabsf(f->bearing));
    for (int n = 0; n < 32; n++, d->ticket++) { // 84 increments the actor ticket, not the seed.
        unsigned id = choices[profile][rage][band][d->ticket & 31];
        const Macro *m = &macros[id];
        if ((broken && m->skip_broken) || angle < units(m->min_angle)) continue;
        char line[] = "em140: table 000 band 0 macro 00";
        unsigned table = table_ids[profile][rage];
        line[13] += table / 100;
        line[14] += table / 10 % 10;
        line[15] += table % 10;
        line[22] += band + 1;
        line[30] += id / 10;
        line[31] += id % 10;
        rm_log(0, RM_STR(line));
        if (angle >= units(m->turn)) return face(d, f->bearing, id);
        return release(d, f, id);
    }
    return RM_MONSTER_DEFAULT;
}

RM_EXPORT("rmod_monster_think_v2") uint32_t think(RmMonsterExchangeV2 *exchange_data) {
    const RmMonsterViewV2 *view = &exchange_data->view;
    const RmMonsterFrameV1 *f = &view->base;
    RmMonsterControlV2 *out = &exchange_data->control;
    unsigned flags = f->flags;
    if (view->size != sizeof *view || view->version != 2 || !f->instance || (flags & RM_MONSTER_REPLICA))
        return RM_MONSTER_DEFAULT;
    pose.size = sizeof pose;
    pose.version = 1;
    pose.flags = 0;
    if (rm_monster_pose_v1(&pose)) pose.joint_count = 0;
    trace_hunt(view);
    unsigned zen = f->species == 586;
    Dragon *d = &dragons[zen];
    run_scene(zen, f, out);
    if (d->instance != f->instance || flags & RM_MONSTER_SPAWN) {
        *d = (Dragon){.instance = f->instance, .seed = (0x8140u ^ f->instance) & 65535};
        request(d, 1);
        rm_log(0, RM_STR("em140: active"));
        sound(f, 21);
    }
    if (flags & (RM_MONSTER_RETIRED | RM_MONSTER_SUSPEND | RM_MONSTER_SLAIN | RM_MONSTER_AREA_CHANGED |
                 RM_MONSTER_REACTION))
        d->channels = d->pending = d->runs = 0;
    if (flags & (RM_MONSTER_RETIRED | RM_MONSTER_SUSPEND | RM_MONSTER_SLAIN)) {
        if (flags & (RM_MONSTER_RETIRED | RM_MONSTER_SUSPEND))
            sound(f, -1);
        else if (flags & RM_MONSTER_ENTRY) {
            sound(f, 22);
            rm_log(0, RM_STR("em140: slain"));
        }
        if (flags & RM_MONSTER_RETIRED) d->instance = 0;
        return RM_MONSTER_DEFAULT;
    }
    // shortcut: GU reports HP loss, not FZ's 11 damage lane weights. Use one gauge unit per damage.
    if (!(flags & RM_MONSTER_ENRAGED) && (d->fury += f->damage) >= (zen ? 1500u : 750u)) {
        d->fury = 0;
        out->flags |= RM_CONTROL_RAGE;
        out->rage_frames = 7200;
        rm_log(0, RM_STR("em140: enraged"));
        sound(f, 10);
    }
    if (flags & RM_MONSTER_REACTION) {
        if (flags & RM_MONSTER_ENTRY) sound(f, 5);
        return RM_MONSTER_DEFAULT;
    }
    out->flags |= RM_CONTROL_SPEED;
    out->speed = !(flags & RM_MONSTER_ENRAGED) ? 1.f : zen ? 1.10f : 1.15f;
    unsigned move = f->move;
    if (flags & RM_MONSTER_ENTRY) {
        if (zen && move == 167) d->follow = 1;
        if (move == 132) d->follow = 0;
        if (move == 157 || move == 158 || move == 156 || move == 166) request(d, move);
    }
    if (f->open_channels & ~d->channels) {
        rm_log(0, RM_STR("em140: attack open"));
    }
    d->channels = f->open_channels;
    if (!(flags & RM_MONSTER_TARGET)) {
        d->pending = d->runs = 0;
        return RM_MONSTER_DEFAULT;
    }
    if (move == 1 && (f->sample >= 2 || (flags & RM_MONSTER_END))) return select_move(d, view, zen);
    if (d->pending && move >= 7 && move <= 9) {
        if (f->sample >= 16 && f->delta > 0) {
            int total = f->sample >= 54 ? d->angle : (int)(d->angle * (f->sample - 16) / 38);
            out->flags |= RM_CONTROL_TURN;
            out->turn_degrees = (total - d->turned) * (360.f / 65536);
            d->turned = total;
        }
        if (flags & RM_MONSTER_END) return release(d, f, d->pending);
    }
    if (move == 26 && d->pending && (flags & RM_MONSTER_END)) {
        unsigned id = d->pending;
        d->pending = 0;
        if (id == 25) return request(d, macros[id].pos);
        // Standard query 0 needs an FZ arena centre that Snowy Mountains does not have.
        d->ticket++;
    }
    if (move == 21 && (flags & RM_MONSTER_END) && d->runs > 1) {
        d->runs--;
        return 21;
    }
    return RM_MONSTER_DEFAULT;
}
