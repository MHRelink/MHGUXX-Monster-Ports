"""Write 2D MT Framework v160 textures for the monster asset builders.

Input is an H x W x 4 uint8 image. BC4 takes R, BC5 takes RG, BC3 keeps
independent alpha, and BC1 uses one-bit coverage. No external tools needed.
"""

import struct

import numpy as np


FORMATS = {
    0x13: ("BC1", 4, 4, 8),
    0x17: ("BC3", 4, 4, 16),
    0x19: ("BC4", 4, 4, 8),
    0x1F: ("BC5", 4, 4, 16),
}


def _scalar_codes():
    # For a given endpoint span, tabulate the nearest of the eight
    # representable values. Measure distances downwards from endpoint 0.
    spans = np.arange(256, dtype=np.int16)
    distances = (spans[:, None] * np.arange(8, dtype=np.int16) + 6) // 7
    nearest = np.abs(distances[:, None, :] - spans[None, :, None]).argmin(2)
    return np.array([0, 2, 3, 4, 5, 6, 7, 1], dtype=np.uint64)[nearest]


_SCALAR_CODES = _scalar_codes()
_SHIFT3 = np.arange(16, dtype=np.uint64) * 3 + 16
_SHIFT2 = np.arange(16, dtype=np.uint32) * 2


def _bc4(samples):
    high, low = samples.max(1), samples.min(1)
    indices = _SCALAR_CODES[(high - low)[:, None], high[:, None] - samples]
    words = (indices << _SHIFT3).sum(1) | high | (low.astype(np.uint64) << 8)
    return words.astype("<u8", copy=False).view("u1").reshape(-1, 8)


def _rgb565(rgb):
    levels = np.array([31, 63, 31], dtype=np.float32)
    r, g, b = np.rint(rgb * (levels / 255)).astype(np.uint32).T
    return (r << 11) | (g << 5) | b


def _expand565(words):
    r, g, b = words >> 11, (words >> 5) & 63, words & 31
    return np.stack(((r << 3) | (r >> 2), (g << 2) | (g >> 4),
                     (b << 3) | (b >> 2)), axis=1).astype(np.float32)


