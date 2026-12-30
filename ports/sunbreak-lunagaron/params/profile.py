"""Switch em133_00, solo MR4 hunt 315429, mapped to Relink's GU arena."""
from pathlib import Path
import json
import struct
import sys

if __package__:
    from .inputs import ROOT, tables, inputs, REGISTRY, TypeRegistry
else:
    from inputs import ROOT, tables, inputs, REGISTRY, TypeRegistry
from species_pack import native_parameters
from sunbreak import RcolFile
from file_handlers.rsz.inspection import scalar, type_name

sys.path.insert(0, str(ROOT / "06_tools/mhgu_atlas"))
from monster_tuning import _base_layout, _base_parts_layout, _tune_layout

# Each entry is the RCOL request group's (shape._Meat, request._Group).
BODY = {5: (0, 0), 6: (5, 6), 7: (2, 2), 8: (2, 3), 9: (3, 4),
        10: (1, 1), 11: (6, 7), 12: (4, 5)}
# -1 selects the ordinary row for this damage slot. The middle head uses
# RM_ACTION_HIT_ZONE(slot=0, part.value=7) after RM_CONTROL_ZONES.
ALT_ROWS = ((-1,) * 7, (7, -1, -1, 3, 4, -1, -1), tuple(range(7)))
TARGET_HP = 36480
HEAD_SECOND = 4104
ICE_LIMITS = (5320, 6460, 8360, 10260)
RAGE_LIMIT = 1200
RAGE_FRAMES = 7200
STAMINA_MAX = 1000
TIRED_FRAMES = 3600
EXHAUST_PENALTY = 150
CAPTURE_PERCENT = 12
ENCOUNTER = dict(attack=9.75, defense=1.0, flash=[600, 420, 240, 180],
                 pitfall=[600, 480, 360, 240, 180], shock=[480, 360, 240, 180])

# The native arena is generated from q0010334. No additional GU multipliers
# are desired for this monster, which already uses MR solo thresholds.
GU_PART_RATE = 1.25
GU_STUN_RATE = 1.20
GU_STAMINA_RATE = 1.25
QUEST = 315429
BASE = "enemy/em133/00/"
PATHS = {key: BASE + "user_data/em133_00_" + key + ".user.2"
         for key in ("database", "datatune", "meat_data", "anger_data",
                     "stamina_data", "condition_damage_data", "parts_break_data")}
PATHS.update(
    unique="enemy/em133/common/user_data/em133_unique_data.user.2",
    actions="enemy/em133/common/user_data/em133_action_param_data.user.2",
    quest="quest/questdata/normalquestdata_mr.user.2",
    enemy="quest/questdata/normalquestdataforenemy_mr.user.2",
    rates="enemy/user_data/system_difficulty_rate_data.user.2",
    presets="enemy/user_data/system_condition_damage_preset_data.user.2",
)


def check_body(run):
    src = BASE + "collision/em133_00_colliders.rcol.20"
    path = Path(run) / "input" / src
    if not path.exists():
        path = inputs(run, [src])[src]
    c = RcolFile()
    c.type_registry = TypeRegistry(str(REGISTRY))
    if not c.read(path.read_bytes(), file_version=20):
        raise ValueError("Expected em133_00 RCOL20")
    doc = c.rsz
    first = len(c.request_sets)
    found = {}
    for order, request in enumerate(c.request_sets):
        group = request.info.group_index
        count = len(c.groups[group].shapes)
        if group >= 5:  # push, trap, riding and reaction sensors have separate roles
            index = doc.object_table[order]
            if not type_name(doc, index).endswith(".EmHitDamageRSData"):
                raise ValueError("Expected body damage request")
            part = scalar(dict(doc.parsed_elements[index]))["_Group"]
            zones = {doc.parsed_elements[i]["_Meat"].value
                     for i in doc.object_table[first:first + count]}
            zone, = zones
            found[group] = (zone, part)
        first += count
    if first != len(doc.object_table) or found != BODY:
        raise ValueError(f"Unexpected Lunagaron contact map {found}")


