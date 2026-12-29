"""Convert the normal em100 Hunter's Notes portrait to the GU quest icon cell."""
import struct
from sources import ICON, write
from iceborne import texture

CODE = 12000100  # private texture key; sent through manifest icons as a u32
PORTRAIT = dict(code=CODE, path=r"gui\icon\anjanath_mr")
RESOURCE = PORTRAIT["path"].replace("\\", "/") + ".tex"
SIZE = 36
# GU icon kind 3 uses the whole 36 x 36 cell. One uncompressed RGBA8 mip.
HEADER = struct.pack("<4s5I", b"TEX\0", 0x200080a0, (SIZE << 19) | (SIZE << 6) | 1,
                     0x00010701, 3 * 8 * 512, 0)


def attach(game, rom, monster, quest):
    rgba = texture(game / ICON, (SIZE, SIZE))
    if rgba.getextrema()[3] != (0, 255):
        raise ValueError("Expected the original transparent em100 portrait")
    raw = rgba.tobytes()
    # Tegra block-linear RGBA8. At this size there are three columns of 8 GOBs.
    surface = bytearray(3 * 8 * 512)
    for i in range(SIZE * SIZE):
        x, y = (i % SIZE) * 4, i // SIZE
        off = ((x // 64) * 8 + y // 8) * 512 + (x % 64 // 32) * 256
        off += (y % 8 // 2) * 64 + (x % 32 // 16) * 32 + (y % 2) * 16 + x % 16
        surface[off:off + 4] = raw[i * 4:i * 4 + 4]
    write(rom / RESOURCE, HEADER + surface)
    monster.pop("icon_tile", None)
    monster["icon_texture"] = PORTRAIT
    quest["icons"] = [CODE]
