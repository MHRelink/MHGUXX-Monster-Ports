"""Hub routes for native and custom maps. The tower adapter is for private builds."""
import json
import os
import re
import struct
from pathlib import Path

MODERN = "mh.modern"
LEGACY = "mh.legacy"
SPINOFF = "mh.spinoff"
TOWER = 17
ROUTES = Path(os.environ["MH_PORT_ROUTES"]).expanduser() if os.getenv("MH_PORT_ROUTES") else None

def _era(key):
    return LEGACY if key == SPINOFF else key


def read_routes(table):
    """Read the menu's original five columns or the explicit map-aware format."""
    if table is None:
        raise ValueError("Set MH_PORT_ROUTES to a generated hunts.tsv or pass the table path")
    raw = Path(table).read_bytes()
    if len(raw) > 32768 or b'\0' in raw:
        raise ValueError("Invalid hunt registry size or embedded NUL")
    result = {}
    for i, line in enumerate(raw.decode('utf-8-sig').split('\n'), 1):
        if len(line.encode()) >= 192:
            raise ValueError(f"Hunt registry line {i} exceeds the native limit")
        line = line.strip(' \t\r')
        if not line or line.startswith('#'):
            continue
        fields = re.split(r'[ \t\r]+', line)
        if len(fields) == 5:
            fields.append(str(TOWER))
        if len(fields) != 6 or len(result) == 256:
            raise ValueError(f"Invalid hunt registry line {i}")
        owner, quest, species, era, stars, map_id = fields
        if (not re.fullmatch('[A-Za-z0-9_.-]{1,63}', owner)
                or era not in (MODERN, LEGACY, SPINOFF)
                or not re.fullmatch('[1-9][0-9]{0,2}', map_id) or int(map_id) > 199 or int(map_id) == 100
                or not re.fullmatch('[0-9]+', quest) or not 10_000_000 <= int(quest) <= 99_999_999
                or not re.fullmatch('[0-9]+', species) or not 1 <= int(species) <= 4095
                or not re.fullmatch('[0-9]+', stars) or not 1 <= int(stars) <= 8
                or int(quest) in result):
            raise ValueError(f"Invalid or duplicate hunt registry entry at line {i}")
        result[int(quest)] = owner, int(species), _era(era), int(stars), int(map_id)
    if not result:
        raise ValueError("Empty hunt registry")
    return result


def stock_quest(q, owner, collection, stars, table=ROUTES, *, map_id=TOWER):
    """Return an upstream Hub quest. The optional menu is owned by hunt-collections.

    Also accepts a quest prepared with the earlier local tower() adapter. Keep
    this conversion explicit for old private builds that still use pub_menu.
    map_id is the encoded byte in EXT (+100 for night). Only a custom stage
    declares required_map in its manifest, always using the base stage ID.
    """
    if (collection not in (MODERN, LEGACY, SPINOFF) or type(stars) is not int
            or type(map_id) is not int or not 1 <= map_id <= 199 or map_id == 100
            or any(type(q[k]) is not int for k in ('required_species', 'quest_id', 'star'))
            or not 1 <= stars <= 8 or q["category"] != "hub"
            or q["star"] not in (*range(1, 8), *range(11, 15))):
        raise ValueError("Expected a classified Hub hunt and an explicit GU map ID")
    base = map_id % 100
    if base >= 28:
        if type(q.get("required_map")) is not int or q["required_map"] != base:
            raise ValueError(f"Custom stage must declare required_map={base}")
    elif "required_map" in q:
        raise ValueError("Omit required_map on a retail map")
    key = q["quest_id"]
    collection = _era(collection)
    if read_routes(table).get(key) != (owner, q["required_species"], collection, stars, map_id):
        raise ValueError(f"Missing or conflicting collection route for {owner} / {key}")
    if "pub_menu" in q and (_era(q["pub_menu"].get("collection")), q["pub_menu"].get("stars")) != (collection, stars):
        raise ValueError(f"Mismatched previous menu for {key}")
    return {k: v for k, v in q.items() if k != "pub_menu"}

def words(s, t, en):
    return dict(eng=en, chS=s, chT=t)

def pub_menu(collection, stars):
    """Menu stars are intentionally independent from GU rank and monster level."""
    if collection not in (MODERN, LEGACY, SPINOFF) or type(stars) is not int or not 1 <= stars <= 8:
        raise ValueError((collection, stars))
    empty = words("暂时没有可承接的任务。", "暫時沒有可承接的任務。", "No quests available.")
    def row(key, priority, label, description):
        return dict(id=key, order=priority, name=label, help=description, empty_help=empty)
    return dict(collection=_era(collection), stars=stars, rows=[
        row(MODERN, 0, words("新时代怪物","新時代魔物","New Era Monsters"),
            words("查看世界及之后的正传怪物任务。","查看世界及之後的正傳魔物任務。","World and later mainline hunts.")),
        row(LEGACY, 1, words("旧时代怪物","舊時代魔物","Old Era Monsters"),
            words("查看早期正传和外传怪物任务。","查看早期正傳和外傳魔物任務。","Earlier mainline and spin-off hunts.")),
    ])