def quest_rates(data):
    def row(table):
        root, records = data[table]
        match, = [records[i] for i in root["_Param"] if records[i]["_QuestNo"] == QUEST]
        return match

    quest, enemy = row("quest"), row("enemy")
    if (quest["_TgtEmType"] != [133, 0] or quest["_BossEmType"][0] != 133
            or quest["_EnemyLv"] != 3 or enemy["_SubType"][0] != 0
            or enemy["_IndividualType"][0] != 0 or enemy["_Scale"][0] != 100):
        raise ValueError("Expected normal solo MR Lunagaron")
    root, records = data["rates"]

    def rate(group):
        idx = enemy[f"_{group}Tbl"][0]
        return records[root[f"_{group}RateTableList"][idx]]

    return (round(rate("Vital")["_VitalRate"], 5), rate("Attack")["_AttackRate"],
            round(rate("Parts")["_PartsVitalRate"], 5), rate("Other"),
            quest["_EnemyLv"], enemy["_StaminaTbl"][0])


def physiology(data):
    tune, r = data["datatune"]
    vital, attack, part_rate, other, rank, stamina_index = quest_rates(data)
    meat, m = data["meat_data"]
    zones = []
    names = ("_Slash", "_Strike", "_Shell", "_Fire", "_Water", "_Ice", "_Elect", "_Dragon", "_Piyo")
    for entry in meat["_MeatContainer"][:7]:
        # GU adds exhaust as a tenth column. Sunbreak uses a global meter.
        zones.append([[m[i][k] for k in names] + [100] for i in m[entry]["_MeatGroupInfo"]])
    if any(len(rows) != 3 for rows in zones):
        raise ValueError("Expected three authored meat states per zone")
    parts = [r[i] for i in tune["_enemyPartsData"][:8]]
    breaks = {}
    for idx in tune["_enemyPartsBreakDataList"]:
        part = r[idx]
        rows = [r[i] for i in part["_PartsBreakDataList"]]
        if [row["_BreakLevel"] for row in rows] != list(range(1, len(rows) + 1)):
            raise ValueError("Unexpected break levels")
        breaks[part["_PartsGroup"]] = [row["_Vital"] for row in rows]
    effects, e = data["parts_break_data"]
    if (tune["_enemyPartsLossDataList"] or effects["_PartsLossGroupDataList"]
            or any(p["_MasterVital"] != -1 for p in parts)
            or set(breaks) != {0, 2, 3, 5}):
        raise ValueError("Wrong part profile or severable variant")
    model_breaks = {}
    for idx in effects["_PartsBreakGroupDataList"]:
        group = e[idx]
        for cond in group["_ConditionPartsBreakDataList"]:
            if e[cond]["_ConditionId"] == 0:
                model_breaks[group["_PartsGroup"]] = [e[i]["_PartsConditionId"]
                                                    for i in e[cond]["_PartsBreakDataList"]]
    if {k: len(v) for k, v in model_breaks.items()} != {k: len(v) for k, v in breaks.items()}:
        raise ValueError("Inconsistent damage vs model break counts")
    multi, = tune["_enemyMultiPartsVitalDataList"]
    if not all(r[r[multi]["_EnablePartsData"][0]]["_EnableParts"][:8]):
        raise ValueError("Ice release needs the original multi-part eligibility")
    ice = [round(r[i]["_Vital"] * part_rate) for i in r[multi]["_MultiPartsVitalData"]]
    unique, u = data["unique"]
    anger, a = data["anger_data"]
    stamina, s = data["stamina_data"]
    stamina_row = s[stamina["_dataInfo"][stamina_index]]
    point, = stamina_row["_stPointArray"]
    actions, ac = data["actions"]
    category, = [ac[i] for i in actions["_actionCategoryInfoList"] if ac[i]["_actCategory"] == 4]
    costs = {ac[k]["_actionNo"]: ac[k]["_subStaminaPoint"] for k in category["_actionInfoList"]}
    return dict(
        quest=QUEST, hp=round(tune["_masterHpVital"] * vital), part_rate=part_rate,
        scale=round(data["database"][0]["baseScale"], 6), attack=attack, defense=other["_DefenseRate"],
        capture=round(tune["_CaptureMasterLevelHpVitalRate"]),
        dying=round(tune["_DyingMasterClassHpVitalRate"]),
        body=BODY, zones=zones, alt_rows=ALT_ROWS, parts=[p["_Vital"] for p in parts],
        extract=[(1, 3, 2, 0)[p["_ExtractiveType"]] for p in parts],
        breaks=breaks, model_breaks=model_breaks, ice_limits=ice,
        ice_charge=unique["_IceWearingValue"],
        cold={u[i]["_actNo"]: u[i]["_coldValue"] for i in unique["_coldDatas"]},
        ice_rate=[u[i] for i in unique["_IceWearingChageRateList"]],
        ice_timers={u[i]["_Type"]: u[i]["_CheckTime"] for i in unique["_IceWearingTimerList"]},
        rage_limit=a[anger["_dataInfo"][rank]]["_val"], rage_frames=60 * anger["_timer"],
        rage_speed=round(anger["_motRate"], 6), rage_attack=round(anger["_atkRate"], 6),
        rage_defense=anger["_defRate"], rage_compensation=[round(x, 6) for x in anger["_compensationRate"]],
        stamina_max=s[point]["_point"], tired_frames=round(60 * stamina["_tiredSec"]),
        tired_speed=round(stamina["_motRate"], 6), stamina_cost=costs,
        **conditions(data, other),
    )


