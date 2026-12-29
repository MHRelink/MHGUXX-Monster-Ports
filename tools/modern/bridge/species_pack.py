"""Write standalone GU species from either source adapter.

All source-specific choices (visible surfaces, joint lookup, attacks, timing
and parts) are made upstream. This module knows the target GU formats only.
"""

from dataclasses import dataclass
from pathlib import Path
import re
import struct

from quest import GU, arc, member_list

PARAMETERS = {
    32: ("dtbase", 0x59D9C3DA),
    33: ("dttune", 0x48E8AC29),
    34: ("dtbparts", 0x1BBC291E),
}
LMT = 0x76820D81
MODEL = 0x58A15856
BDD = 0x1AC7B52D


def tag(kind: int):
    if not isinstance(kind, int) or not 1 <= kind <= 4095 or not kind & 255:
        raise ValueError(f"Bad GU large species {kind}")
    return f"em{kind & 255:03d}_{kind >> 8:02d}"


def native_parameters(kind: int):
    """Explicit parameter donor. Neither the actor nor its AI is inherited."""
    donor = tag(kind)
    records = {}
    for name, resource_type, data in member_list(GU / f"arc/enemy/{donor}.arc"):
        for slot, (suffix, expected) in PARAMETERS.items():
            if resource_type != expected or not name.endswith("_" + suffix):
                continue
            if slot in records:
                raise ValueError(f"Ambiguous slot {slot} in {donor}, supply parameters explicitly")
            records[slot] = data
    if records.keys() != PARAMETERS.keys():
        raise ValueError(f"Incomplete parameter files in {donor}")
    return records


