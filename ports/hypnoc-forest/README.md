# 眠鸟 / Hypnocatrice · 树海三种 / Great Forest trio

**MHF-Z → MHGU 1.4.0 · Relink WASM 0.3.0 · 离线单人 / Offline solo**

在集会酒馆打开 **任务柜台 → 旧时代怪物**，选已解锁的 G 级星数。三项都是 50 分钟讨伐任务，目标在树海 7 区。由营地经 6 区前往 7 区，横向避开睡眠吐息，近身提防连踢。

At the Hunters’ Pub, open **Old Era Monsters** and select an unlocked G rank. Each hunt gives you 50 minutes to slay the target in Area 7. Travel through Area 6, sidestep sleep breath and watch for kicks up close.

| 目标 / Target | 任务 / Hunt | 星级 / Rank | 物种 / Species | 任务号 / Quest | 图标 / Icon | 解锁参照 / Unlock |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| [眠鸟 Hypnocatrice](port.json) | 树海的催眠曲 / Great Forest Lullaby | G★1 | 174 | 11974001 | 19774 | 11106 |
| [苍眠鸟 Breeding Hypnocatrice](../mhfz-em078) | 树海的苍蓝求偶歌 / Courtship in Blue | G★2 | 430 | 11974002 | 19778 | 11203 |
| [苍白眠鸟 Silver Hypnocatrice](../mhfz-em082) | 银羽掠过树海 / Silver over the Forest | G★3 | 686 | 11974003 | 19782 | 11302 |

三种分别登记。两份变种登记的 `runtime_module` 均指向 `hypnoc-forest`，仅本目录提供树海（地图 78）。酒馆由仓库的 [登记工具](../../tools/registry.py) 生成任务表。三项使用同一个运行目录，各有独立任务、图标和完成记录。

Each form has a separate reservation. The variants point to `hypnoc-forest` through `runtime_module`. This module alone provides map 78. The [registry](../../tools/registry.py) routes all three quests to one runtime directory and keeps their quest IDs, icons and completion records separate.

[三种数据 / Forms](birds.py) · [资源 / Resources](assets.py) · [动作 / Motions](motions.py) · [选招 / AI](fz_ai.py) · [控制器 / Controller](main.c) · [音效 / Sounds](voices.py) · [酒馆 / Pub](pub.py)

<a id="build"></a>
## 本地构建 / Local build

需要 Python 3.10+、支持 wasm32 的 Clang、Relink 源码（验证版本 `553b7a0`）和 FFmpeg。可用 `FFMPEG` 指定可执行文件。Linux 也可用 libvorbis。优先使用 wasm-ld，缺少时可用 Clang 18 与 [单目标文件链接器](link_wasm.py)。请保留 Python 断言。

Use Python 3.10+ with assertions enabled, Clang targeting wasm32, Relink sources (tested at `553b7a0`) and FFmpeg on PATH or via `FFMPEG`. Linux can also use libvorbis. The builder uses wasm-ld if available and supports a [single-object fallback](link_wasm.py) with Clang 18.

只使用有权使用的本地素材。将 `PORT_INPUT` 设为 `04_assets` 的父目录，或用 [构建参数](inputs.py) 直接指定各路径。还需之前转制的 em112 骨架与网格、树海基础包和对应的地图更新。构建会校验素材与工具的哈希。客户端 DLL 仅读取。

Provide lawful local inputs. Point `PORT_INPUT` at the parent of `04_assets` or pass individual paths using the [input options](inputs.py). The build also needs the converted em112 rig and mesh, the original Great Forest package and the matching map update. It checks input hashes and reads the client DLLs as data.

~~~text
04_assets/
  MHGU_romfs/romfs/nativeNX/loc/arc/quest/
    q0011106.arc  q0011203.arc  q0011302.arc  q0011408.arc  q0041016.arc
  MHF-Z/
    mhfo.dll  mhfo-hd.dll
    dat/micon128.bin
    dat/emmodel/em074.pac  em078.pac  em082.pac
    dat/sound/em074.snp  em078c.snp  em082c.snp
  hypnoc/
    em112_00.arc
    forest.zip
    map-com-1228.zip
~~~

