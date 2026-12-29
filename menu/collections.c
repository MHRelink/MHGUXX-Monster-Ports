// GU 1.4.0, Relink Runtime Mods ABI 17. Only the Hunters' Pub rank menu
// and the list of explicitly registered hunts are owned by this plugin.
#include "mod_native.h"
#include "registry.h"
#include "summary.h"
#include <stddef.h>
#include <stdio.h>

typedef uint32_t Word;
typedef RmCallHandle Call;
typedef const RmHostApi Api;
enum {
    PANEL = 0x3c, RANK_CURSOR = 0x134c, STAR_CURSOR = 0x1370,
    ENABLED = 0x116c, IDS = 0x1171, CHECKS = 0x115c, STAR_INDEX = 0x1178,
    SCRATCH = 0x1180, NONE = 255, PAGE_SIZE = 8,
};
static const Word widgets[8] = {8, 9, 10, 11, 12, 13, 14, 24};
static Api *host;
static Word base, scratch;
static const char *failure;
static Registry routes;
static uint8_t registered[MAX_HUNTS], g_rank[MAX_HUNTS];
static int resolved;

typedef struct {
    uint8_t stars[STARS], nstars;
    uint16_t counts[STARS];
    uint16_t total, done, g;
} Row;

typedef struct {
    Word panel;
    uint8_t native, language, selected;
    Row rows[ROWS];
    uint8_t visible[MAX_HUNTS];
} Board;
static Board board;

static Word row_addr(unsigned index) {
    return scratch + SCRATCH + (Word)(index * sizeof(RowText));
}

static Word arg(Call *c, int i) {
    Word v = 0;
    host->call_arg(host, c, i, &v);
    return v;
}
static Word word(Word at) {
    Word v = 0;
    host->guest_read_u32(host, at, &v);
    return v;
}
static uint8_t byte(Word at) {
    uint8_t v = 0;
    host->guest_read_bytes(host, at, &v, 1);
    return v;
}
static int put(Word at, const void *p, int len) {
    return host->guest_write_bytes(host, at, p, len) == 0;
}
static void w8(Word at, uint8_t v) { put(at, &v, 1); }
static void w16(Word at, uint16_t v) { put(at, &v, 2); }
static void w32(Word at, Word v) { put(at, &v, 4); }
static Word invoke(Word target, const Word *args, int n) {
    Word value = 0;
    host->guest_call(host, target, args, n, &value);
    return value;
}
#define GU(offset, ...) invoke(base + (offset), (const Word[]){__VA_ARGS__}, \
    (int)(sizeof((const Word[]){__VA_ARGS__}) / sizeof(Word)))

static int refresh_text(void) {
    RowText text[ROWS];
    for (unsigned i = 0; i < ROWS; ++i) {
        const Row *row = &board.rows[i];
        if (!row_text(&text[i], board.language, i, row->done, row->total, row->g)) return 0;
    }
    return put(row_addr(0), text, sizeof text);
}

// Defer this until the first counter operation: the plugin may load before
// any monster. Match the registered map even when quest numbers are reused.
static void resolve_routes(void) {
    if (resolved) return;
    resolved = 1;
    for (unsigned i = 0; i < routes.count; ++i) {
        const Hunt *h = &routes.hunts[i];
        if (!host->mod_loaded(host, h->owner)) continue;
        char buf[160];
        snprintf(buf, sizeof buf, "nativeNX/loc/quest/questData/questData_%u.ext", h->id);
        int n = 0;
        void *data = NULL;
        if (host->romfs_read(host, buf, &data, &n, 369) == 0) {
            registered[i] = (uint8_t)quest_resource(h, data, n);
            g_rank[i] = registered[i] && is_g_rank(data);
            host->asset_free(data);
        }
        snprintf(buf, sizeof buf, "%s %s quest=%u species=%u %s stars=%u map=%u",
                 registered[i] ? "route" : "ignore incompatible", h->owner, h->id, h->species,
                 row_keys[h->row], h->star, h->map_id);
        host->log(host, 1, buf);
    }
}

static void insert_quest(Call *c, Api *api, void *user) {
    (void)user;
    Word id = arg(c, 1);
    if (id >= 10000000) {
        resolve_routes();
        for (unsigned i = 0; i < routes.count; ++i) {
            if (routes.hunts[i].id == id && registered[i]) {
                // Keep the native resource preload, omit only the duplicate bucket entry.
                api->call_skip(api, c, 0);
                return;
            }
        }
    }
    api->call_next(api, c);
}

