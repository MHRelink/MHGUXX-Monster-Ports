// Timeline records are generated from the verified source by effects.py.
#define LENGTH(a) (sizeof(a) / sizeof((a)[0]))
typedef struct {
    unsigned first, n;
} Mesh;
typedef struct {
    unsigned mesh, delay, life, key;
} Layer;
typedef struct {
    unsigned move, frame, joint, first, n, flags;
    float offset[3];
} Effect;
typedef struct {
    unsigned move, frame, cue;
} Cue;
typedef struct {
    unsigned move, from, to;
    int degrees;
} Turn;
typedef struct {
    unsigned zen, move, frame, shell, joint;
    int angle;
    unsigned row, life, delay;
    float radius, offset[3], start[3], end[3], velocity[3];
    unsigned first, n;
} Shot;
#include "events.h"
typedef struct {
    float p[3], s[3];
    uint8_t rgba[4];
} Key;
typedef struct {
    float p[3], uv[2];
} Vertex;
static struct {
    Key key[KEYS];
    Vertex vertex[VERTS];
    uint16_t index[INDICES], pad;
} bank;
static int textured;
static int load_particles(void) {
    unsigned count = KEYS * 28 + VERTS * 20 + INDICES * 2;
    if (rm_asset_read(RM_STR("silver.bin"), &bank, sizeof bank) != (int)count ||
        rm_asset_read(RM_STR("silver.rgba"), samples, sizeof samples) != 4194304)
        return 0;
    for (unsigned i = 0; i < INDICES; i++)
        if (bank.index[i] >= VERTS) return 0;
    return 1;
}
static float sin_d(float angle) {
    int a = (int)(angle + (angle >= 0 ? .5f : -.5f));
    a = (a % 360 + 360) % 360;
    int i = a % 180;
    return (a < 180 ? 1 : -1) * sine[i > 90 ? 180 - i : i];
}
static void rotate(float dst[3], const float v[3], float s, float c) {
    dst[0] = v[0] * c + v[2] * s;
    dst[1] = v[1];
    dst[2] = v[2] * c - v[0] * s;
}
static void anchor(float p[3], const RmMonsterFrameV1 *f, unsigned joint, const float v[3]) {
    const float(*m)[3] = rm_monster_pose_joint(&pose, joint);
    if (!m) {
        rotate(p, v, sin_d(f->yaw), sin_d(f->yaw + 90));
        for (int i = 0; i < 3; i++)
            p[i] += f->position[i];
    } else
        for (int i = 0; i < 3; i++)
            p[i] = m[3][i] + m[0][i] * v[0] + m[1][i] * v[1] + m[2][i] * v[2];
}
static void cross(float d[3], const float a[3], const float b[3]) {
    for (int i = 0; i < 3; i++)
        d[i] = a[(i + 1) % 3] * b[(i + 2) % 3] - a[(i + 2) % 3] * b[(i + 1) % 3];
}
static float dot(const float a[3], const float b[3]) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
static int normalize(float a[3]) {
    float d = __builtin_sqrtf(dot(a, a));
    if (!(d > 0.0001f)) return 0;
    for (int i = 0; i < 3; i++)
        a[i] /= d;
    return 1;
}
static float forward[3], right[3], up[3], fx, fy;
static unsigned count, nGlow;
static RmSceneVertexV1 buffer[5604], glow[540];
static int camera(void) {
    count = nGlow = 0;
    if (!(pose.flags & RM_POSE_CAMERA_V1) ||
        !(pose.aspect > .1f && pose.fov > 1 && pose.fov < 179 && pose.far_z > pose.near_z))
        return 0;
    for (int i = 0; i < 3; i++)
        forward[i] = pose.target[i] - pose.eye[i];
    cross(right, forward, pose.up);
    if (!normalize(forward) || !normalize(right)) return 0;
    cross(up, right, forward);
    fy = sin_d(90 - pose.fov * .5f) / sin_d(pose.fov * .5f);
    fx = fy / pose.aspect;
    return 1;
}
static int project(float q[4], const float p[3]) {
    float d[3];
    for (int i = 0; i < 3; i++)
        d[i] = p[i] - pose.eye[i];
    float w = dot(d, forward);
    if (!(w > pose.near_z && w <= pose.far_z)) return 0;
    q[0] = dot(d, right) * fx;
    q[1] = dot(d, up) * fy;
    q[2] = pose.far_z * (w - pose.near_z) / (pose.far_z - pose.near_z);
    q[3] = w;
    return 1;
}
static void light(const float p[3], float size, unsigned color) {
    static const int8_t uv[6][2] = {{-1, -1}, {1, -1}, {1, 1}, {1, 1}, {-1, 1}, {-1, -1}};
    float q[4];
    if (nGlow + 6 > LENGTH(glow) || !project(q, p)) return;
    for (int i = 0; i < 6; i++) {
        RmSceneVertexV1 *v = &glow[nGlow++];
        v->rgba = color;
        for (int j = 0; j < 2; j++) {
            v->uv[j] = uv[i][j];
            v->clip[j] = q[j] + size * uv[i][j] * (j ? fy : fx);
        }
        v->clip[2] = q[2];
        v->clip[3] = q[3];
    }
}
static void draw(unsigned first, unsigned total, float age, const float from[3], float yaw) {
    if (!textured || age < 0 || count >= LENGTH(buffer)) return;
    float s = sin_d(yaw), c = sin_d(yaw + 90);
    for (unsigned i = first; i < first + total; i++) {
        const Layer *l = &layers[i];
        float t = age - l->delay;
        if (t < 0 || t >= l->life) continue;
        const Key *k = &bank.key[l->key + (unsigned)t / 2];
        const Mesh *m = &mesh[l->mesh];
        const uint8_t *a = k->rgba;
        if (!a[3]) continue;
        unsigned color = ((unsigned)a[0] << 24) | (a[1] << 16) | (a[2] << 8) | (a[3] / 2);
        // shortcut: render full triangles up to the host scene budget. Reserve a separate batch for danger
        // cues.
        for (unsigned j = m->first; j < m->first + m->n; j += 3) {
            if (count + 3 > LENGTH(buffer)) return;
            unsigned n = 0;
            for (; n < 3; n++) {
                const Vertex *v = &bank.vertex[bank.index[j + n]];
                float local[3], p[3];
                for (int h = 0; h < 3; h++)
                    local[h] = k->p[h] + v->p[h] * k->s[h];
                rotate(p, local, s, c);
                for (int h = 0; h < 3; h++)
                    p[h] += from[h];
                RmSceneVertexV1 *out = &buffer[count + n];
                if (!project(out->clip, p)) break;
                out->uv[0] = v->uv[0];
                out->uv[1] = v->uv[1];
                out->rgba = color;
            }
            if (n == 3) count += 3;
        }
    }
}
static void submit(void) {
    static int accepted, failed;
    if (!count && !nGlow) return;
    int error = 0;
    if (nGlow) error = rm_scene_submit_v1(RM_SCENE_ADDITIVE_V1 | RM_SCENE_RADIAL_V1, glow, nGlow, 0);
    if (count) error |= rm_scene_submit_v1(RM_SCENE_ADDITIVE_V1 | RM_SCENE_TEXTURED_V1, buffer, count, 0);
    if (error && !failed) {
        failed = 1;
        rm_log(1, RM_STR("em140: scene rejected"));
    }
    if (!error && count && !accepted) {
        accepted = 1;
        rm_log(0, RM_STR("em140: textured scene accepted"));
    }
}
typedef struct {
    const Shot *shot;
    float p[3], yaw, age;
    int fired;
} Burst;
typedef struct {
    const Effect *event;
    float p[3], yaw, age;
} Particle;
typedef struct {
    unsigned move;
    float last;
    int spin;
    Burst pending[64], active[32];
    Particle effect[64];
} Timeline;
static Timeline scenes[2];
static int launch(Timeline *scene, Burst *b) {
    const Shot *r = b->shot;
    unsigned slot = 0;
    while (slot < 32 && scene->active[slot].shot)
        slot++;
    if (slot == 32) {
        rm_log(1, RM_STR("em140: attack slots full"));
        return 0;
    }
    int fly = dot(r->velocity, r->velocity) > 0;
    RmMonsterActionV1 cmd = {
        .size = sizeof cmd, .version = 1, .slot = slot, .kind = fly ? RM_ACTION_LAUNCH : RM_ACTION_ATTACK};
    cmd.data.attack.row = r->row;
    cmd.data.attack.radius = r->radius;
    cmd.data.attack.frames = r->life;
    float s = sin_d(b->yaw), c = sin_d(90 + b->yaw);
    rotate(cmd.data.attack.start, r->start, s, c);
    rotate(cmd.data.attack.end, r->end, s, c);
    rotate(cmd.data.attack.velocity, r->velocity, s, c);
    for (int i = 0; i < 3; i++) {
        cmd.data.attack.start[i] += b->p[i];
        cmd.data.attack.end[i] += b->p[i];
    }
    rm_monster_hit_group(&cmd, r->row + 1, 1);
    if (rm_monster_action_v1(&cmd)) {
        rm_log(1, RM_STR("em140: attack rejected"));
        return 0;
    }
    scene->active[slot] = *b;
    if (tracing) rm_log(0, fly ? "em140: missile" : "em140: capsule", 14);
    return 1;
}
static void reset_scene(Timeline *scene, unsigned flags) {
    for (unsigned i = 0; i < 32; i++)
        if (scene->active[i].shot) {
            if (!(flags & (RM_MONSTER_RETIRED | RM_MONSTER_SUSPEND | RM_MONSTER_SPAWN))) {
                RmMonsterActionV1 cmd = {
                    .size = sizeof cmd, .version = 1, .kind = RM_ACTION_CANCEL, .slot = i};
                if (rm_monster_action_v1(&cmd)) rm_log(1, RM_STR("em140: cancel rejected"));
            }
            scene->active[i].shot = 0;
        }
    for (unsigned i = 0; i < LENGTH(scene->pending); i++)
        scene->pending[i].shot = 0;
    for (unsigned i = 0; i < LENGTH(scene->effect); i++)
        scene->effect[i].event = 0;
    scene->move = 0;
    scene->last = -1;
    scene->spin = 0;
}
static void run_scene(unsigned zen, const RmMonsterFrameV1 *f, RmMonsterControlV2 *out) {
    Timeline *sc = &scenes[zen];
    unsigned flags = f->flags;
    if (!textured && (flags & RM_MONSTER_SPAWN)) {
        textured = !rm_scene_atlas_v1(1024, 1024, samples, 4194304);
        if (!textured) rm_log(1, RM_STR("em140: atlas rejected"));
    }
    int terminal = flags & (RM_MONSTER_RETIRED | RM_MONSTER_SUSPEND | RM_MONSTER_SLAIN |
                            RM_MONSTER_REACTION | RM_MONSTER_SEEK);
    if (terminal || flags & (RM_MONSTER_SPAWN | RM_MONSTER_AREA_CHANGED)) reset_scene(sc, flags);
    if (terminal || flags & RM_MONSTER_AREA_CHANGED) return;
    unsigned move = f->move;
    float dt = f->delta, at = f->sample;
    if (sc->move != move || flags & RM_MONSTER_ENTRY || at < sc->last) {
        sc->move = move;
        sc->last = -1;
        sc->spin = 0;
    }
    float prev = sc->last;
    sc->last = at;
    int visible = camera();
    int total = 0;
    for (unsigned i = 0; i < LENGTH(turns); i++) {
        const Turn *r = &turns[i];
        if (r->move != move || at <= r->from) continue;
        total +=
            (int)(r->degrees * (65536.f / 360) * (at >= r->to ? 1.f : (at - r->from) / (r->to - r->from)));
    }
    if (total != sc->spin && dt > 0) {
        int diff = total - sc->spin;
        if (diff > 32768) diff = 32768;
        if (diff < -32768) diff = -32768;
        out->flags |= RM_CONTROL_TURN;
        out->turn_degrees = diff * (360.f / 65536);
        sc->spin += diff;
    }
    for (unsigned i = 0; i < LENGTH(cues); i++)
        if (cues[i].move == move && prev < cues[i].frame && at >= cues[i].frame) sound(f, cues[i].cue);
    for (unsigned i = 0; i < 32; i++) {
        Burst *b = &sc->active[i];
        const Shot *r = b->shot;
        if (!r) continue;
        RmMonsterActionStateV1 state = {.size = sizeof state, .version = 1};
        if (rm_monster_action_state_v1(i, &state) || state.status != RM_ACTION_ACTIVE) {
            if (state.status == RM_ACTION_REJECTED) rm_log(1, RM_STR("em140: live row rejected"));
            if (tracing && state.status == RM_ACTION_HIT) rm_log(0, RM_STR("em140: projectile hit"));
            b->shot = 0;
            continue;
        }
        b->age += dt;
        if (visible) {
            if (state.kind == RM_ACTION_LAUNCH) draw(r->first, r->n, b->age, state.end, b->yaw);
            light(state.end, r->radius * .85f, 0xb9eeff86);
            if (r->end[2] - r->start[2] > 500)
                for (int j = 0; j < 12; j++) {
                    float p[3];
                    for (int h = 0; h < 3; h++)
                        p[h] = state.start[h] + (state.end[h] - state.start[h]) * j / 12;
                    light(p, r->radius, 0xb9eeff68);
                }
        }
    }
    for (unsigned i = 0; i < LENGTH(sc->pending); i++)
        if (sc->pending[i].shot) sc->pending[i].age += dt;
    for (unsigned i = 0; i < LENGTH(shots); i++) {
        const Shot *r = &shots[i];
        if (r->zen != zen || r->move != move || prev >= r->frame || at < r->frame) continue;
        unsigned j = 0;
        while (j < LENGTH(sc->pending) && sc->pending[j].shot)
            j++;
        if (j == LENGTH(sc->pending)) {
            rm_log(1, RM_STR("em140: pending full"));
            break;
        }
        Burst *b = &sc->pending[j];
        b->shot = r;
        b->age = 0;
        b->fired = 0;
        b->yaw = f->yaw + r->angle;
        anchor(b->p, f, r->joint, r->offset);
        if (r->shell == 124) memcpy(b->p, f->target, sizeof b->p);
    }
    for (unsigned i = 0; i < LENGTH(sc->pending); i++) {
        Burst *b = &sc->pending[i];
        const Shot *r = b->shot;
        if (!r) continue;
        if (visible) {
            if (dot(r->velocity, r->velocity) == 0) draw(r->first, r->n, b->age, b->p, b->yaw);
            light(b->p, r->radius * (b->age < r->delay ? .54f : .9f),
                  b->age < r->delay ? 0x72cfff78 : 0xeaffffb4);
        }
        if (b->age >= r->delay && !b->fired) {
            b->fired = 1;
            launch(sc, b);
            if (dot(r->velocity, r->velocity) > 0) {
                b->shot = 0;
                continue;
            }
        }
        if (b->age >= r->delay + r->life) b->shot = 0;
    }
    for (unsigned i = 0; i < LENGTH(sc->effect); i++)
        if (sc->effect[i].event) sc->effect[i].age += dt;
    for (unsigned i = 0; i < LENGTH(effects); i++) {
        const Effect *e = &effects[i];
        if (e->move != move || prev >= e->frame || at < e->frame) continue;
        unsigned j = 0;
        while (j < LENGTH(sc->effect) && sc->effect[j].event)
            j++;
        if (j == LENGTH(sc->effect)) {
            rm_log(1, RM_STR("em140: particles full"));
            break;
        }
        Particle *b = &sc->effect[j];
        b->event = e;
        b->yaw = f->yaw;
        b->age = 0;
        anchor(b->p, f, e->joint, e->offset);
    }
    for (unsigned i = 0; i < LENGTH(sc->effect); i++) {
        Particle *b = &sc->effect[i];
        const Effect *e = b->event;
        if (!e) continue;
        unsigned alive = 0;
        for (unsigned j = e->first; j < e->first + e->n; j++)
            if (b->age < layers[j].delay + layers[j].life) alive++;
        if (!alive || ((move != e->move) && b->age > 90)) {
            b->event = 0;
            continue;
        }
        if (visible) {
            if (e->flags & 8 && e->move == move) anchor(b->p, f, e->joint, e->offset);
            draw(e->first, e->n, b->age, b->p, b->yaw);
        }
    }
    submit();
}