def route(q, collection, stars):
    if q["quest_id"] < 10_000_000 or q["category"] not in ("village","hub") or q.get("required_map"):
        raise ValueError("Expected a local custom quest using a retail map")
    # GU has separate Hub bands (1..7, 11..14). Do not infer eligibility from the UI.
    if q["star"] not in (*range(1,8),*range(11,15)):
        raise ValueError("Choose the intended Hub classification explicitly")
    q.update(category="hub", pub_menu=pub_menu(collection, stars))
    return q

def tower(rom, q, collection, stars):
    """Convert the single-monster arena template output, including its loose files.
    Use before writing the manifest. Do not apply to a custom map or a multi-zone route.
    """
    from quest import GU, EXT, GMD, QDL, arc, member_list, write
    q = route(q, collection, stars)
    qid = q["quest_id"]
    species = q["required_species"]
    if type(species) is not int or not 0 < species <= 4095:
        raise ValueError("Expected one GU species")
    # emit_quest historically used the first hunt's three REM names for
    # every caller. Keep the assigned IDs for species 180/181. Give later
    # species their own resources, including repeated references in QDL.
    rewards = {f"rem_{kind}91180": f"rem_{kind}{91000 + species:05d}" for kind in (7,8,9)}
    tag = f"em{species & 255:03d}_{species >> 8:02d}"
    old, new = f"b_m09{tag}", f"b_m17{tag}"
    # A GU ground spawn in Forlorn Arena, area 1. Keep native elevation and heading.
    point = next(b for n,k,b in member_list(GU / "loc/arc/quest/q0010643.arc")
                 if n.endswith(r"\b_m17em011_00"))
    if len(point) != 32 or struct.unpack_from("<fIII", point) != (1.0,1,0,1):
        raise ValueError("Unsupported Tower spawn")
    path = rom / f"loc/arc/quest/q{qid}.arc"
    rows, loose, found = [], {}, []
    for name,kind,body in member_list(path):
        parent, leaf = name.rsplit("\\",1)
        if leaf in rewards:
            name = parent + "\\" + rewards[leaf]
        if leaf == old:
            name = parent + "\\" + new
            body = point
            found.append("spawn")
        elif kind == EXT:
            if (len(body)!=369 or struct.unpack_from("<I",body,12)[0]!=qid or
                body[16]!=0 or body[20:22]!=bytes((9,0)) or
                any(struct.unpack_from("<H",body,i)[0]!=species for i in (32,100))):
                raise ValueError("Expected the single hunt arena template")
            # The sole EXT change is mMapNo. Keep the quest's monster level,
            # health table, fee, capture conditions and reward fields.
            body = body[:20] + bytes((TOWER,)) + body[21:]
            found.append("map")
        elif kind == QDL:
            source, target = (s.encode('ascii').ljust(16,b'\0') for s in (old,new))
            if body[12:28]!=source or body.count(source)!=1:
                raise ValueError("Unexpected link to an arena boss")
            body = body[:12] + target + body[28:]
            data = bytearray(body)
            for off in range(12, len(data) - 15, 20):
                label = data[off:off+16].split(b'\0',1)[0].decode("ascii")
                if label in rewards:
                    data[off:off+16] = rewards[label].encode("ascii").ljust(16,b'\0')
            body = bytes(data)
            found.append("link")
        if kind in (EXT,QDL,GMD):
            target = rom / (name.replace("\\","/")+{EXT:".ext",QDL:".qdl",GMD:".gmd"}[kind])
            loose[target] = body
        rows.append((name,kind,body))
    if sorted(found)!=["link","map","spawn"] or len(loose)!=9:
        raise ValueError("Incomplete quest, nothing written")
    leaves = [name.rsplit("\\",1)[-1] for name,_,_ in rows]
    links, = [body for _,kind,body in rows if kind == QDL]
    if any(leaves.count(name)!=1 or name.encode("ascii")+b'\0' not in links for name in rewards.values()):
        raise ValueError("Expected all three species-specific REM links")
    encoded=arc(rows)
    for file,body in loose.items():
        write(file,body)
    write(path,encoded)
    return q

def encode(batch):
    data=json.dumps(batch,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    if len(data)>65536:
        raise ValueError(f"Native monster batch too large: {len(data)}")
    return data

def tower_recipe(rom, quest, owner):
    """Build a tower stage first. The build driver applies any registered GU donor."""
    module, species, era, stars, stage = read_routes(ROUTES)[quest["quest_id"]]
    if module != owner or species != quest["required_species"]:
        raise ValueError(f"Wrong registry owner for {quest['quest_id']}")
    if stage % 100 > 27:
        raise ValueError("This recipe requires a native GU stage")
    return stock_quest(tower(rom, quest, era, stars), owner, era, stars, map_id=stage)