| 变量 / Variable | 内容 / Value |
| --- | --- |
| `FRONTIER_TOOLS` | 含 `frontier_quest.py` 的目录 / Directory containing the local quest helper |
| `FZ_READER` | 本地 `verify_lance.py` 文件 / Path to the reviewed resource reader |
| `RELINK_ROOT` | 含 `runtime` 和 `sdk/runtime-mod/wasm` 的根目录 / Relink source root |
| `WASM_CC` | 编译器路径，默认 `clang` / Clang executable, defaults to `clang` |

在仓库根目录使用新输出目录。也可运行 `build.py --help` 查看 `--fz`、`--gu`、`--model`、`--forest` 和 `--patch` 等路径选项。

Run from the repository root with a fresh output directory. See `build.py --help` for per-file overrides.

~~~powershell
$port = 'ports/hypnoc-forest'
$out = 'out/hypnoc'
python -B -X utf8 tools/registry.py check
python -B -X utf8 "$port/build.py" --out $out
if ($LASTEXITCODE) { throw 'Hypnocatrice build failed' }
python -B -X utf8 "$port/verify.py" --out $out
python -B -X utf8 "$env:RELINK_ROOT/sdk/runtime-mod/rmod_check.py" "$out/runtime_mods/hypnoc-forest"
python -B -X utf8 tools/registry.py check --mods "$out/runtime_mods"
~~~

## 酒馆与安装 / Pub and installation

1. 按[双端构建说明](../../BUILD.md)从同一份登记构建酒馆。在新的测试目录合并两个输出的 `runtime_mods`，用下方命令检查。现有自定义酒馆请先备份并合并登记，避免覆盖其他任务。
2. 退出游戏，备份存档，只安装 `hypnoc-forest` 和 `hunt-collections` 各一份。启用后重启。旧版眠鸟使用相同目录。停用怪物后重启，柜台会跳过这三项。
3. `out/hypnoc/hunts.tsv` 是核对副本。实际酒馆表由 `tools/build_menu.py` 生成。输出根目录的其他中间文件也无需安装。

Build [the shared menu](../../BUILD.md) from the same checkout. Combine the two `runtime_mods` outputs in a fresh test tree and check it below. Preserve any custom registrations when updating an existing menu. Back up saves, close the game, install one copy each of `hypnoc-forest` and `hunt-collections`, enable both and restart. Disabling the monster module and restarting hides these hunts. Only install the runtime directories. The top-level `hunts.tsv` is for comparison.

~~~powershell
python -B -X utf8 tools/registry.py check --mods out/play/runtime_mods
~~~

## 单独退役 / Retiring a form

按[退役说明](../../CONTRIBUTING.md#retirement)重建。即使退役普通眠鸟，树海 78 和运行目录 `hypnoc-forest` 仍由剩余形态使用。原始形态索引和共用 AI、音频表保持不变，仍需三套本地输入。构建只生成启用形态的怪物、任务及图标。三种全部退役后移除本模块，仅重建酒馆。

Follow the [retirement steps](../../CONTRIBUTING.md#retirement). Map 78 and the runtime ID stay in place even if the normal form retires. The original variant indices and shared AI and audio tables still require all three local inputs. The builder emits monsters, quests and icons only for active forms. Remove the module and rebuild only the Pub after the last form retires.

## 验证 / Verification

下列测试分别核对动作采样、酒馆解锁与停用、WASM 回调。柜台测试使用本机 C 编译器（可通过 `HOST_CC` 指定）。最后一项仅限 Linux x86-64，需将 `WAMR_CORE` 指向本地 WAMR 2.3.0 的 `core`。

These optional tests compare pose samples, simulate Pub filtering and run WASM callbacks. Use a host C compiler for the Pub test (`HOST_CC`). The last test requires Linux x86-64 and `WAMR_CORE` pointing to a local WAMR 2.3.0 `core` directory.

~~~powershell
python -B -X utf8 "$port/tests/poses.py" --out $out
python -B -X utf8 "$port/tests/counter.py" --out $out
python -B -X utf8 "$port/tests/wamr.py" --out $out
~~~

**实测范围**涵盖离线重建、三种任务资源、登记、模拟柜台和 WAMR 解释器。Windows 与 Android 游戏内的接取、战斗、结算和回城仍待验证。

**Coverage** includes local builds, quest resources, the registry, simulated Pub interactions and the WAMR interpreter. In-game acceptance, combat, completion and return remain unverified on Windows and Android.
