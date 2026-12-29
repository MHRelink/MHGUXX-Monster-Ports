// The Pub keeps native clear flags. No separate save or persistent counter.
#pragma once
#include "registry.h"
#include <stdio.h>
#include <string.h>

typedef struct {
    char label[64];
    char help[192];
} RowText;

static int row_text(RowText *out, unsigned lang, unsigned index,
                    unsigned done, unsigned total, unsigned g_rank) {
    static const char *const labels[3][ROWS] = {
        {"New Era Monsters", "Old Era Monsters"},
        {"新时代怪物", "旧时代怪物"},
        {"新時代魔物", "舊時代魔物"},
    };
    static const char *const descriptions[3][ROWS] = {
        {"Main series from World onward.", "Earlier games and spin-offs."},
        {"世界及之后的正传怪物任务。", "世界之前的正传及外传怪物任务。"},
        {"世界及之後的正傳魔物任務。", "世界之前的正傳及外傳魔物任務。"},
    };
    static const char *const empty[3] = {
        "No quests available.", "暂时没有可承接的任务。", "暫時沒有可承接的任務。"
    };
    if (lang >= 3 || index >= ROWS || done > total || g_rank > total || total > MAX_HUNTS) return 0;
    const char *label = labels[lang][index], *description = descriptions[lang][index];
    memset(out, 0, sizeof *out);
    int a, b;
    if (!total) {
        a = snprintf(out->label, sizeof out->label, "%s", label);
        b = snprintf(out->help, sizeof out->help, "%s", empty[lang]);
    } else {
        a = snprintf(out->label, sizeof out->label, "%s  %u/%u", label, done, total);
        static const char *const count[3] = {
            "%s\r\nCleared %u of %u.", "%s\r\n已完成 %u/%u。", "%s\r\n已完成 %u/%u。"
        };
        static const char *const with_g[3] = {
            "%s\r\nCleared %u of %u.  G Rank (%u)",
            "%s\r\n已完成 %u/%u。含 %u 项 G 级任务。",
            "%s\r\n已完成 %u/%u。含 %u 項 G 級任務。"
        };
        b = g_rank ? snprintf(out->help, sizeof out->help, with_g[lang], description, done, total, g_rank)
                   : snprintf(out->help, sizeof out->help, count[lang], description, done, total);
    }
    return a > 0 && (size_t)a < sizeof out->label && b > 0 && (size_t)b < sizeof out->help;
}