static int cleared(Word id) {
    Word save = word(base + 0x1897f78);
    return save && (GU(0x523da4, save + 1068, id) & 255);
}
static void cursor(Word ptr, uint8_t count, uint8_t selected) {
    GU(0x54edec, ptr, count, 1, 0);
    w16(ptr + 0x10, 0);
    w8(ptr + 13, selected < count ? selected : 0);
}

static void rebuild(Call *c, Api *api, void *user) {
    (void)user;
    // AFTER: GU has already initialized the five real rank slots.
    memset(&board, 0, sizeof board);
    board.selected = NONE;
    Word ui = arg(c, 0), panel = arg(c, 1);
    Word gc = word(base + 0x188ca48), mgr = word(base + 0x188ae38);
    if (!ui || panel != ui + PANEL || !gc || byte(gc + 76) != 7 || !mgr) return;
    uint8_t native = byte(ui + RANK_CURSOR + 14);
    if (native < 1 || native > 5) return;

    resolve_routes();
    unsigned installed = 0, visible = 0;
    for (unsigned i = 0; i < routes.count; ++i) {
        if (!registered[i]) continue;
        ++installed;
        const Hunt *h = &routes.hunts[i];
        if (!(GU(0x54af8c, h->id, 255, 0) & 255) || !GU(0x3ba50c, mgr, h->id)) continue;
        board.visible[i] = 1;
        Row *row = &board.rows[h->row];
        ++row->counts[h->star - 1];
        ++row->total;
        row->done += cleared(h->id);
        row->g += g_rank[i];
        ++visible;
    }
    if (!visible) return;
    for (int i = 0; i < ROWS; ++i) {
        Row *r = &board.rows[i];
        for (unsigned j = 0; j < STARS; ++j)
            if (r->counts[j]) r->stars[r->nstars++] = (uint8_t)j + 1;
    }
    uint8_t lang = byte(gc + 0xa5);
    board.language = lang == 8 ? 1 : lang == 7 ? 2 : 0;
    if (!refresh_text()) {
        api->log(api, 2, "Could not refresh the private collection labels");
        return;
    }
    board.native = native;
    board.panel = panel;
    cursor(ui + RANK_CURSOR, native + ROWS, byte(ui + RANK_CURSOR + 13));
    char buf[128];
    snprintf(buf, sizeof buf, "Pub native=%u visible=%u/%u star rows=%u,%u", native, visible,
             installed, board.rows[ERA_MODERN].nstars, board.rows[ERA_LEGACY].nstars);
    api->log(api, 1, buf);
    for (int i = 0; i < ROWS; ++i) {
        const Row *row = &board.rows[i];
        if (!row->total) continue;
        snprintf(buf, sizeof buf, "%s cleared=%u/%u G=%u", row_keys[i], row->done, row->total, row->g);
        api->log(api, 1, buf);
    }
}

static void open_stars(Word ui, uint8_t index) {
    const Row *row = &board.rows[index];
    Word panel = ui + PANEL;
    uint8_t ids[STARS], checks[STARS] = {0};
    memset(ids, 255, sizeof ids);
    for (unsigned i = 0; i < row->nstars; ++i) {
        ids[i] = row->stars[i] - 1;
        checks[i] = 2;
        for (unsigned j = 0; j < routes.count; ++j) {
            const Hunt *h = &routes.hunts[j];
            if (board.visible[j] && h->row == index && h->star == row->stars[i] && !cleared(h->id)) {
                checks[i] = 0;
                break;
            }
        }
    }
    w16(panel, 2);
    w8(panel + 0x59, 0);
    w8(panel + 0x60, row->nstars);
    put(panel + 0x61, ids, sizeof ids);
    put(panel + CHECKS, checks, sizeof checks);
    w8(panel + STAR_INDEX, 0);
    w32(ui + 0x1180, 0);
    cursor(ui + STAR_CURSOR, row->nstars, 0);
    board.selected = index;
}

static void hint(Word text) {
    Word palettes = word(base + 0x1899458);
    if (!palettes) return;
    Word palette = GU(0x55d2b4, palettes, 0);
    if (!palette) return;
    Word help = GU(0x65cb3c, palette, 4);
    if (!help) return;
    Word vtable = word(help);
    Word display = vtable ? word(vtable + 0x64) : 0;
    if (!display) return;
    GU(0x65e5bc, 4, 1, 1, 0, 0, 0);
    invoke(display, (Word[]){help, text, 0}, 3);
    w16(help + 0x5a, 0); // Let the next native row repaint its cached help.
}

