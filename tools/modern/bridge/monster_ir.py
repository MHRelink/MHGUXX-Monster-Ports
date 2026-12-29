"""Shared intermediate representation for private World and Rise inputs.

Only game-neutral skeleton, mesh and motion data crosses the writer boundary.
Combat rows are GU values assembled by each species profile.
"""

from dataclasses import dataclass
from pathlib import Path
import struct
from collections import defaultdict
import numpy as np

from quest import GU, member_list, write


@dataclass
class Rig:
    # Topologically sorted. All distances in GU units.
    parents: list
    local: np.ndarray
    by_id: dict

    def validate(self):
        n = len(self.parents)
        if not 1 <= n <= 255 or self.local.shape != (n, 4, 4):
            raise ValueError("Skeleton needs 1..255 bind matrices")
        if not np.isfinite(self.local).all() or not np.allclose(
            self.local[:, 3, :], (0, 0, 0, 1), atol=1e-5
        ):
            raise ValueError("Invalid bind pose")
        if any(j != 255 and not 0 <= j < i for i, j in enumerate(self.parents)):
            raise ValueError("Unordered joints")
        if any(not 0 <= v < n for v in self.by_id.values()):
            raise ValueError("Function map references missing joints")


@dataclass
class Part:
    material: int
    vertices: np.ndarray
    faces: np.ndarray
    group: int = 0


VERTEX = np.dtype(
    [("p", "<3f4"), ("n", "<3f4"), ("uv", "<2f4"), ("t", "<4f4"), ("joints", "4u1"), ("weights", "<4f4")]
)
assert VERTEX.itemsize == 68


def part(material, p, n, uv, tangent, joints, weights, triangles, group=0):
    if len(p) > 65535 or not len(p) or not len(triangles):
        raise ValueError("Split large parts before converting")
    indices = np.asarray(triangles).reshape(-1, 3)
    if indices.min() < 0 or indices.max() >= len(p):
        raise ValueError("Face outside vertex group")
    out = np.empty(len(p), VERTEX)
    out["p"], out["n"], out["uv"], out["t"] = p, n, uv, tangent
    w = np.maximum(weights.astype("f4"), 0)
    order = np.argsort(-w, axis=1, kind="stable")[:, :4]
    w = np.take_along_axis(w, order, axis=1)
    j = np.where(w > 0, np.take_along_axis(joints, order, axis=1), 0)
    if np.any(w.sum(axis=1) <= 0) or j.min() < 0 or j.max() >= 255:
        raise ValueError("No usable joint or weight")
    out["weights"] = w / w.sum(axis=1, keepdims=True)
    out["joints"] = j
    return Part(material, out, indices.astype("<u2"), group)


def merged(parts):
    """Pack draw batches without crossing a GU 16-bit vertex boundary."""
    objects = []
    for key in sorted({p.group for p in parts}):
        vs = []
        n = 0
        facets = defaultdict(list)
        for part_ in parts:
            if part_.group != key:
                continue
            if n + len(part_.vertices) > 65535:
                objects.append((np.concatenate(vs), facets))
                vs = []
                n = 0
                facets = defaultdict(list)
            facets[part_.material].append(part_.faces + n)
            vs.append(part_.vertices)
            n += len(part_.vertices)
        if vs:
            objects.append((np.concatenate(vs), facets))
    return objects


@dataclass
class Clip:
    end: int
    tracks: dict

    def write(self, sink, slot):
        sink.uint(slot, self.end, len(self.tracks))
        for (bone, usage), values in sorted(self.tracks.items()):
            a = np.array(values, "<f4", copy=True)
            if a.shape[0] not in (1, self.end + 1) or not np.isfinite(a).all():
                raise ValueError("Invalid track samples")
            if usage == 0:
                # Internal rotations are XYZW. Make successive keys share a hemisphere.
                n = np.linalg.norm(a, axis=1, keepdims=True)
                if a.shape[1] != 4 or np.any(n < 1e-5):
                    raise ValueError("Bad rotation")
                a /= n
                a[1:] *= np.cumprod(np.where(np.sum(a[1:] * a[:-1], axis=1) < 0, -1.0, 1.0))[:, None]
            elif a.shape[1] == 3:
                a = np.pad(a, ((0, 0), (0, 1)))
            else:
                raise ValueError("Expected xyz")
            if np.max(abs(a - a[0])) < 1e-6:
                a = a[:1]
            sink.uint(bone, usage, len(a))
            sink.stream.write(a.tobytes())


class Sink:
    def __init__(self, stream):
        self.stream = stream

    def uint(self, *x):
        self.stream.write(struct.pack("<" + "I" * len(x), *x))

    def string(self, v):
        raw = v.encode("ascii")
        self.uint(len(raw))
        self.stream.write(raw)


def emit_ir(directory: Path, rig: Rig, parts, textures, materials, specular, clips):
    rig.validate()
    directory.mkdir(exist_ok=True, parents=True)
    template = next(
        data
        for name, k, data in member_list(GU / "arc/enemy/em030_00.arc")
        if k == 0x2749C8A8 and name.startswith("enemy\\")
    )
    write(directory / "template.mrl", template)
    with (directory / "rig.bin").open("wb") as stream:
        stream.write(b"RMGE\x01\0\0\0")
        sink = Sink(stream)
        sink.uint(len(rig.parents))
        for j, mat in zip(rig.parents, rig.local):
            sink.uint(j)
            stream.write(mat.T.astype("<f4").tobytes())
        sink.uint(len(textures))
        for name, im in textures.items():
            sink.string(name)
            sink.uint(*im.size)
            stream.write(im.convert("RGBA").tobytes())
        sink.uint(specular, len(materials))
        for name, albedo, cut in materials:
            sink.string(name)
            sink.uint(albedo, int(cut))
        objects = merged(parts)
        sink.uint(len(objects))
        for vertices, batches in objects:
            sink.uint(len(vertices))
            stream.write(vertices.tobytes())
            sink.uint(len(batches))
            for material, triangles in batches.items():
                indices = np.concatenate(triangles)
                sink.uint(material, len(indices))
                stream.write(indices.astype("<u2").tobytes())
        sink.uint(len(clips))
        for bank, entries in clips.items():
            sink.uint(bank, max(entries) + 1, len(entries))
            for slot, clip in sorted(entries.items()):
                clip.write(sink, slot)