def check_geometry(body, attacks, joints):
    if not 1 <= joints <= 255 or len(body) < 60 or body[:4] != b"BDD\0":
        raise ValueError("Invalid skeleton or body")
    (count,) = struct.unpack_from("<I", body, 8)
    if not count or len(body) != 60 + 44 * count:
        raise ValueError("Invalid BDD count")

    def check(blob, start, stride, n):
        for i in range(n):
            offset = start + stride * i
            a, b, shape = struct.unpack_from("<3H", blob, offset)
            # An optional GU trap sensor is actor-relative, never a bone or
            # an HTS contact. Accept exactly the dedicated root sphere format.
            if stride == 44 and (a, b, shape) == (255, 65535, 0):
                if (struct.unpack_from("<5H", blob, offset + 6) == (0, 0, 0x12, 0, 0)
                    and 0 < struct.unpack_from("<f", blob, offset + 16)[0] <= 4000
                    and blob[offset + 20:offset + 44] == bytes(24)):
                    continue
            if (
                a >= joints
                or shape not in (0, 2)
                or (shape == 0 and b != 65535)
                or (shape == 2 and b >= joints)
            ):
                raise ValueError(f"Shape {i} references missing bone or unsupported primitive")

    check(body, 16, 44, count)
    for record in attacks.geo:
        if not record or len(record) % 48:
            raise ValueError("Invalid attack shape group")
        check(record, 0, 48, len(record) // 48)
    if any(len(row) != 32 or row[25] >= len(attacks.geo) for row in attacks.rows):
        raise ValueError("HDE points outside HTS")


@dataclass(frozen=True)
class SpeciesAssets:
    kind: int
    suffixes: tuple[str, ...] = ("bm", "eye", "fur", "sp")

    def __post_init__(self):
        tag(self.kind)
        if (
            not self.suffixes
            or len({s.lower() for s in self.suffixes}) != len(self.suffixes)
            or any(not re.fullmatch(r"[A-Za-z0-9_-]{1,24}", s) for s in self.suffixes)
        ):
            raise ValueError("Missing, ambiguous or unsafe texture suffix")
        if any(len(k) > 63 for k in self.textures):
            raise ValueError("GU texture key longer than 63 bytes")

    @property
    def stem(self):
        return tag(self.kind)

    @property
    def prefix(self):
        return f"enemy\\em{self.kind & 255:03d}\\{self.stem}"

    @property
    def model(self):
        return self.prefix + "\\mod\\" + self.stem

    @property
    def textures(self):
        """Pass these keys to emit_ir, in the same order as the images."""
        return tuple(f"{self.model}_{suffix}" for suffix in self.suffixes)

    @property
    def relative(self):
        return Path("arc/enemy") / (self.stem + ".arc")

    def encode(
        self,
        converted,
        *,
        name,
        controller,
        joints,
        body,
        attacks,
        parameters,
        names=None,
        camera_body=None,
        no_terrain=False,
        extra=None,
        auxiliary_materials=None,
    ):
        """Return a manifest row and an in-memory private ARC. No installed files are written.

        extra maps unused slots to (extensionless key, GU resource type, bytes).
        It is suitable for optional GU resources outside the physical contact profile.
        """
        if (GU / self.relative).exists():
            raise FileExistsError(f"{self.stem} belongs to the base game")
        if not name or parameters.keys() != PARAMETERS.keys() or (names and len(names) > 9):
            raise ValueError("Missing name, unsupported language count or incomplete parameters")
        check_geometry(body, attacks, joints)
        if camera_body is not None:
            check_geometry(camera_body, attacks, joints)
        banks = {0}
        for move in controller["moves"]:
            bank, slot = divmod(move["clip"], 256)
            if bank not in (0, 1, 2, 3, 4, 5, 9) or slot == 255:
                raise ValueError(f"Invalid motion reference in move {move['id']}")
            banks.add(bank)
            for hit in move.get("hits", ()):
                if not 0 <= hit["row"] < len(attacks.rows):
                    raise ValueError(f"Missing physical attack in move {move['id']}")
        if len(attacks.rows) != controller.get("attack_rows", 0):
            raise ValueError("Physical profile and controller disagree on attack rows")
        t = self.stem
        records = {0: (self.model, MODEL, (converted / "enemy.mod").read_bytes())}
        for bank in sorted(banks):
            lmt = (converted / f"{bank}.lmt").read_bytes()
            records[4 + bank if bank < 6 else 10] = (f"{self.prefix}\\mot\\{t}_{bank}", LMT, lmt)
        if attacks.rows:
            hde, hts = attacks.encode()
            records[26] = (rf"enemy\hit_data\{t}_attackdata", 0x70BB64BA, hde)
            records[28] = (rf"enemy\hit_data\{t}_hitsize", 0x5653C1B0, hts)
        records[30] = (rf"enemy\hit_data\{t}_bodydata", BDD, body)
        records[31] = (rf"enemy\hit_data\{t}_cambodydata", BDD, camera_body or body)
        for slot, data in parameters.items():
            suffix, kind = PARAMETERS[slot]
            folder = "dt_base" if slot == 32 else "data"
            records[slot] = (f"enemy\\{folder}\\{t}_{suffix}", kind, data)
        for slot, binding in (extra or {}).items():
            if slot in records or not 0 <= slot <= 50 or slot == 36:
                raise ValueError(f"Invalid or occupied slot {slot}")
            key, kind, data = binding
            if not re.fullmatch(r"[a-zA-Z0-9_+\\ -]{1,63}", key) or any(
                not s or s.strip() != s for s in key.split("\\")
            ):
                raise ValueError(f"Bad key for slot {slot}")
            records[slot] = (key, kind, data)
        members = [
            (key, 0x241F5DEB, (converted / f"{i}.tex").read_bytes()) for i, key in enumerate(self.textures)
        ]
        members.append((self.model, 0x2749C8A8, (converted / "enemy.mrl").read_bytes()))
        for slot, material_list in (auxiliary_materials or {}).items():
            if slot not in (1, 2) or slot not in records or records[slot][1] != MODEL:
                raise ValueError(f"Material list requires an auxiliary model in slot {slot}")
            if material_list[:4] != b"MRL\0":
                raise ValueError("Invalid auxiliary MRL")
            members.append((records[slot][0], 0x2749C8A8, material_list))
        members.extend(records.values())
        bindings = [dict(slot=i, path=records[i][0]) for i in sorted(records)]
        row = dict(
            id=self.kind,
            actor="common_no_terrain" if no_terrain else "common",
            name=name,
            names=names or [],
            icon_tile=0,
            alerts_hunters=True,
            hunter_rank_points=0,
            resources=bindings,
            controller=controller,
        )
        return row, arc(members)