static void update_rank(Call *c, Api *api, void *user) {
    (void)user;
    Word ui = arg(c, 0), panel = arg(c, 1);
    if (!board.panel || panel != board.panel || ui + PANEL != panel) {
        api->call_next(api, c);
        return;
    }
    board.selected = NONE;
    Word rank = ui + RANK_CURSOR;
    uint8_t before = byte(rank + 13), phase = byte(panel + 1);
    Word pad = word(base + 0x188c670);
    if (phase == 1 && pad && (word(pad + 0x6bfc) & 0x2000)) {
        if (before < board.native) {
            api->call_next(api, c);
            return;
        }
        uint8_t index = before - board.native;
        if (index < ROWS && board.rows[index].nstars) {
            open_stars(ui, index);
            GU(0x54f260, 1, 0x9a);
        } else {
            GU(0x54f260, 0, 3);
        }
        api->call_skip(api, c, 0);
        return;
    }
    // GU's own repeat, navigation, back and hint code should run. Supply a
    // private view for the extra cursor indices, never extend the five slots.
    uint8_t data[5 + 8] = {0};
    api->guest_read_bytes(api, panel + ENABLED, data, 10);
    memset(data + 5 + board.native, 6, 8 - board.native);
    w8(scratch + 1, phase);
    put(scratch + ENABLED, data, sizeof data);
    api->call_set_arg(api, c, 1, scratch);
    api->call_next(api, c);
    api->call_set_arg(api, c, 1, panel);
    w8(panel + 1, byte(scratch + 1));
    uint8_t after = byte(rank + 13);
    if ((phase == 0 || before != after) && after >= board.native && after < board.native + ROWS) {
        unsigned index = after - board.native;
        hint(row_addr(index) + offsetof(RowText, help));
    }
}

static void draw_rank(Call *c, Api *api, void *user) {
    (void)user;
    if (!board.panel || arg(c, 2) != board.panel + ENABLED || arg(c, 3) != board.panel + IDS) return;
    Word view = arg(c, 0), selected = arg(c, 1);
    if (!view) return;
    static const Word parts[] = {2, 4, 9, 14};
    for (unsigned i = 0; i < ROWS; ++i) {
        unsigned idx = board.native + i;
        Word group = widgets[idx];
        GU(0x56e538, view, group, board.rows[i].nstars ? 0xf4241u : 0xf426eu);
        GU(0x56e528, view, group, 1);
        for (unsigned j = 0; j < sizeof parts / sizeof parts[0]; ++j)
            GU(0x56e530, view, group, parts[j], 0);
        GU(0x56ea08, view, group, 3, row_addr(i));
        GU(0x56e530, view, group, 7, selected != idx);
        float shift = selected == idx ? -32.f : 0.f;
        Word args[] = {word(view + 0x24), group};
        api->guest_call_fp(api, base + 0x545a40, args, 2, &shift, 1, NULL, 0, NULL, NULL, NULL);
    }
}

static void draw_stars(Call *c, Api *api, void *user) {
    (void)user;
    if (!board.panel || board.selected >= ROWS || arg(c, 5) != board.panel + CHECKS) {
        api->call_next(api, c);
        return;
    }
    const Row *row = &board.rows[board.selected];
    Word view = arg(c, 0);
    Word saved[] = {arg(c, 2), arg(c, 3), arg(c, 4), arg(c, 6)};
    const int slots[] = {2, 3, 4, 6};
    const Word values[] = {1, 0, row->nstars, 0};
    for (unsigned i = 0; i < 4; ++i) api->call_set_arg(api, c, slots[i], values[i]);
    api->call_next(api, c);
    // Arguments 4 and 6 live on the caller's stack.
    for (unsigned i = 0; i < 4; ++i) api->call_set_arg(api, c, slots[i], saved[i]);
    Word messages = word(base + 0x1899220);
    if (!messages || !view) return;
    for (unsigned i = 0; i < row->nstars; ++i) {
        Word key = word(base + 0x16351b8 + 4u * (row->stars[i] - 1));
        Word text = GU(0x55bc4c, messages, 2, key);
        if (text) GU(0x56ea08, view, widgets[i], 2, text);
    }
}

static unsigned fill(Word panel, Word category, Word page, Word clear) {
    Word mgr = word(base + 0x188ae38);
    const Row *row = &board.rows[board.selected];
    uint8_t slot = byte(panel + STAR_INDEX);
    if (!mgr || category > 7 || slot >= row->nstars) return 0;
    unsigned star = row->stars[slot], count = row->counts[star - 1];
    if (clear) {
        static const uint8_t blank[4096] = {0};
        put(clear + 92, blank, sizeof blank);
    }
    Word ids[PAGE_SIZE] = {0}, resources[PAGE_SIZE] = {0};
    uint8_t flags[PAGE_SIZE * 2] = {0};
    unsigned n = 0, offset = (page & 0xffff) * PAGE_SIZE;
    for (unsigned i = 0; i < routes.count && n < PAGE_SIZE; ++i) {
        const Hunt *h = &routes.hunts[i];
        if (!board.visible[i] || h->row != board.selected || h->star != star) continue;
        if (offset) { --offset; continue; }
        Word resource = GU(0x3ba50c, mgr, h->id);
        if (!resource) continue;
        ids[n] = h->id;
        resources[n] = resource;
        flags[n] = 1;
        flags[n + PAGE_SIZE] = (uint8_t)cleared(h->id);
        ++n;
    }
    w16(panel + 10, 0);
    put(panel + 12, ids, sizeof ids);
    put(panel + 56, resources, sizeof resources);
    put(panel + 4428, flags, sizeof flags);
    w16(panel + 10, (uint16_t)n);
    if (!page && !n) return 0;
    return count;
}

