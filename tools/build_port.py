"""Build a registered 4G port from locally supplied GU and 4G files."""

import argparse
import re
import registry as catalog
import map_port
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

TOOLS = Path(__file__).resolve().parent
PORTS = TOOLS.parent / "ports"
TARGETS = sorted(p.parent.name for p in PORTS.glob("*/recipe.py"))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("module", choices=TARGETS)
    parser.add_argument("--root", type=Path, required=True, help="Parent of 04_assets")
    parser.add_argument("--sdk", type=Path, required=True, help="Relink runtime directory with mod_native.h")
    parser.add_argument("--cc", required=True, help="MinGW-w64 x86_64 GCC path or command")
    parser.add_argument("--ndk", type=Path, required=True, help="Android NDK root (r27c recommended)")
    parser.add_argument("--out", type=Path, required=True, help="New directory for the dual-platform runtime_mods tree")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Asset layout checks require Python without -O or PYTHONOPTIMIZE")
    if os.path.lexists(args.out):
        parser.error(f"Refusing to replace {args.out}")
    args.root = args.root.expanduser().resolve()
    assets = args.root / "04_assets"
    for path in ("MHGU_romfs/romfs/nativeNX", "MH4G romfs/000400000011D700/data"):
        if not (assets / path).is_dir():
            parser.error(f"Missing asset directory {assets / path}")
    code = assets / "MH4G exefs/exefs_up/code.bin"
    if not code.is_file() or code.stat().st_size != 16134144:
        parser.error(f"Expected the 4G 1.2 executable at {code}")
    if not (args.sdk / "mod_native.h").is_file():
        parser.error("--sdk must contain mod_native.h")
    cc = shutil.which(args.cc)
    if not cc:
        parser.error("Could not locate the compiler supplied with --cc")
    args.cc = Path(cc).absolute()
    host = {"win32": "windows-x86_64", "linux": "linux-x86_64", "darwin": "darwin-x86_64"}.get(sys.platform)
    if not host:
        parser.error(f"Unsupported NDK host {sys.platform}")
    args.clang = args.ndk / "toolchains/llvm/prebuilt" / host / "bin" / ("clang.exe" if os.name == "nt" else "clang")
    if not args.clang.is_file():
        parser.error(f"Missing NDK compiler at {args.clang}")
    return args


def build(args):
    env = dict(os.environ, PATH=str(args.cc.parent) + os.pathsep + os.environ.get("PATH", ""))
    target = subprocess.check_output([args.cc, "-dumpmachine"], env=env, text=True).strip()
    if not target.startswith("x86_64-") or "mingw" not in target:
        raise ValueError(f"Expected a Windows x64 MinGW compiler, got {target}")

    source = PORTS / args.module
    data = catalog.load()
    catalog.validate(data)
    port = data[args.module]
    name = port["name"].split(" / ")[-1]
    if port["state"] != "active":
        raise ValueError("Set the local test branch to active before building")
    registry = [sys.executable, "-B", "-X", "utf8", TOOLS / "registry.py"]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".port-", dir=args.out.parent) as work:
        run = Path(work).resolve()
        table = run / "hunts.tsv"
        subprocess.run([*registry, "render", "--out", table], check=True)
        os.environ["MH_PORT_ROOT"] = str(args.root)
        os.environ["MH_PORT_ROUTES"] = str(table)
        os.environ["MH_PORT_CLANG"] = str(args.clang.resolve())
        sys.dont_write_bytecode = True
        sys.path[:0] = [str(TOOLS), str(source)]
        import recipe
        if recipe.MOD != args.module:
            raise ValueError("Recipe/module mismatch")
        short, version = recipe.LIBRARY, recipe.VERSION
        if not re.fullmatch("[a-z][a-z0-9_]*", short) or not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            raise ValueError("Invalid library name or version")
        mod = run / "runtime_mods" / args.module
        mod.mkdir(parents=True)
        recipe.build(mod, run)
        (mod / "mod.ini").write_text(f"""[mod]
id = {args.module}
name = {name}
version = {version}
api = 1
game = 1.4.0
kind = native
native = {short}.dll
native_windows_x86_64 = {short}.dll
native_android_aarch64 = lib{short}.so
""", encoding="utf-8", newline="\n")
        from xianjue import compile_fx
        extra = compile_fx(args.root, source, run, mod)
        flags = ["-std=c11", "-O2", "-shared", "-s", "-I", run, "-I", args.sdk, "-Wall", "-Wextra",
                 "-Werror", source / "native.c", *extra]
        subprocess.run([args.cc, *flags, "-o", mod / f"{short}.dll"], env=env, check=True)
        subprocess.run([args.clang, *flags, "--target=aarch64-linux-android29", "-fPIC", "-fvisibility=hidden",
                        "-ldl", "-lm", "-Wl,--no-undefined,-z,max-page-size=16384", "-o", mod / f"lib{short}.so"], check=True)
        for q in port["quests"]:
            if "template" in q:
                donor = args.root / "04_assets/MHGU_romfs/romfs/nativeNX/loc/arc/quest" / f"q{q['template']:07}.arc"
                mod = map_port.build(mod, donor, q["id"], port["species"], q["map"], run / f"stage-{q['id']}")
        subprocess.run([*registry, "check", "--mods", mod.parent], check=True)
        args.out.mkdir()
        mod.parent.rename(args.out / "runtime_mods")
    print("Windows x64 + Android ARM64:", args.out / "runtime_mods" / args.module)


if __name__ == "__main__":
    try:
        build(arguments())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc
