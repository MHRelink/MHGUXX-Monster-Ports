# 曙光冰狼龙 / Sunbreak Lunagaron · v0.7-Relink

[登记 / Registry](port.json) · [构建环境 / Build setup](../../BUILD.md) · [共享构建器 / Shared builder](../../tools/build_modern.py)

普通冰狼龙 `em133_00` 对应 GU 物种 181、任务和图标 12000133、报酬编号 91181。离线单人任务位于塔之秘境（地图 17），可讨伐或捕获。启用酒馆菜单时选「新时代怪物」★★★，单装从下位 ★★★ 进入。

The regular `em133_00` uses GU species 181, quest and icon 12000133, and reward suffix 91181. This offline solo hunt supports slaying and capture in Forlorn Arena (map 17). Select New Era Monsters ★★★ with the Pub menu enabled, or Low Rank ★★★ with this module alone.

## 本地输入 / Local inputs

| 变量 / Variable | 本机准备 / Supply locally |
| --- | --- |
| `PORT_INPUT` | `04_assets` 的父目录。GU 1.4.0 数据位于 `04_assets/MHGU_romfs/romfs/nativeNX`。也可用 `--gu` 指定 `nativeNX`。 / Parent of `04_assets`. Use the GU 1.4.0 tree shown here or point `--gu` directly at `nativeNX`. |
| `MHGU_NSW` | 曙光 Switch 的 `romfs`，含 `re_chunk_000.pak` 和配套补丁。已知输入包含 patch_016，共用猎人拘束动作图来自 patch_015。 / Switch Sunbreak `romfs` with the base PAK and overlays. The reference dump includes patch_016. The common player restraint graph comes from patch_015. |
| `MHGU_TOOLS` | 外部开发工具根目录，见下表。 / Root of the external tools listed below. |

GU 需要 `arc/enemy/` 下的 `em030_00.arc`、`em043_00.arc` 和 `loc/arc/quest/` 下的 `q0010334.arc`、`q0010717.arc`、`q0041016.arc`、`q0010643.arc`。最后一份提供塔之秘境出生点。

Supply the two enemy archives and four quest archives listed above in the GU dump. The last quest provides the spawn in Forlorn Arena.

| `MHGU_TOOLS` 下的目录或文件 / Path under `MHGU_TOOLS` | 用途 / Purpose |
| --- | --- |
| `reasy-8c35b7c/source`, `reasy-8c35b7c/python` | 匹配 Python 的 fastmesh 扩展，含枚举和 RSZ 表的 REasy / REasy with a matching fastmesh extension, enums and RSZ definitions |
| `re-engine/RE_RSZ/rszmhrise.json`, `re-engine/REE.PAK.Tool/Projects/MHR_NSW_Release.list` | 碰撞体、思考表和动作参数 / Collision shapes, AI and motion parameters |
| `mhw_audio_tools/wwiser-master/wwiser.py`, `mhw_audio_tools/vgmstream-r2168/vgmstream-cli.exe` | 本地音频事件及采样 / Local sound events and samples |

## 构建 / Build

在 Windows x64 按构建说明准备 Python 依赖、Rust 写入器依赖、Relink SDK、GCC 和 Android NDK。以下命令在仓库根目录的 PowerShell 执行，输出目录须未占用。保留 Python 断言，版本与布局检查依赖这些断言。

Prepare the Python packages, Rust writer dependencies, Relink SDK, GCC and Android NDK on Windows x64 as described in the build guide. Run in PowerShell at the repository root with a fresh output directory. Leave Python assertions enabled for the input version and layout checks.

~~~powershell
$native = @('--sdk', $env:PORT_SDK, '--cc', $env:PORT_CC, '--ndk', $env:PORT_NDK)
python -B -X utf8 tools/build_modern.py sunbreak-lunagaron @native --root $env:PORT_INPUT --tools $env:MHGU_TOOLS --sunbreak $env:MHGU_NSW --out out/luna
~~~

共享构建器创建独立工作目录并提供写入器和运行时头文件。以下为内部执行顺序，排错时按失败步骤定位。无需已有冰狼龙 MOD。

The shared builder prepares a fresh workspace, the writer and runtime headers. Use the order below to identify a failed stage. No previous Lunagaron build is required.

1. `catalog.py` → `data.py` → `think_data.py` → `params/motions.py` — 动作事件、碰撞、AI 和动作状态图 / motion events, contacts, AI and motion graphs.
2. [stage07.py](stage07.py) 调用 [build.py](build.py) 生成模型、三组动作、判定、报酬和图标，转换为标准酒馆任务。检查 627 个动作、52 行攻击、505 个命中窗口以及任务和报酬链接。 / Generates the model, three motion banks, collisions, rewards and icon, then emits a stock Hub hunt. Checks 627 moves, 52 attack rows, 505 hit windows, and the quest and reward links.
3. `vfx/catalog_fx.py` → `vfx/bake_fx.py` → `audio/build_audio.py` — 从本机资源构建特效和音频 / build effects and sound from local inputs.
4. [luna.c](luna.c) — 编译 Windows x64 的 `luna.dll` 和 Android ARM64 的 `libluna.so`，共用 `runtime_mods/sunbreak-lunagaron` / compile both libraries for the same runtime module.

仅提交自制源码、说明和登记。游戏转储、第三方工具及源码、生成表、媒体、库和运行目录留在本机。

Commit only original source, documentation and registration. Keep dumps, third-party tools and their source, generated tables, media, native libraries and workspaces local.
