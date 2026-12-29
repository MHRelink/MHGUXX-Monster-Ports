"""Sunbreak Switch adapter for Relink. All inputs are from the user's dump.

Rig distances and RCOL coordinates are converted from metres to GU units.
MOTLIST slots resolve against their own joint identifiers, not MESH indices.
"""
import os
from pathlib import Path

import struct
import sys
import numpy as np
from PIL import Image

from quest import ROOT, write
from monster_ir import Rig, Clip, part
from combat import Volume

sys.path[:0] = [
    str((Path(os.environ.get("MHGU_TOOLS", ROOT/".tools")) / s[7:]) if s.startswith(".tools/") else ROOT / s)
    for s in (
        "01_plugins/hbg_mobile_repair/hbg_mobile_shot",
        "01_plugins/sharpness_hud",
        ".tools/reasy-8c35b7c/source",
        ".tools/reasy-8c35b7c/python",
    )
]
from rise_hud_inputs import read_dump
from rise_motion import MotionList, Curve
from utils.type_registry import TypeRegistry as TypeRegistry  # API for the RCOL profile loader
from file_handlers.mesh.mesh_file import MeshFile
from file_handlers.rcol.rcol_file import RcolFile
from file_handlers.motion.inspection import describe_motion_list

DUMP = Path(os.environ.get("MHGU_NSW", ROOT/"04_assets/MHRS_dump/0100559011740000/romfs"))
REGISTRY = Path(os.environ.get("MHGU_TOOLS", ROOT/".tools")) / "re-engine/RE_RSZ/rszmhrise.json"


def extract(dump, cache, species, variant, banks, maps):
    stem = f"em{species:03d}_{variant:02d}"
    prefix = f"enemy/em{species:03d}/{variant:02d}/"
    keys = [
        f"mod/{stem}.mesh.2109148288",
        f"collision/{stem}_colliders.rcol.20",
        f"collision/{stem}_atk_colliders.rcol.20",
    ]
    keys += [f"mod/{stem}_{name}.tex.28" for name in maps]
    keys += [f"mot/{stem}_{num:02d}.motlist.528" for num in banks]
    missing = [prefix + k for k in keys if not (cache / prefix / k).exists()]
    if missing:
        for path, raw in read_dump(dump, missing).items():
            write(cache / path, raw)
    return cache / prefix


