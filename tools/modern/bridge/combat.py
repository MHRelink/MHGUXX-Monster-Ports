"""Convert a source creature's skeletal shapes to GU's BDD, HTS and HDE."""

from dataclasses import dataclass
import math
import struct


@dataclass(frozen=True)
class Volume:
    first: int
    second: int | None
    radius: float
    start: tuple
    stop: tuple

    def fields(self):
        if not (
            0 <= self.first < 255
            and (self.second is None or 0 <= self.second < 255)
            and 0 < self.radius <= 4000
            and all(math.isfinite(x) for x in self.start + self.stop)
        ):
            raise ValueError("Invalid skeleton hit volume")
        return self.first, 65535 if self.second is None else self.second, 0 if self.second is None else 2

    def body(self, zone, part, gate):
        if not (0 <= zone < 32 and 0 <= part < 8 and 0 <= gate <= 255):
            raise ValueError("Invalid body mapping")
        return struct.pack(
            "<8H7f", *self.fields(), zone, part, 0, gate, 0, self.radius, *self.start, *self.stop
        )

    def attack(self, gate=0):
        return struct.pack(
            "<6H9f", *self.fields(), 0, gate, 0, self.radius, *self.start, 0.0, *self.stop, 0.0
        )


def body_file(parts):
    data = b"".join(v.body(zone, part, gate) for shapes, zone, part, gate in parts for v in shapes)
    if not data or len(data) > 44 * 255:
        raise ValueError("Invalid BDD volume count")
    return struct.pack("<4s3I", b"BDD\0", 0x20110219, len(data) // 44, 0) + data + b"\xff" * 4 + bytes(40)


class Attacks:
    def __init__(self):
        self.rows = []
        self.geo = []
        self.metadata = []

    def add(self, name, volumes, power, reaction=2, stun=10, guard=50):
        group = b"".join(v.attack() for v in volumes)
        if not group or len(self.rows) >= 256 or not 0 < power <= 255 or reaction not in (1, 2, 3):
            raise ValueError(f"Invalid GU strike {name}")
        if group not in self.geo:
            self.geo.append(group)
        row = bytearray(32)
        # Opening and closing are controlled by the live graph. Use GU's physical
        # strike response and guard values. These are GU balance parameters.
        struct.pack_into("<3H", row, 0, 0, 2, power)
        row[6] = reaction
        row[11] = guard
        row[25] = self.geo.index(group)
        row[29] = stun
        row[31] = 0 if power < 35 else 3 if power < 55 else 4 if power < 75 else 5
        self.metadata.append(
            dict(row=len(self.rows), name=name, power=power, geometry=row[25], shapes=len(group) // 48)
        )
        self.rows.append(row)
        return len(self.rows) - 1

    def encode(self):
        if not self.rows:
            raise ValueError("No HDE rows")
        hde = struct.pack("<4s3I", b"HDE\0", 0x20160121, len(self.rows), 0) + b"".join(self.rows)
        hts = bytearray(
            struct.pack("<4s3I", b"HTS\0", 0x20131015, len(self.geo), 0) + bytes(8 * len(self.geo))
        )
        for i, data in enumerate(self.geo):
            struct.pack_into("<2I", hts, 16 + 8 * i, len(data) // 48, len(hts))
            hts.extend(data)
        return hde, bytes(hts)
