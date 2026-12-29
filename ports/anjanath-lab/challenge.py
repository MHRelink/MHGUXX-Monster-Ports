"""Create the Tower hunt and its localised payment and reward records."""
from sources import write, MOD_ID, QUEST, SPECIES
from quest import EXT, GMD, GU, arc, emit_quest, member_list
from pub_quests import tower_recipe
from materials import reward
import struct

# MR 2 Stick Your Nose Somewhere Else. No subquest or entry fee in this lab.
PAYMENT = (0, 0, 18000, 0, 1800, 0, 0, 560, 0)
SOURCE = (1200, 0, 11100, 1200, 1110, 0, 120, 560, 60)
TEXT = {
    "chS": ("蛮颚龙", "调查团", "狩猎1头蛮颚龙",
            "塔之秘境出现了一头蛮颚龙！\n它有大师位的实力。\n当它张开背帆、喉头冒火时，\n千万别站在它的正前方。\n攻击头部能打断蓄火。\n讨伐或捕获都可以。"),
    "chT": ("蠻顎龍", "調查團", "狩獵1頭蠻顎龍",
            "塔之秘境出現了一頭蠻顎龍！\n牠有大師級的實力。\n當牠展開背帆、喉頭冒火時，\n千萬別站在牠的正前方。\n攻擊頭部能打斷蓄火。\n討伐或捕獲都可以。"),
    "eng": ("Anjanath", "Research Commission", "Hunt an Anjanath",
            "A Master Rank Anjanath has\nreached the Tower! Watch its\nthroat when it flares its sails.\nGet clear of its jaws or hit the\nhead to interrupt its charge.\nSlay it or capture it."),
    "fre": ("Anjanath", "Commission de recherche", "Chasser un Anjanath",
            "Un Anjanath de rang maître\nest dans la Tour ! Quand il\ndéploie ses voiles, évitez\nses mâchoires. Visez la tête\npour arrêter son souffle.\nTuez-le ou capturez-le."),
    "ger": ("Anjanath", "Forschungskommission", "Erjage einen Anjanath",
            "Ein Meisterrang-Anjanath ist\nim Turm! Weiche seinem\nFeueratem aus, sobald er die\nSegel aufstellt. Ein Kopftreffer\nkann das Aufladen stoppen.\nErlege oder fange ihn."),
    "ita": ("Anjanath", "Commissione di ricerca", "Caccia un Anjanath",
            "Un Anjanath di grado maestro\nè nella Torre! Quando apre le\nvele, evita il soffio di fuoco.\nColpiscilo alla testa per\ninterrompere la carica.\nUccidilo o catturalo."),
    "spa": ("Anjanath", "Comisión de Investigación", "Caza un Anjanath",
            "¡Hay un Anjanath de rango\nmaestro en la Torre! Evita su\naliento cuando abra las aletas.\nGolpéale la cabeza para\ninterrumpir su carga.\nAbátelo o captúralo."),
}


def apply(rom):
    # Reuse the local Arena's own translations of the failure conditions
    # and "none" values. The templates put the subgoal in the seventh string.
    texts = {}
    for name, kind, buf in member_list(GU / "loc/arc/quest/q0010717.arc"):
        if kind != GMD:
            continue
        lang = name.split("\\")[0]
        if lang not in TEXT:
            continue
        label, _, _, _, other, _, fail, sub, end = buf[40:].decode("utf8").split("\0")
        if label != "questData_0010717" or end or not fail:
            raise ValueError("Unsupported GU arena language table")
        title, client, goal, brief = TEXT[lang]
        fields = [title, client, brief.replace("\n", "\r\n"), other, goal, fail, sub]
        texts[lang] = ("\0".join(fields) + "\0").encode("utf8")
    if set(texts) != set(TEXT):
        raise ValueError("Missing a GU locale")
    path = rom / f"loc/arc/quest/q{QUEST}.arc"
    records = []
    found = False
    for name, kind, raw in member_list(path):
        if kind == GMD:
            lang = name.split("\\")[0]
            label = f"questData_{QUEST}".encode("ascii")
            block = texts.pop(lang)
            if (struct.unpack_from("<I", raw, 24)[0] != 7 or
                    not raw[40:].startswith(label + b"\0")):
                raise ValueError("Wrong quest text")
            raw = raw[:32] + struct.pack("<II", len(block), len(label)) + label + b"\0" + block
            write(rom / (name.replace("\\", "/") + ".gmd"), raw)
        elif kind == EXT:
            if (found or struct.unpack_from("<I", raw, 12)[0] != QUEST or raw[40:46] != bytes(6)
                    or raw[20] != 9 or struct.unpack_from("<9I", raw, 49) != SOURCE):
                raise ValueError("Unexpected Arena quest options")
            found = True
            raw = raw[:49] + struct.pack("<9I", *PAYMENT) + raw[85:]
            write(rom / (name.replace("\\", "/") + ".ext"), raw)
        records.append((name, kind, raw))
    if not found or texts:
        raise ValueError("Incomplete private Arena quest")
    write(path, arc(records))


def build(rom):
    manifest = emit_quest(rom, SPECIES, QUEST, "Anjanath", "蛮颚龙", main_reward=reward(), arena=True)
    apply(rom)
    return tower_recipe(rom, manifest, MOD_ID)
