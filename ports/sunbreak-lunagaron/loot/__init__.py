"""em133_00 Master Rank reward pools, mapped to unmodified GU inventory IDs."""
from pathlib import Path
import struct

from params.inputs import tables

QUEST_REWARDS = "data/define/quest/system/questrewardsystem/"
INPUTS = dict(
    lots="data/system/rewardsystem/lottable/monsterlottabledata_mr.user.2",
    parts="enemy/em133/00/user_data/em133_00_parts_break_reward_data.user.2",
    drops="enemy/em133/00/user_data/em133_00_drop_item_info_data.user.2",
    quests=QUEST_REWARDS + "questdataforrewarddata_mr.user.2",
    common=QUEST_REWARDS + "rewardidlottabledata_mr.user.2",
)
# I_####_Name -> retail GU IDs.
ITEMS = {2302: 1145, 2303: 1147, 2304: 441, 2305: 1151, 2306: 467,
         2307: 1149, 2308: 1154, 1007: 2129, 2361: 417, 2360: 416, 2367: 437,
         2366: 435, 2004: 355, 2805: 343, 1037: 342, 1034: 350}


def _pool(row, name="", group=0):
    prefix = name + "Reward" if name else ""
    fields = [row[f"_{prefix}{suffix}List"] for suffix in ("Probability", "Num", "ItemId")]
    lot = []
    for chance, count, item in list(zip(*fields, strict=True))[10 * group:10 * (group + 1)]:
        if (chance, count, item) == (0, 0, 0x04000000):
            continue
        gu = ITEMS[item - 0x04100000]
        if not (1 <= chance <= 100 and 1 <= count <= 99 and 1 <= gu <= 2990):
            raise ValueError(f"Invalid {name} reward")
        lot.append([chance, count, gu])
    if sum(w for w, _, _ in lot) != 100:
        raise ValueError(f"Expected 100% for {name} group {group}")
    return lot


def _common(data):
    root, quests = data["quests"]
    quest, = (quests[i] for i in root["_Param"] if quests[i]["_QuestNumber"] == 315429)
    index = quest["_CommonMaterialRewardTableIndex"]
    root, lots = data["common"]
    lot, = (lots[i] for i in root["_Param"] if lots[i]["_Id"] == index)
    if (index != 330021 or lot["_LotRule"] != 4 or quest["_TargetRewardAddNum"]
            or quest["_AdditionalTargetRewardTableIndex"] or quest["_CommonMaterialAddNum"]
            or any(quest["_AdditionalQuestRewardTableIndex"]) or quest["_ClothTicketIndex"]):
        raise ValueError("Unexpected MR4 quest material rewards")
    return _rem(_pool(lot))


def _rem(lot):
    out = bytearray(184)
    struct.pack_into("<fIBB", out, 0, 1.0, 1, 1, len(lot))
    for i, (chance, count, item) in enumerate(lot):
        struct.pack_into("<HBB", out, 24 + 4 * i, item, count, chance)
    out[27 + 4 * len(lot)] = 255
    return bytes(out)


def _hagi(body, shiny):
    # GU rHagi stores 15 terminators in its declared count and pads to 80 rows.
    slots = bytearray([255] * 21)
    rows = []
    for slot, lot in ((0, body), (9, shiny)):
        slots[slot] = len(rows)
        rows.extend(lot)
        rows.append((255, 255, 0))
    count = 15 + len(body) + len(shiny)
    rows.extend([(255, 255, 0)] * (80 - len(rows)))
    return bytes([3, 1, 18, 20, count]) + slots + b"".join(struct.pack("<BBH", *r) for r in rows)


def build(run: Path, stem: str) -> dict:
    """For the controller, SpeciesAssets.encode(extra=...) and emit_quest(main_reward=...)."""
    data = dict(tables(Path(run) / "loot", INPUTS))
    root, entries = data["lots"]
    row, = (entries[i] for i in root["_Param"]
            if entries[i]["_EmTypes"] == 133 and entries[i]["_QuestRank"] == 2)
    drops, drop_records = data["drops"]
    ordinary = {drop_records[j]["EnemyRewardPopType"] for i in drops["EnemyDropItemTableDataTbl"]
                for j in drop_records[i]["EnemyDropItemInfoList"]}
    if (row["_EnemyRewardTypeList"] != [1, 0, 0] or ordinary != {4}
            or drops["MarionetteRewardPopType"] != 5):
        raise ValueError("Expected Lunagaron body only and separate ordinary and riding drops")
    hagi = _hagi(_pool(row, "Hagitori"), _pool(row, "Drop", row["_DropRewardTypeList"].index(4)))
    extra = {46 + rank: (rf"enemy\hagi\hagi_s{rank}_{stem}", 0x33A84E14, hagi)
             for rank in range(5)}
    rewards = [dict(slot=0, parts=0, items=_pool(row, "Capture"))]
    parts, records = data["parts"]
    conditions = {records[i]["_BrokenPartsType"]: records[i] for i in parts["EnemyPartsBreakRewardInfos"]}
    for slot, kind, mask, stage, any_part in ((1, 1, 1, 2, False), (2, 6, 12, 1, True),
                                              (3, 11, 32, 1, False)):
        rule = conditions[kind]
        targets = [records[i] for i in rule["PartsBreakConditionList"]]
        if (rule["_ConditionType"] != int(any_part)
                or sum(1 << r["_PartsGroup"] for r in targets) != mask
                or {r["_PartsBreakLevel"] for r in targets} != {stage}):
            raise ValueError(f"Unexpected em133 break reward condition {kind}")
        index = row["_PartsBreakList"].index(kind)
        bonus = dict(slot=slot, parts=mask, items=_pool(row, "PartsBreak", index))
        if stage > 1:
            bonus["min_stage"] = stage
        if any_part:
            bonus["any_part"] = True
        rewards.append(bonus)
    return dict(extra=extra, main_reward=_rem(_pool(row, "Target")),
                common_reward=_common(data), rewards=rewards)
