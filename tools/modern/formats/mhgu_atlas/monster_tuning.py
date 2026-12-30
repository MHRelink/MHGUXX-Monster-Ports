"""Disk layout helpers only."""
import struct
STATUS = {0: "毒", 1: "睡眠", 2: "麻痹", 3: "眩晕", 4: "减气", 5: "骑乘", 6: "跳跃（Jump）", 7: "捕获", 8: "爆破"}
class Sections:
    """Follow the serializer cursor, preserving bounds for fields without names."""
    def __init__(self, raw):
        self.raw = raw
        self.pos = 0
        self.rows = []

    def take(self, name, size, meaning="结构已定位，字段用途待核实"):
        at = self.pos
        if size < 0 or at + size > len(self.raw):
            raise ValueError(f"{name} 自 {at:#x} 的 {size} 字节超出 {len(self.raw)}")
        if size:
            self.rows.append((name, at, size, meaning))
        self.pos += size
        return at

    def u32(self):
        return struct.unpack_from("<I", self.raw, self.pos)[0]

    def finish(self):
        if self.pos != len(self.raw):
            raise ValueError(f"逐段读取终点 {self.pos:#x} 与成员长度 {len(self.raw):#x} 不符")


def _tune_layout(raw):
    s = Sections(raw)
    s.take("header", 56, "版本、分段数量及省略标记")
    s.take("base_hp", 4, "基础体力")
    s.take("parts", 80, "八组部位怯硬、破坏与猎虫精华参数")
    s.take("object_108", raw[8])
    s.take("hit_0", 80, "默认肉质表")
    if raw[18] == 0:
        s.take("hit_1", 80, "备用肉质表，按怪物行为选择行")
    for index, length in ((9, 32), (10, 16), (11, 12)):
        if index == 9:
            s.take("count_9", raw[index] * length, "视线配置。闪光接收读取 +0x10/+0x14 的高度、+0x1C/+0x1E 的角度范围")
        else:
            s.take(f"count_{index}", raw[index] * length)
    for parent_flags, entry_flag, length in (
        ((19,), 20, 16), ((19,), 21, 28),
        ((22, 23), 24, 16), ((22, 23), 25, 32), ((22, 23), 26, 40),
        ((22, 27), 28, 16), ((22, 27), 29, 32), ((22, 27), 30, 32),
        ((22, 31), 32, 16), ((22, 31), 33, 32), ((), 34, 124), ((), 35, 4),
    ):
        if all(raw[p] == 0 for p in (*parent_flags, entry_flag)):
            s.take(f"flag_{entry_flag}", length)
    if raw[12]:
        s.take("object_148_header", 2)
        for idx in range(raw[13]):
            s.take(f"object_148_series_{idx}", 6 + 2 * s.u32())
        s.take("object_148_tail", raw[14] * 4)
    for idx, length in enumerate((16, 12, 12, 12, 12, 12, 12, 12, 14)):
        if raw[36 + idx] == 0:
            desc = "捕获积蓄与五组体力百分比" if idx == 7 else STATUS[idx] + "耐性"
            s.take(f"status_{idx}", length, desc)
    if raw[45] == 0:
        for flag in range(46, 50):
            if raw[flag] == 0:
                if flag == 47:
                    s.take("flag_47", 6, "闪光持续时间的三个状态值（s16 帧）")
                else:
                    s.take(f"flag_{flag}", 6)
    s.take("count_15", raw[15] * 24)
    if raw[50] == 0:
        s.take("flag_50", 144)
    if raw[51] == 0:
        s.take("flag_51", 12)
    s.take("count_16", raw[16] * 36)
    s.take("count_17", raw[17] * 36)
    if raw[52] == 0:
        s.take("flag_52", 128)
    s.take("tail", 20)
    s.finish()
    return s.rows


def _base_layout(raw):
    s = Sections(raw)
    s.take("header", 21, "版本及分段计数")
    s.take("base", 12, "BaseScale、Size、Rank、Nando、SpDieDamageType、DamageOnBit")
    s.take("object_184", 1)
    s.take("offsets", 20, "飞行、游泳、天花板和潜行偏移")
    for count_at, stride, one in (
        (20, 1, True), (17, 52, False), (18, 52, True), (15, 64, True),
        (16, 12, True), (19, 4, True), (10, 28, False), (8, 2, False),
        (12, 28, False), (13, 32, False), (11, 2, False), (14, 2, False),
    ):
        count = int(bool(raw[count_at])) if one else raw[count_at]
        s.take(f"header_{count_at}", count * stride)
    for idx in range(raw[9]):
        s.take(f"object_124_series_{idx}", 4 + 44 * s.u32() + 13)
    s.finish()
    return s.rows


def _base_parts_layout(raw):
    s = Sections(raw)
    s.take("header", 24, "版本及分段计数")
    s.take("object_156_208", 53)
    for i, stride in enumerate((4, 13, 12, 16, 15, 24, 4, 5, 4)):
        s.take(f"header_{8 + i}", raw[8 + i] * stride)
    s.take("object_208_series", raw[76] * 4)
    s.finish()
    return s.rows