def texture(path):
    import texture2ddecoder as dec

    b = path.read_bytes()
    magic, v, w, h, depth, counts, fmt, layout = struct.unpack_from("<4sI4HII", b)
    if (magic, v, depth, counts & 0xFFF, layout) != (b"TEX\0", 28, 1, 1, 1) or not 0 < max(w, h) <= 8192:
        raise ValueError("Expected a single Switch TEX v28 surface")
    # (block width, block height, bytes per block)
    formats = {
        1039: (6, 6, 16),
        71: (4, 4, 8),
        72: (4, 4, 8),
        80: (4, 4, 8),
        98: (4, 4, 16),
        99: (4, 4, 16),
    }
    if fmt not in formats:
        raise ValueError(f"Unsupported TEX pixel layout {fmt}")
    bw, bh, bs = formats[fmt]
    offset, stored, padded = struct.unpack_from("<QII", b, 40)
    if not 0 < stored <= padded <= 128 * 1024**2 or offset + stored > len(b):
        raise ValueError("Invalid base level size")
    area = np.zeros(padded, "u1")
    area[:stored] = np.frombuffer(b, "u1", stored, offset)
    # Nintendo block-linear GOB tiling. The address is in bytes.
    sx = 1 << b[33]
    sy = 1 << (b[32] & 15)
    width, height = (w + bw - 1) // bw, (h + bh - 1) // bh
    y, x = np.indices((height, width))
    xb = x * bs
    cols = (width * bs + 64 * sx - 1) // (64 * sx)
    region = y // (8 * sy) * cols + xb // (64 * sx)
    gob = region * sx * sy + (xb // 64 % sx) * sy + (y // 8 % sy)
    address = gob * 512 + (xb & 32) * 8 + (y & 6) * 32 + (xb & 16) * 2 + (y & 1) * 16 + (xb & 15)
    if address.max() + bs > padded:
        raise ValueError("Tiled mip spans the payload")
    buf = area[address[..., None] + np.arange(bs)].tobytes()
    if fmt == 1039:
        image = dec.decode_astc(buf, w, h, bw, bh)
    elif fmt in (71, 72):
        image = dec.decode_bc1(buf, w, h)
    elif fmt == 80:
        image = dec.decode_bc4(buf, w, h)
    else:
        image = dec.decode_bc7(buf, w, h)
    return Image.frombytes("RGBA", (w, h), image, "raw", "BGRA")


class Model:
    def __init__(self, path, units=100.0):
        self.units = units
        m = self.mesh = MeshFile()
        m.read(path.read_bytes(), file_version=2109148288)
        parents = [v.parent_index if v.parent_index >= 0 else 255 for v in m.bones]
        local = np.array(m.local_matrices, dtype="f4").reshape(-1, 4, 4).transpose(0, 2, 1).copy()
        local[:, :3, 3] *= units
        names = [m.names[i] for i in m.bone_indices]
        if len(set(names)) != len(parents):
            raise ValueError("Ambiguous bone names")
        self.rig = Rig(parents, local, {n: i for i, n in enumerate(names)})
        self.rig.validate()

    def parts(self, select, lod=0):
        out = []
        m = self.mesh
        palette = np.asarray(m.bone_remap_indices, dtype="i4")
        for group in m.meshes[0].lods[lod].mesh_groups:
            for sub in group.submeshes:
                choice = select(group.group_id, m.material_names[sub.material_index])
                if choice is None:
                    continue
                material, batch = choice
                buf = m.mesh_buffer.buffer_payloads[sub.buffer_index]
                span = slice(sub.verts_index_offset, sub.verts_index_offset + sub.vert_count)

                def values(data, n, *, span=span):
                    return np.asarray(data).reshape(-1, n)[span]

                p = values(buf.positions, 3) * self.units
                n = values(buf.normals, 3)
                uv = values(buf.uv0, 2)
                t = values(buf.tangents, 3)
                signs = np.asarray(buf.tangent_ws, dtype="u1").view("i1")[span]
                tan = np.column_stack((t, signs / 127.0))
                skin = buf.skin_weights
                if skin is None or skin.influence_count < 4 or sub.is_quad:
                    raise ValueError("Unsupported skin or topology")
                w = values(skin.weights, skin.influence_count)
                idx = np.where(w > 0, values(skin.deform_indices, skin.influence_count), 0)
                if idx.max() >= len(palette):
                    raise ValueError("Unmapped joint palette index")
                indices = np.array(
                    buf.faces[sub.faces_index_offset : sub.faces_index_offset + sub.indices_count]
                )
                out.append(part(material, p, n, uv, tan, palette[idx], w, indices, batch))
        if not out:
            raise ValueError("No selected MESH groups")
        return out


def hit_tracks(obj):
    if isinstance(obj, dict):
        if obj.get("name") == "snow.enemy.EnemyHitAttackTrack":
            p = next((p for p in obj["properties"] if p["name"] == "_hitDataId"), None)
            if not p or not p["keys"] or len(p["keys"]) % 2:
                raise ValueError("Unpaired hit event")
            for start, stop in zip(p["keys"][::2], p["keys"][1::2]):
                if (int(start["interpolation"]), int(stop["interpolation"])) != (1, 3) or start[
                    "value"
                ] != stop["value"]:
                    raise ValueError("Expected a paired discrete and event key")
                begin, end = start["frame"], stop["frame"]
                if not 0 <= begin < end or not float(begin).is_integer() or not float(end).is_integer():
                    raise ValueError("Subframe hit range requires explicit resampling")
                yield int(start["value"]), int(begin), int(end)
        else:
            for item in obj.values():
                yield from hit_tracks(item)
    elif isinstance(obj, (list, tuple)):
        for item in obj:
            yield from hit_tracks(item)


class Motions:
    def __init__(self, folder, stem, banks, model):
        self.model = model
        self.banks = {}
        self.tracks = {}
        self.rigs = []
        for index in banks:
            file = folder / f"mot/{stem}_{index:02d}.motlist.528"
            ml = MotionList(file.read_bytes())
            self.banks[index] = ml
            # A bank can share joint descriptors with another list. Keep all
            # complete ordered maps, including variants with Scale_Proxy.
            seen = set()
            for mid, entry in ml.motions.items():
                base = entry["offset"]
                if base in seen:
                    continue
                seen.add(base)
                offset = struct.unpack_from("<Q", ml.data, base + 16)[0]
                n = struct.unpack_from("<H", ml.data, base + 112)[0]
                if base + offset + 16 > len(ml.data):
                    continue
                table, count = struct.unpack_from("<QQ", ml.data, base + offset)
                if not table or n != count or base + table + count * 80 > len(ml.data):
                    continue
                skeleton = ml.skeleton(mid)
                if skeleton not in self.rigs:
                    self.rigs.append(skeleton)
        if not self.rigs:
            raise ValueError("No usable MOT495 skeleton")

    def windows(self, bank, slots):
        doc = describe_motion_list(
            self.banks[bank].data, f"motion bank {bank}", motion_ids=slots, detail="dump"
        )
        result = {}
        for row in doc["motions"]:
            if not row.get("supported"):
                raise ValueError(f"Unreadable slot {row['motion_id']}")
            windows = {}
            # Per-slot CLIP overrides carry these actions in Sunbreak.
            for hit, begin, end in hit_tracks((row["sequences"], row["overrides"])):
                if end > row["end_frame"] + 1:
                    raise ValueError("Hit extends beyond motion")
                windows.setdefault(hit, []).append((begin, end))
            result[row["motion_id"]] = windows
        if set(result) != set(slots):
            raise ValueError("Missing Sunbreak motion(s)")
        return result

    def curves(self, bank, slot):
        ml = self.banks[bank]
        entry = ml.motions[slot]
        if not 0 < entry["frames"] < 65535 or entry["fps"] != 60 or not entry["frames"].is_integer():
            raise ValueError("MOT495 needs timing conversion")
        base = entry["offset"]
        bp = struct.unpack_from("<Q", ml.data, base + 24)[0]
        nb, nc = struct.unpack_from("<HH", ml.data, base + 112)
        rows = [struct.unpack_from("<HHII", ml.data, base + bp + i * 12) for i in range(nc)]
        rig = next(
            (
                joints
                for joints in self.rigs
                if len(joints) == nb
                and all(index < nb and joints[index]["hash"] == key for index, _, key, _ in rows)
            ),
            None,
        )
        if not rig:
            raise ValueError(f"No matching shared skeleton for {bank}/{slot}")
        out = {}
        for index, flags, key, offset in rows:
            name = rig[index]["name"]
            for kind in (0, 1, 2):
                if flags & (1 << kind):
                    if (name, kind) in out:
                        raise ValueError("Duplicate bone curve")
                    out[name, kind] = Curve(ml.data, base, offset, kind == 1)
                    offset += 20
        return int(entry["frames"]), out

    def bake(self, bank, slot, track=False):
        end, curves = self.curves(bank, slot)
        result = {}
        mapped = self.model.rig.by_id
        for (key, kind), curve in curves.items():
            if key not in mapped:
                if key == "Scale_Proxy":
                    if kind != 2 or not np.allclose(curve.values, 1, atol=1e-4):
                        raise ValueError("Non-uniform scale proxy requires explicit mapping")
                elif not key.endswith("_IK2"):
                    raise ValueError(f"Unmapped animated joint {key}")
                continue
            data = np.array([curve.sample(t) for t in range(end + 1)], "f4")
            joint = mapped[key]
            usage = (1, 0, 2)[kind]
            if kind == 0:
                data *= self.model.units
            if key == "Root" and kind == 0:
                if not track:
                    continue
                joint = 255
                usage = 4
                data -= data[0].copy()
            result[joint, usage] = data
        if track and (255, 4) not in result:
            raise ValueError("Missing Root trajectory")
        return Clip(end, result)


class Contacts:
    def __init__(self, path, model, registry):
        self.file = RcolFile()
        self.file.type_registry = registry
        if not self.file.read(path.read_bytes(), file_version=20):
            raise ValueError("Failed reading RCOL20")
        self.rig = model.rig
        self.units = model.units

    def group(self, i, expected=None):
        g = self.file.groups[i]
        if expected is not None and str(g) != expected:
            raise ValueError(f"Unexpected RCOL group {i}: {g}")
        for node in g.shapes:
            info = node.info
            geom = node.shape
            j = self.rig.by_id[info.primary_joint_name_str]
            if type(geom).__name__ == "Sphere":
                k = None
                start = geom.center
                stop = [0.0, 0.0, 0.0]
            elif type(geom).__name__ == "Capsule":
                k = self.rig.by_id[info.secondary_joint_name_str]
                start, stop = geom.start, geom.end
            else:
                raise ValueError(f"Unsupported RCOL shape {type(geom).__name__}")
            yield Volume(
                j,
                k,
                geom.radius * self.units,
                tuple(x * self.units for x in start),
                tuple(x * self.units for x in stop),
            )