def conditions(data, rates):
    monster, m = data["condition_damage_data"]
    presets, p = data["presets"]

    def pair(name):
        if monster["_Use" + name] != 0:
            raise ValueError(f"Disabled condition {name}")
        field = "_" + name + "Data"
        idx = m[monster[field]]["_PresetType"]
        preset = p[presets[field][idx]]
        return preset, p[preset["_DefaultStockData"]]

    # Category A and B have the same rate in 315429. First-rate corrections
    # are all 1.0 here, so each whole curve uses its category multiplier.
    def buildup(name, key, gu):
        cfg, stock = pair(name)
        factor = rates["_" + key + "Rate"] / gu
        if rates["_" + key + "FirstRate"] != 1:
            raise ValueError("Unexpected differential first threshold")
        def limit(field):
            return round(factor * stock["_" + field + "Limit"])
        return [limit("Default"), round(stock["_SubInterval"] * 60), round(stock["_SubValue"]),
                round(cfg["_ActiveTime"] * 60), limit("Add"), limit("Max")]

    poison = pair("Poison")[0]
    blast = pair("Blast")[0]
    if (rates["_DamageElementRateA"] != rates["_DamageElementRateB"]
            or rates["_DamageElementFirstRateA"] != rates["_DamageElementFirstRateB"]):
        raise ValueError("Unexpected poison/blast difficulty split")
    rates = dict(rates, _DamageElementRate=rates["_DamageElementRateA"],
                 _DamageElementFirstRate=rates["_DamageElementFirstRateA"])
    poison_row = buildup("Poison", "DamageElement", 1)
    blast_row = buildup("Blast", "DamageElement", 1)
    statuses = {
        0: poison_row + [round(poison["_Damage"]), round(poison["_DamageInterval"] * 60)],
        1: buildup("Sleep", "Sleep", 1),
        2: buildup("Paralyze", "Paralyze", 1),
        3: buildup("Stun", "Stun", GU_STUN_RATE),
        4: buildup("Stamina", "Tired", GU_STAMINA_RATE),
        8: blast_row + [round(blast["_BlastDamage"])],
    }
    # Timed immobilizations are accepted by GU before Encounter applies
    # their successive-use curves. The last entry is repeated by Relink.
    curves, tired = {}, {}
    for param, key in (("Flash", "flash"), ("FallTrap", "pitfall"), ("ShockTrap", "shock")):
        row = pair(param)[0]
        t, step, floor = (round(row[k] * 60)
                          for k in ("_ActiveTime", "_SubActiveTime", "_MinActiveTime"))
        if step <= 0 or not 0 < floor <= t:
            raise ValueError("Unexpected condition duration table")
        curves[key] = list(range(t, floor, -step)) + [floor]
        tired[key] = round(row["_AddTiredTime"] * 60)
    return dict(statuses=statuses, traps=curves, tired_bonus=tired,
                tranq=round(pair("Capture")[1]["_DefaultLimit"]),
                exhaust_penalty=round(pair("Stamina")[0]["_SubStamina"]))


