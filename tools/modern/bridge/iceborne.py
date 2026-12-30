"""Iceborne v237 MOD3, v95 LMT and 18091001 COL data adapter.

Inputs must come from the local installation. No commercial files are part
of this project. Unknown rendering layouts and unsupported curves fail closed.
"""

from pathlib import Path
import re
import struct
from collections import defaultdict
import numpy as np
from PIL import Image
from quest import write
from monster_ir import Rig, part, Clip

from core.formats.lmt.reader import read_lmt_file
from core.formats.lmt.pose_evaluation import compile_pose_evaluation
from core.formats.timl.reader import read_timl_data_bytes
from core.formats.timl.semantics import TIMELINE_PARAMETER_LABELS, DATATYPE_HASH_LABELS

def texture(path, size):
    raw = path.read_bytes()
    width, height, layers, fmt = struct.unpack_from("<4I", raw, 24)
    (offset,) = struct.unpack_from("<Q", raw, 184)
    if raw[:4] != b"TEX\0" or layers != 1 or fmt not in (23, 31) or not 0 < max(width, height) <= 8192:
        raise ValueError(f"Unsupported texture {path.name} ({fmt})")
    im = Image.frombytes("RGBA", (width, height), raw[offset:], "bcn", 7 if fmt == 31 else 1)
    if im.size != size:
        im = im.resize(size, Image.Resampling.LANCZOS)
    return im


class Model:
    def __init__(self, path, scale=1.0):
        self.data = b = path.read_bytes()
        if b[:6] != b"MOD\0\xed\x00" or not 0.01 <= scale <= 100:
            raise ValueError("Expected MOD3 v237")
        count, self.nmesh, nmat = struct.unpack_from("<HHH", b, 6)
        bone, _, mats, self.records, self.vertices, self.faces = struct.unpack_from("<6Q", b, 48)
        self.mat_names = [
            b[mats + 128 * i : mats + 128 * (i + 1)].split(b"\0")[0].decode("ascii") for i in range(nmat)
        ]
        parents = [b[bone + i * 24 + 2] for i in range(count)]
        local = (
            np.frombuffer(b, "<f4", count * 16, bone + count * 24)
            .reshape(count, 4, 4)
            .transpose(0, 2, 1)
            .copy()
        )
        self.scale = scale
        local[:, :3, 3] *= scale
        functions = {
            i: v for i, v in enumerate(b[bone + 152 * count : bone + 152 * count + 512]) if v != 255
        }
        self.rig = Rig(parents, local, functions)
        self.rig.validate()
        self.functions = {i: str(v) for i, v in functions.items()}

    def parts(self, select):
        out = []
        for i in range(self.nmesh):
            h = self.records + 80 * i
            flags, n, g, m, l = struct.unpack_from("<4HI", self.data, h)
            result = select(i, g, m, l)
            if result is None:
                continue
            material, batch = result
            first, rel, layout, idx, length, base = struct.unpack_from("<6I", self.data, h + 16)
            stride = self.data[h + 14]
            channels = {0xF637401C: 1, 0xF471FE45: 2}.get(layout)
            if not channels or stride < 28 + 4 * channels:
                raise ValueError(f"Unsupported vertex block {layout:#x}/{stride} in {i}")
            start = self.vertices + rel + stride * (base + first)

            def array(k, dtype, width, *, n=n, start=start, stride=stride):
                return np.ndarray(
                    (n, width),
                    dtype,
                    buffer=self.data,
                    offset=start + k,
                    strides=(stride, np.dtype(dtype).itemsize),
                )

            pos = array(0, "<f4", 3) * self.scale
            nor = array(12, "i1", 3).astype("f4") / 127.0
            tan = array(16, "i1", 4).astype("f4") / 127.0
            uv = array(20, "<f2", 2).astype("f4")
            bits = array(20 + 4 * channels, "<u4", 1).ravel()
            w = np.stack([(bits >> k) & 1023 for k in (0, 10, 20)], axis=1) / 1023.0
            w = np.column_stack((w, 1 - w.sum(axis=1)))
            joint = array(24 + 4 * channels, "u1", 4)
            indices = (
                np.frombuffer(self.data, "<u2", length, self.faces + 2 * idx).astype("i4").reshape(-1, 3)
                - first
            )
            out.append(part(material, pos, nor, uv, tan, joint, w, indices, batch))
        if not out:
            raise ValueError("No selected MOD3 groups")
        return out


