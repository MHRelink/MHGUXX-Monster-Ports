#include "../registry.h"
#include "../summary.h"
#include <assert.h>
#include <stdio.h>

static Registry r;
static int load(const char *s) {
    return parse_registry(&r, s, (int)strlen(s));
}

int main(void) {
    assert(load("\xef\xbb\xbf# test\r\n\nanjanath-lab\t12000100\t180\tmh.modern\t1 \r\n"
                "stygian-zinogre 12000313 313 mh.legacy 8"));
    assert(r.count == 2 && r.hunts[0].star == 1 && r.hunts[1].star == 8);
    assert(ROWS == 2 && r.hunts[0].row == ERA_MODERN && r.hunts[1].row == ERA_LEGACY);
    assert(r.hunts[0].map_id == 17 && r.hunts[1].map_id == 17);
    uint8_t ext[369] = {0};
    const Hunt *h = &r.hunts[1];
    memcpy(ext + 12, &h->id, 4);
    memcpy(ext + 32, &h->species, 2);
    memcpy(ext + 100, &h->species, 2);
    ext[20] = 17;
    assert(quest_resource(h, ext, 369));
    ext[19] = 5;
    assert(!is_g_rank(ext)); // The earlier Stygian copy has a different reward tier.
    ext[46] = 4;
    ext[48] = 4;
    assert(is_g_rank(ext));
    RowText text;
    assert(row_text(&text, 1, 1, 1, 4, 3));
    assert(!strcmp(text.label, "旧时代怪物  1/4") && strstr(text.help, "3 项 G 级任务"));
    assert(strstr(text.help, "外传"));
    assert(row_text(&text, 1, 0, 0, 2, 0) && !strcmp(text.label, "新时代怪物  0/2"));
    assert(row_text(&text, 0, 0, 0, 1, 0) && !strstr(text.help, "G Rank"));
    assert(row_text(&text, 0, 1, 1, 1, 1) && strstr(text.help, "spin-offs"));
    assert(row_text(&text, 2, 1, 0, 0, 0) && !strcmp(text.label, "舊時代魔物") && strstr(text.help, "暫時"));
    for (unsigned lang = 0; lang < 3; ++lang) {
        assert(!row_text(&text, lang, 2, 0, 0, 0));
        for (unsigned row = 0; row < ROWS; ++row) {
            assert(row_text(&text, lang, row, 256, 256, 256));
            assert(strstr(text.label, "256/256"));
        }
    }
    assert(!row_text(&text, 0, 0, 2, 1, 0) && !row_text(&text, 1, 0, 0, 1, 2));
    assert(!quest_resource(h, ext, 368));
    assert(!quest_resource(h, NULL, 369));
    assert(!quest_resource(&r.hunts[0], ext, 369));
    ext[20] = 9;
    assert(!quest_resource(h, ext, 369));
    ext[20] = 17;
    ext[101] = 0; // Base Zinogre is not the 4G subspecies.
    assert(!quest_resource(h, ext, 369));
    ext[101] = 1;
    assert(load("one 12000312 313 mh.spinoff 8\n"
                "one 12000313 313 mh.spinoff 8\t23 \r\n"
                "one 12000314 313 mh.legacy 8 1\n"
                "two 12000315 257 mh.modern 1 199"));
    assert(r.count == 4 && r.hunts[0].map_id == 17 && r.hunts[2].map_id == 1 && r.hunts[3].map_id == 199);
    assert(r.hunts[0].row == ERA_LEGACY && h->row == ERA_LEGACY && r.hunts[2].row == ERA_LEGACY);
    assert(!quest_resource(h, ext, 369));
    ext[20] = 23;
    ext[21] = 1; // The adjacent byte is set in stock GU quest 11210.
    assert(quest_resource(h, ext, 369));
    ext[12] ^= 1;
    assert(!quest_resource(h, ext, 369));
    ext[12] ^= 1;
    ext[33] = 0;
    assert(!quest_resource(h, ext, 369));
    ext[33] = 1;
    assert(load("one 12000312 313 mh.legacy 8 99\none 12000313 313 mh.legacy 8 123\n"
                "two 12000314 257 mh.modern 3 101"));
    assert(!quest_resource(h, ext, 369));  // Day and night are distinct routes.
    ext[20] = 123;
    assert(quest_resource(h, ext, 369));
    const char *bad[] = {
        "# empty", "a 12000100 180 mh.modern 1\nb 12000100 180 mh.modern 1",
        "x 9999999 180 mh.modern 2", "x 42949672960 180 mh.modern 2",
        "x 12000100 4096 mh.modern 2", "x 12000100 180 mh.modern 0",
        "x 12000100 180 mh.modern 9", "x 12000100 180 mh.modern -1",
        "x 12000100 180 mh.other 1", "x 12000100 180 mh.spinoff 3 extra",
        "x 12000100 180 mh.legacy", "x/y 12000100 180 mh.legacy 2",
        "x 12000100 180 mh.legacy 2 0", "x 12000100 180 mh.legacy 2 255",
        "x 12000100 180 mh.legacy 2 100", "x 12000100 180 mh.legacy 2 200",
        "x 12000100 180 mh.legacy 2 017", "x 12000100 180 mh.legacy 2 17 3",
        "x 12000100 180 mh.legacy 2 -1", "x 12000100 180 mh.legacy 2 +1",
        "x 12000100 180 mh.legacy 2 4294967297", "x 12000100 180 mh.legacy 2 23a",
        "x 12000100 180 mh.spinoff 2 17\ny 12000100 258 mh.legacy 3 23",
    };
    for (size_t i = 0; i < sizeof bad / sizeof bad[0]; ++i) assert(!load(bad[i]));
    char inner[] = "x 12000100 180 mh.modern 2\0x";
    assert(!parse_registry(&r, inner, sizeof inner - 1));
    char many[16384];
    int used = 0;
    for (int i = 0; i < MAX_HUNTS + 1; ++i) {
        used += snprintf(many + used, sizeof many - used, "a %d 180 mh.spinoff 3\n", 12000000+i);
        if (i == MAX_HUNTS - 1) assert(load(many));
    }
    assert(!load(many));
    puts("registry, two eras, legacy aliases, limits and map identity OK");
}