def encode(profile):
    params = native_parameters(43)
    base, tune = bytearray(params[32]), bytearray(params[33])
    _base_layout(base)
    _base_parts_layout(params[34])
    fields = {key: (at, n) for key, at, n, _ in _tune_layout(tune)}
    if fields["parts"] != (60, 80) or fields["object_108"] != (140, 2):
        raise ValueError("Unsupported GU part and channel layout")

    def put(key, payload):
        at, n = fields[key]
        if len(payload) != n:
            raise ValueError(f"Wrong {key} stride")
        tune[at:at + n] = payload

    # 0.88 is already baked into mesh, root motion and RCOL coordinates.
    struct.pack_into("<f", base, 21, 1.0)
    # Preserve a useful default under q0010334. RM_CONTROL_SPAWN_HP pins
    # the actual health to the chosen middle roll on an untouched spawn.
    put("base_hp", struct.pack("<i", round(profile["hp"] / 0.73)))
    scale = profile["part_rate"] / GU_PART_RATE
    # Both event selectors are disabled on ordinary flinch-only parts.
    # No part selects cutting. Preserve the donor's two-lane layout and
    # route all breakable parts to normal part damage via 0x7E.
    put("object_108", bytes((1, 126)))
    for slot, hp in enumerate(profile["parts"]):
        levels = profile["breaks"].get(slot, [])
        threshold = round(levels[0] * scale) if levels else -1
        struct.pack_into("<HHBBhBB", tune, 60 + slot * 10, round(hp * scale),
                         len(levels), 126 if levels else 255, 255, threshold,
                         profile["extract"][slot], 0)

    zones = profile["zones"]
    default = [z[0] for z in zones] + [zones[0][0]]
    alternate = [z[2] for z in zones] + [zones[0][1]]
    for status, selectors in enumerate(ALT_ROWS):
        for i, selector in enumerate(selectors):
            if (default[i] if selector < 0 else alternate[selector]) != zones[i][status]:
                raise ValueError(f"Unrepresentable meat state {status}, zone {i}")
    put("hit_0", b"".join(bytes(row) for row in default))
    put("hit_1", b"".join(bytes(row) for row in alternate))
    for slot, values in profile["statuses"].items():
        put(f"status_{slot}", struct.pack(f"<{len(values)}h", *values))
    put("status_7", struct.pack("<H", profile["tranq"]) + bytes([profile["dying"], profile["capture"]]) * 5)
    for idx, name in enumerate(("pitfall", "flash", "shock"), 46):
        frames = profile["traps"][name][0]
        put(f"flag_{idx}", struct.pack("<3h", frames, frames, frames + profile["tired_bonus"][name]))
    _tune_layout(tune)
    return {32: bytes(base), 33: bytes(tune), 34: params[34]}


def build(run: Path) -> dict[int, bytes]:
    check_body(run)
    profile = physiology(dict(tables(run, PATHS)))
    if (profile["hp"] != TARGET_HP or profile["scale"] != 0.88
            or round(profile["breaks"][0][1] * profile["part_rate"]) != HEAD_SECOND
            or tuple(profile["ice_limits"]) != ICE_LIMITS
            or profile["rage_limit"] != RAGE_LIMIT or profile["rage_frames"] != RAGE_FRAMES
            or profile["stamina_max"] != STAMINA_MAX or profile["tired_frames"] != TIRED_FRAMES
            or profile["exhaust_penalty"] != EXHAUST_PENALTY or profile["capture"] != CAPTURE_PERCENT
            or dict(attack=profile["attack"], defense=profile["defense"], **profile["traps"]) != ENCOUNTER):
        raise ValueError("Input no longer matches the solo MR controller")
    result = encode(profile)
    (run / "params/profile.json").write_text(json.dumps(profile, indent=2), "utf8")
    return result
