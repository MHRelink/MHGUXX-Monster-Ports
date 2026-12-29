static int tracing;
static RmMonsterPoseV1 pose;
static RmMonsterWorldV1 world;
static void trace_init(void) {
    rm_setting_bool(RM_STR("hunt_trace"), RM_STR("mods"), RM_STR("hunt_trace"), RM_STR("Hunt log"),
                    RM_STR("Write combat and camera samples to the local host log"), 0);
}
static void trace_hunt(const RmMonsterViewV2 *v) {
    static unsigned tick;
    const RmMonsterFrameV1 *f = &v->base;
    if (f->flags & RM_MONSTER_SPAWN) tracing = rm_config_get_bool(RM_STR("hunt_trace")) > 0;
    if (!tracing || (++tick % 10 && !f->damage && !(f->flags & RM_MONSTER_ENTRY))) return;
    world.size = sizeof world;
    world.version = 1;
    if (rm_monster_world_v1(&world)) return;
    const float *p = world.hunter[0], *a = f->position;
    float best = 1e20f;
    static const unsigned body[] = {3, 11, 14, 16, 18, 20, 22, 37, 40, 45, 49, 53};
    for (unsigned j = 0; j < sizeof body / sizeof *body; j++) {
        const float(*m)[3] = rm_monster_pose_joint(&pose, body[j]);
        if (!m) continue;
        float x = m[3][0] - p[0], y = m[3][1] - p[1] - 100, z = m[3][2] - p[2];
        float dist = x * x + y * y + z * z;
        if (dist < best) {
            best = dist;
            a = m[3];
        }
    }
    int raw[] = {tick,
                 f->move,
                 f->sample,
                 f->hp,
                 f->max_hp,
                 f->damage,
                 f->flags,
                 v->hunter_hp,
                 v->hunter_action >> 16,
                 v->hunter_action & 65535,
                 p[0],
                 p[2],
                 a[0],
                 a[2],
                 a[1] - p[1],
                 pose.target[0] - pose.eye[0],
                 pose.target[2] - pose.eye[2],
                 f->position[0],
                 f->position[2],
                 f->yaw,
                 f->open_channels};
    char buf[300] = "em140: tick";
    int n = 11;
    for (unsigned j = 0; j < sizeof raw / sizeof *raw; j++) {
        int value = raw[j];
        buf[n++] = ' ';
        if (value < 0) buf[n++] = '-';
        unsigned x = value < 0 ? 0u - (unsigned)value : (unsigned)value;
        char rev[10];
        int k = 0;
        do {
            rev[k++] = '0' + x % 10;
            x /= 10;
        } while (x);
        while (k)
            buf[n++] = rev[--k];
    }
    rm_log(0, buf, n);
}