def _colour(pixels, cutout):
    rgb = pixels[:, :, :3].astype(np.float32)
    visible = pixels[:, :, 3] >= 128 if cutout else np.ones(rgb.shape[:2], bool)
    transparent = ~visible.all(1)
    # Approximate the principal colour axis of each block. Invisible texels
    # must not move the endpoints of a cutout's visible colours.
    counts = np.maximum(visible.sum(1, dtype=np.float32), 1)
    centre = (rgb * visible[:, :, None]).sum(1) / counts[:, None]
    delta = (rgb - centre[:, None]) * visible[:, :, None]
    covariance = delta.swapaxes(1, 2) @ delta
    row = np.arange(len(rgb))
    axis = covariance[row, covariance.diagonal(axis1=1, axis2=2).argmax(1)]
    projection = (delta @ (covariance @ axis[:, :, None]))[:, :, 0]
    left = _rgb565(rgb[row, np.where(visible, projection, np.inf).argmin(1)])
    right = _rgb565(rgb[row, np.where(visible, projection, -np.inf).argmax(1)])
    swap = (left < right) ^ transparent
    first, second = np.where(swap, right, left), np.where(swap, left, right)

    # Select against the actual quantized palette. In BC1 the lower
    # endpoint first reserves selector 3 for fully transparent texels.
    a, b = _expand565(first), _expand565(second)
    c = np.where(transparent[:, None], (a + b) // 2, (2 * a + b) // 3)
    palette = np.stack((a, b, c, (a + 2 * b) // 3), axis=1)
    costs = (palette * palette).sum(2)[:, None, :] - 2 * (rgb @ palette.swapaxes(1, 2))
    costs[transparent, :, 3] = np.inf
    indices = np.where(visible, costs.argmin(2), 3).astype(np.uint32)
    words = np.empty((len(rgb), 2), dtype="<u4")
    words[:, 0] = first | (second << 16)
    words[:, 1] = (indices << _SHIFT2).sum(1, dtype=np.uint32)
    return words.view("u1")


def encode_blocks(rgba, fmt):
    """Return row-major blocks as (ceil(H/4), ceil(W/4), bytes_per_block)."""
    image = np.asarray(rgba)
    if (image.dtype != np.uint8 or image.ndim != 3 or image.shape[2] != 4
            or min(image.shape[:2]) < 1 or fmt not in FORMATS):
        raise ValueError("Expected nonempty uint8 RGBA and a supported BC format")
    h, w = image.shape[:2]
    ny, nx = (h + 3) // 4, (w + 3) // 4
    out = np.empty((ny, nx, FORMATS[fmt][3]), dtype=np.uint8)
    # Bound working memory for both full atlases and N x 4 sparse strips.
    rows = max(1, 16384 // nx)
    for top in range(0, ny, rows):
        band = image[4 * top:4 * (top + rows)]
        if len(band) % 4 or w % 4:
            band = np.pad(band, ((0, -len(band) % 4), (0, -w % 4), (0, 0)), mode="edge")
        tiles = band.reshape(-1, 4, nx, 4, 4).transpose(0, 2, 1, 3, 4)
        pixels = tiles.reshape(-1, 16, 4)
        dst = out[top:top + rows].reshape(-1, out.shape[2])
        if fmt in (0x13, 0x17):
            dst[:, -8:] = _colour(pixels, fmt == 0x13)
            if fmt == 0x17:
                dst[:, :8] = _bc4(pixels[:, :, 3])
        else:
            dst[:, :8] = _bc4(pixels[:, :, 0])
            if fmt == 0x1F:
                dst[:, 8:] = _bc4(pixels[:, :, 1])
    return out


def _layout(rows, pitch):
    # A Tegra GOB holds eight 64-byte lines. Stack up to 16 GOBs before
    # advancing one column, rounding small stacks up to a power of two.
    stack = 1 << min(4, ((rows - 1) // 8).bit_length())
    return (rows + 8 * stack - 1) // (8 * stack), (pitch + 63) // 64, stack


def swizzle_mip(blocks, w, h, bw, bh, bpb):
    """Tile a mip, including any source blocks retained without re-encoding."""
    rows, cols = (h + bh - 1) // bh, (w + bw - 1) // bw
    if blocks.shape != (rows, cols, bpb) or blocks.dtype != np.uint8:
        raise ValueError("Block grid does not match mip dimensions")
    bands, columns, stack = _layout(rows, cols * bpb)
    surface = np.zeros((bands * stack * 8, columns * 64), dtype=np.uint8)
    surface[:rows, :cols * bpb] = blocks.reshape(rows, cols * bpb)
    # Each 64-byte row splits into two halves, then two 16-byte sectors.
    # Interleave these with row pairs and the low row bit within the GOB.
    sectors = surface.reshape(bands, stack, 4, 2, columns, 2, 2, 16)
    return sectors.transpose(0, 4, 1, 5, 2, 6, 3, 7).tobytes()


def _pack_tex(w, h, levels, fmt, offsets, payload, unk1, unused, alpha, unk2, unk3):
    """Assemble a v160 header with offsets relative to the start of mip 0."""
    if (not 1 <= w <= 8191 or not 1 <= h <= 8191 or fmt not in FORMATS
            or not 1 <= levels <= max(w, h).bit_length() or len(offsets) != levels):
        raise ValueError("Invalid 2D TEX dimensions, format or mip count")
    _, bw, bh, bpb = FORMATS[fmt]
    size = 0
    for level, offset in enumerate(offsets):
        if offset != size:
            raise ValueError(f"Unexpected TEX offset at mip {level}")
        rows = (max(1, h >> level) + bh - 1) // bh
        cols = (max(1, w >> level) + bw - 1) // bw
        bands, columns, stack = _layout(rows, cols * bpb)
        size += bands * columns * stack * 512
    if len(payload) != size:
        raise ValueError("TEX payload size does not match the mip chain")
    flags = 160 | (unk1 << 12) | (unused << 24) | (alpha << 28)
    dims = levels | (w << 6) | (h << 19)
    header = struct.pack(f"<4sIIBBHI{levels}I", b"TEX\0", flags, dims,
                         unk2, fmt, unk3, size, *offsets)
    return header + payload
