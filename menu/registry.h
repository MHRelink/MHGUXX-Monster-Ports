// Routing table. This never registers content or edits a monster's manifest.
#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum { ERA_MODERN, ERA_LEGACY, ROWS, STARS = 8, MAX_HUNTS = 256, OWNER_SIZE = 64 };
static const char *const row_keys[ROWS] = {"mh.modern", "mh.legacy"};

typedef struct {
    char owner[OWNER_SIZE];
    uint32_t id;
    uint16_t species;
    uint8_t row, star, map_id;
} Hunt;

typedef struct {
    Hunt hunts[MAX_HUNTS];
    unsigned count;
} Registry;

static int number(const char *s, unsigned min, unsigned max, unsigned *out) {
    unsigned value = 0;
    if (!*s) return 0;
    for (; *s; ++s) {
        if (*s < '0' || *s > '9') return 0;
        unsigned digit = (unsigned)(*s - '0');
        if (digit > max || value > (max - digit) / 10u) return 0;
        value = value * 10u + digit;
    }
    *out = value;
    return value >= min;
}

static int add_line(Registry *r, char *line) {
    const char *seps = " \t\r";
    char *fields[5];
    char *p = line + strspn(line, seps);
    if (!*p || *p == '#') return 1;
    if (r->count == MAX_HUNTS) return 0;
    for (int i = 0; i < 5; ++i) {
        if (!*p) return 0;
        fields[i] = p;
        p += strcspn(p, seps);
        if (*p) *p++ = 0;
        p += strspn(p, seps);
    }
    // v1.2's five fields always described a Tower quest. Only an explicit
    // sixth field can route a different map. Day IDs 1..99 gain 100 at night.
    unsigned q, species, stars, map_id = 17;
    if (*p) {
        char *map = p;
        p += strcspn(p, seps);
        if (*p) *p++ = 0;
        if (p[strspn(p, seps)] || *map == '0' || !number(map, 1, 199, &map_id) || map_id == 100)
            return 0;
    }
    if (strlen(fields[0]) >= OWNER_SIZE ||
        strspn(fields[0], "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-") != strlen(fields[0]) ||
        !number(fields[1], 10000000, 99999999, &q) || !number(fields[2], 1, 4095, &species) ||
        !number(fields[4], 1, STARS, &stars)) return 0;
    unsigned row;
    if (!strcmp(fields[3], row_keys[ERA_MODERN])) row = ERA_MODERN;
    else if (!strcmp(fields[3], row_keys[ERA_LEGACY]) || !strcmp(fields[3], "mh.spinoff"))
        row = ERA_LEGACY;
    else return 0;
    for (unsigned i = 0; i < r->count; ++i)
        if (r->hunts[i].id == q) return 0;
    Hunt *h = &r->hunts[r->count++];
    strcpy(h->owner, fields[0]);
    h->id = q;
    h->species = (uint16_t)species;
    h->row = (uint8_t)row;
    h->star = (uint8_t)stars;
    h->map_id = (uint8_t)map_id;
    return 1;
}

// The SDK returns byte buffers, not C strings. Reject malformed tables in full
// before installing any hooks so the normal Hub entries remain available.
static int parse_registry(Registry *r, const char *data, int size) {
    r->count = 0;
    if (!data || size < 1 || size > 32768 || memchr(data, 0, (size_t)size)) return 0;
    const char *end = data + size;
    if (size >= 3 && memcmp(data, "\xef\xbb\xbf", 3) == 0) data += 3;
    while (data < end) {
        const char *stop = memchr(data, '\n', (size_t)(end - data));
        if (!stop) stop = end;
        char line[192];
        size_t n = (size_t)(stop - data);
        if (n >= sizeof line) return 0;
        memcpy(line, data, n);
        line[n] = 0;
        if (!add_line(r, line)) return 0;
        if (stop == end) break;
        data = stop + 1;
    }
    return r->count != 0;
}

static int quest_resource(const Hunt *h, const void *data, int size) {
    if (!data || size != 369) return 0;
    const uint8_t *p = data;
    uint32_t q;
    uint16_t species, target;
    memcpy(&q, p + 12, sizeof q);
    memcpy(&species, p + 32, sizeof species);
    memcpy(&target, p + 100, sizeof target);
    // +21 is independent of the map byte (for example, GU quest 11210).
    return q == h->id && p[20] == h->map_id && species == h->species && target == species;
}

// Only inspect a resource already matched against its quest and species.
// Menu stars and the battle level alone are not enough to determine G rank.
static int is_g_rank(const uint8_t *ext) {
    return ext[19] == 5 && ext[46] == 4 && ext[48] == 4;
}