class Motions:
    def __init__(self, directory, code, model):
        self.directory = directory
        self.code = code
        self.model = model
        self.banks = {}

    def lookup(self, bank, slot):
        if bank not in self.banks:
            stem = f"em{self.code:03d}_{bank:02d}"
            path = self.directory / "mot" / stem / (stem + ".lmt")
            raw = path.read_bytes()
            if raw[:6] != b"LMT\0_\0":
                raise ValueError("Expected Iceborne LMT v95")
            self.banks[bank] = raw, {v.id: v for v in read_lmt_file(path).actions}
        raw, actions = self.banks[bank]
        if slot not in actions:
            raise ValueError(f"Empty source clip {bank}/{slot}")
        return raw, actions[slot]

    def bake(self, bank, slot, root_motion=False):
        raw, a = self.lookup(bank, slot)
        pose = compile_pose_evaluation(a, self.model.functions)
        if not pose.supported:
            raise ValueError([d.message for d in pose.diagnostics if d.level == "ERROR"])
        tracks = {}
        end = a.header.frame_count - 1
        for binding in pose.bindings:
            k = binding.usage
            if binding.target is None:
                if k != 4 or not root_motion:
                    continue
                j = 255
            else:
                j = int(binding.target)
                if k not in (0, 1, 2):
                    raise ValueError("Unsupported joint channel")
            curve = binding.curve
            data = np.array([curve.sample(float(frame)) for frame in range(end + 1)], "f4")
            if k == 0:
                data = data[:, [1, 2, 3, 0]]
            if k in (1, 4):
                data *= self.model.scale
            if k == 4:
                data -= data[0].copy()
            tracks[j, k] = data
        if (0, 1) not in tracks or (root_motion and (255, 4) not in tracks):
            raise ValueError(f"Missing full-body root track in {bank}/{slot}")
        return Clip(end, tracks)

    def windows(self, bank, slot):
        """Read every change to an MHW collision bitmask, not just its first key."""
        raw, a = self.lookup(bank, slot)
        if not a.header.timl_offset:
            return {}
        data = read_timl_data_bytes(raw, data_offset=a.header.timl_offset, entry_id=a.id)
        windows = defaultdict(list)
        for block in data.types:
            if TIMELINE_PARAMETER_LABELS.get(block.timeline_parameter_hash) != "CollisionTimelineObject":
                continue
            values = {
                DATATYPE_HASH_LABELS.get(t.datatype_hash): [
                    (float(k.frame_timing), int(k.value)) for k in t.keyframes
                ]
                for t in block.transforms
            }
            if "mFlag" not in values:
                continue
            for name, keys in values.items():
                match = re.search(r"ID\[(\d+)\]", name or "")
                if not match:
                    continue
                bit = 1 << int(match[1])
                old, start = None, 0
                for when in sorted({t for t, _ in keys + values["mFlag"]} | {float(a.header.frame_count)}):
                    if not when.is_integer():
                        raise ValueError("Resample non-integral collision keys")
                    mask = next((val for t, val in reversed(values["mFlag"]) if t <= when), 0)
                    new = (
                        next((val for t, val in reversed(keys) if t <= when), None)
                        if (mask & bit and when < a.header.frame_count)
                        else None
                    )
                    if old != new:
                        if old is not None:
                            windows[old].append((start, int(when)))
                        start, old = int(when), new
        return dict(windows)


class Contacts:
    """The 2018-09-10 COL index uses a trailing node ID (not the name index).
    The geometry array is addressed by the first signed index in each node.
    """

    def __init__(self, path, model):
        b = path.read_bytes()
        if b[:8] != b"\x01\x10\x09\x18COL\0":
            raise ValueError("Expected Iceborne COL")
        self.by_node = {}
        self.shapes = []
        self.rig = model.rig
        self.scale = model.scale
        pos = 24
        for i in range(struct.unpack_from("<I", b, 20)[0]):
            end = b.index(0, pos)
            name = b[pos:end].decode("utf8")
            geo, atk, _, _, _, _, uid = struct.unpack_from("<3i3BI", b, end + 1)
            if uid in self.by_node:
                raise ValueError("Duplicate COL node")
            self.by_node[uid] = (name, geo, atk)
            pos = end + 20
        if b[pos + 4 : pos + 8] != b"CLND":
            raise ValueError("Unexpected node table")
        (count,) = struct.unpack_from("<I", b, pos + 12)
        pos += 21
        for _ in range(count):
            if b[pos + 4 : pos + 8] != b"CLGM":
                raise ValueError("Unexpected collision group layout")
            (n,) = struct.unpack_from("<I", b, pos + 12)
            self.shapes.append([struct.unpack_from("<2B4f2h6f", b, pos + 16 + j * 72) for j in range(n)])
            pos += 75 + n * 72
        if pos > len(b):
            raise ValueError("Truncated collision geometry")

    def group(self, index):
        from combat import Volume

        if not 0 <= index < len(self.shapes):
            raise ValueError(f"Missing collision group {index}")
        for fields in self.shapes[index]:
            enabled, typ, r, _, _, _, a, b, *coords = fields
            if enabled != 1 or typ not in (0, 1) or a < 0 or typ == 1 and b < 0:
                raise ValueError(f"Unsupported shape or world anchor in group {index}")
            v = self.rig.by_id
            p = [c * self.scale for c in coords]
            yield Volume(v[a], v[b] if typ else None, r * self.scale, tuple(p[:3]), tuple(p[3:]))