static int owns(Word panel) {
    return panel && board.panel == panel && board.selected < ROWS;
}
static void enter_list(Call *c, Api *api, void *user) {
    (void)user;
    Word panel = arg(c, 1);
    if (owns(panel) && arg(c, 0) + PANEL == panel) {
        unsigned n = fill(panel, arg(c, 2), 0, 0);
        char msg[128];
        snprintf(msg, sizeof msg, "open %s total=%u first=%u", row_keys[board.selected], n,
                 n ? word(panel + 12) : 0);
        api->log(api, 1, msg);
        api->call_skip(api, c, n != 0);
    } else api->call_next(api, c);
}
static void list_page(Call *c, Api *api, void *user) {
    (void)user;
    Word panel = arg(c, 1);
    if (owns(panel) && arg(c, 3) != 1) {
        unsigned n = fill(panel, byte(panel + 7), arg(c, 2), arg(c, 4) ? 0 : arg(c, 0));
        api->call_skip(api, c, n);
    } else api->call_next(api, c);
}

static const struct {
    Word offset;
    int phase;
    RmHookFn handler;
} hooks[] = {
    {0x3bb318, RM_HOOK_AROUND, insert_quest},
    {0x783074, RM_HOOK_AFTER, rebuild},
    {0x7838c0, RM_HOOK_AROUND, update_rank},
    {0x616164, RM_HOOK_AFTER, draw_rank},
    {0x616574, RM_HOOK_AROUND, draw_stars},
    {0x784b6c, RM_HOOK_AROUND, enter_list},
    {0x54b994, RM_HOOK_AROUND, list_page},
};

RM_NATIVE_EXPORT uint32_t rmod_abi_min(void) { return 17; }
RM_NATIVE_EXPORT uint32_t rmod_abi_max(void) { return 17; }
RM_NATIVE_EXPORT const char *rmod_last_error(void) { return failure; }
RM_NATIVE_EXPORT void rmod_shutdown(void) {
    if (scratch) host->guest_free(host, scratch);
    scratch = 0;
}

RM_NATIVE_EXPORT int rmod_init(Api *api) {
    failure = "Hunt Collections requires Relink native ABI 17";
    if (!api || api->version != 17 || !RM_HOST_HAS_FIELD(api, game_base) ||
        !api->game_base || !api->hook_add_addr || !api->hook_remove || !api->call_arg ||
        !api->call_set_arg || !api->call_next || !api->call_skip || !api->guest_alloc ||
        !api->guest_free || !api->guest_read_bytes || !api->guest_read_u32 || !api->guest_write_bytes ||
        !api->guest_call || !api->guest_call_fp || !api->asset_read || !api->asset_free ||
        !api->romfs_read || !api->mod_loaded || !api->log) return -1;
    host = api;
    base = api->game_base(api);
    if (!base) return -1;
    failure = "Missing or invalid hunts.tsv; no menu hooks installed";
    int size = 0;
    void *data = NULL;
    if (api->asset_read(api, "hunts.tsv", &data, &size)) return -1;
    int valid = parse_registry(&routes, data, size);
    api->asset_free(data);
    if (!valid) return -1;

    failure = "Could not reserve the private rank view";
    scratch = host->guest_alloc(host, SCRATCH + ROWS * sizeof(RowText));
    if (!scratch) return -1;
    int handles[sizeof hooks / sizeof hooks[0]];
    for (unsigned i = 0; i < sizeof hooks / sizeof hooks[0]; ++i) {
        if (api->hook_add_addr(api, base + hooks[i].offset, hooks[i].phase, 0,
                               hooks[i].handler, NULL, 0, &handles[i])) {
            while (i) api->hook_remove(api, handles[--i]);
            rmod_shutdown();
            failure = "Missing GU 1.4.0 counter entry; removed collection hooks";
            return -1;
        }
    }
    failure = NULL;
    api->log(api, 1, "Hunt Collections ready (private Pub menu, ABI 17)");
    return 0;
}
