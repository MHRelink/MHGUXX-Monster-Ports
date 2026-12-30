"""Build the GU 1.4.0 Pub menu with Python 3, MinGW-w64 and the Android NDK."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
MENU = ROOT / "menu"
MODULE = Path("runtime_mods") / "hunt-collections"
FILES = ("mod.ini", "hunts.tsv", "collections.dll", "libcollections.so")


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, required=True, help="Relink ABI 17 directory containing mod_native.h")
    parser.add_argument("--cc", required=True, help="MinGW-w64 x86_64 GCC path or command")
    parser.add_argument("--ndk", type=Path, required=True, help="Android NDK root (r27c recommended)")
    parser.add_argument("--out", type=Path, required=True, help="New directory for the dual-platform runtime_mods tree")
    parser.add_argument("--zip", type=Path, help="Also create one new Relink ZIP, including --notes")
    parser.add_argument("--notes", type=Path, help="UTF-8 bilingual installation notes to include at the ZIP root")
    args = parser.parse_args()
    if bool(args.zip) != bool(args.notes):
        parser.error("Use --zip and --notes together")
    for target in (args.out, args.zip):
        if target is not None and os.path.lexists(target):
            parser.error(f"Refusing to replace {target}")
    if args.zip and (args.zip.suffix.lower() != ".zip" or args.zip.absolute() == args.out.absolute()):
        parser.error("Choose a distinct .zip path")
    if args.notes and args.notes.suffix.lower() not in (".txt", ".md"):
        parser.error("Expected .txt or .md installation notes")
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
    notes = args.notes.read_text("utf-8-sig").strip() if args.notes else None
    if notes is not None and (not notes or "\0" in notes):
        raise ValueError("Expected nonempty UTF-8 installation notes")
    env = dict(os.environ, PATH=str(args.cc.parent) + os.pathsep + os.environ.get("PATH", ""))
    target = subprocess.check_output([args.cc, "-dumpmachine"], env=env, text=True).strip()
    if not target.startswith("x86_64-") or "mingw" not in target:
        raise ValueError(f"Expected a Windows x64 MinGW compiler, got {target}")

    # Never compile into an existing installation. Only expose the completed tree.
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".menu-build-", dir=args.out.parent) as work:
        mod = Path(work) / MODULE
        mod.mkdir(parents=True)
        subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT / "tools/registry.py",
                        "render", "--out", mod / "hunts.tsv"], check=True)
        common = ["-std=c11", "-O2", "-shared", "-s", "-I", args.sdk, "-Wall", "-Wextra", "-Werror",
                  MENU / "collections.c"]
        subprocess.run([args.cc, *common, "-static-libgcc", "-o", mod / "collections.dll"],
                       env=env, check=True)
        subprocess.run([args.clang, *common, "--target=aarch64-linux-android29", "-fPIC", "-fvisibility=hidden",
                        "-Wl,--no-undefined,-z,max-page-size=16384", "-o", mod / "libcollections.so"], check=True)
        shutil.copyfile(MENU / "mod.ini", mod / "mod.ini")
        for name in FILES:
            if not (mod / name).is_file() or not (mod / name).stat().st_size:
                raise ValueError(f"Missing or empty {name}")
        args.out.mkdir()
        mod.parent.rename(args.out / MODULE.parent)
    print("Windows x64 + Android ARM64:", args.out / MODULE)
    if args.zip:
        args.zip.parent.mkdir(parents=True, exist_ok=True)
        with ZipFile(args.zip, "x", compression=ZIP_DEFLATED) as archive:
            for name in FILES:
                archive.write(args.out / MODULE / name, (MODULE / name).as_posix())
            archive.writestr(args.notes.name, (notes + "\n").encode("utf-8-sig"))
        print("Relink ZIP:", args.zip)


if __name__ == "__main__":
    try:
        build(arguments())
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(str(exc)) from exc
