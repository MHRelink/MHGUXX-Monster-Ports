# 司银龙 / Harudomerugu · MHF-Z → MHGU 1.4.0

**0.6.1 · 独立 Relink WASM + 可选集会酒馆入口，离线单人。** 已在 Windows 从集会酒馆进入两条任务，不代表已自然通关或逐招等价。这里仅提供移植代码与登记信息，安装包、原始素材、生成表和工具链不入库。

| 登记 / Reservation | 物种 | 任务 | 地图 / 区域 | 解锁参照 | 常态 / 怒态表 |
| --- | ---: | --- | --- | ---: | --- |
| [标准型](port.json) | 330 | 11914001 雪山流银 | 3 雪山 / 8 | 11106 | 147 / 148 |
| [辿异四星](../mhfz-em140-zenith/port.json) | 586 | 11914002 圣域的银刃 | 16 禁入区域 / 1 | 11408 | 483 / 487 |

在**集会酒馆 → 任务柜台 → 旧时代怪物**选择 ★「雪山流银」或 ★★★★「圣域的银刃」。两项都是 G 级，按当前角色的原版任务解锁情况显示。表中区域是怪物初始位置，玩家从营地出发。

两种形态各自登记物种、图标、报酬和任务路径，共用 `mhfz-em140` 一个运行目录。辿异型的 `runtime_module` 指向主包，不要再安装第二个目录。两项均为 `active`。`tools/registry.py` 根据登记生成 `hunts.tsv`，由仓库现有的 `hunt-collections` 读取。无需 Forge、NRO、定制宿主或额外的柜台钩子。

**One WASM, two G-rank hunts.** Enable `mhfz-em140` and the optional ABI 17 `hunt-collections` module, then restart. Select **Hunters’ Pub → Old Era Monsters → ★ or ★★★★**. Without the menu, both unlocked hunts remain under the original G-rank listings. Windows solo playtests cover departure and a failed Zenith hunt back to town, not a successful clear.

## 自备输入 / Local inputs

需要 Python 3.10+、Pillow、带 `wasm-ld` 的 Clang、包含 WASM 和怪物 V2 接口的 Relink 源码根目录，以及本地任务工具 `frontier_quest.py`。测试使用 Relink SDK 提交 `553b7a0`、NDK 27.0 的 Clang 和 Pillow 13.0。这里不使用 4G 的 `build_port.py`。仅使用自己有权使用的本地文件。

`--root` 下的目录约定如下。`em140` 需要先前转换好的 0.3 资源和特效层，不是直接从游戏安装目录一键构建。`--tools` 指向你信任的本地 `frontier_quest.py` 所在目录，脚本的 SHA-256 必须与 `build.py` 中的值一致。客户端 DLL 仅读取，不执行。不要用 `python -O` 关闭输入检查。

```text
04_assets/
  MHGU_romfs/romfs/nativeNX/loc/arc/quest/     # q0011408.arc, q0011353.arc, q0041016.arc
  MHF-Z/
    mhfo.dll
    mhfo-hd.dll
    dat/micon128.bin
  em140/
    combat-test/em074_01_audio.arc
    combat-test/em074_02_audio_plus.arc
    dat-plain/mhfemd.bin
    dat-plain/mhfsdt.bin
    reference/layer-1.bin ... layer-7.bin
```

## 构建与核对 / Build and verify

在仓库根目录运行。`RELINK_ROOT` 指向含 `runtime` 和 `sdk` 的检出目录，`WASM_CC` 是 Clang 路径。入口另需 `PORT_SDK`（含 `mod_native.h` 的 ABI 17 目录，实测 `35b4798`）、`PORT_CC`（MinGW-w64 x64 GCC）和 `PORT_NDK`（Android NDK 根目录）。两处 `--out` 均用不存在的新目录。只构建 WASM 可跳过菜单构建和复制。

```powershell
$ErrorActionPreference = 'Stop'
$port = 'ports/mhfz-em140'
$out = 'out/em140-061'
$menu = 'out/menu-061'
python -B -X utf8 "$port/build.py" --root $env:PORT_INPUT --tools $env:FRONTIER_TOOLS --sdk $env:RELINK_ROOT --cc $env:WASM_CC --out $out
if ($LASTEXITCODE) { throw 'em140 build failed' }
python -B -X utf8 tools/build_menu.py --sdk $env:PORT_SDK --cc $env:PORT_CC --ndk $env:PORT_NDK --out $menu
if ($LASTEXITCODE) { throw 'Pub build failed' }
Copy-Item -LiteralPath "$menu/runtime_mods/hunt-collections" -Destination "$out/runtime_mods/" -Recurse
python -B -X utf8 tools/registry.py check --mods "$out/runtime_mods"
if ($LASTEXITCODE) { throw 'registry check failed' }
python -B -X utf8 "$port/verify.py" $out
if ($LASTEXITCODE) { throw 'em140 verification failed' }
python -B -X utf8 "$env:RELINK_ROOT/sdk/runtime-mod/rmod_check.py" "$out/runtime_mods/mhfz-em140"
```

- 退出游戏，备份存档和旧目录。将输出的两个 `runtime_mods` 子目录合并到 Relink 数据根目录下的 `runtime_mods`，启用两者并重启。不要覆盖 `enabled.txt`；自定义菜单表应先合并登记再生成，不要同时启用多个柜台入口或其他替换 `em074_01.arc` / `em074_02.arc` 的包。
- `mhfz-em140/content.json` 是 WASM 内嵌清单的逐字节核对副本，随包保留，不重复注册。构建目录根部的 `ai.json`、`combat.json` 和生成头文件不安装。`hunt_trace` 默认关闭。日志 `attack open` 只表示攻击窗开启，不代表击中。
- 0.6.1 修正了两张任务图标的 TEX 数据长度，图标编号独立，暂用同一头像。战斗 WASM 和战斗资源与 0.6.0 相同。
- `fz_ai.py` 核对两版客户端的选招入口，再从本地 EMD 生成 7 对表、70 个距离档和 2,240 个签位。任务只用上表 4 张，483 与 487 权重相同。随机种子按实例维护，不与原版全局序列同步。
- `combat.py` 读取 92 行攻击来源，采用其中 49 行；两型分别有 30 和 27 个接触窗。位移仅使用水平根轨迹并适配转身。36 个音效请求、232 个特效事件中，音效有部分适配帧，特效有 156 条原表事件和 76 条适配事件。特效显示受宿主绘制预算限制。共用动作、特殊受击、部分离体位置、辿异 144 扩圈及 162/167 子判定仍有差异。

## 验证范围 / Test coverage

- 重新构建的怪物目录 30 个文件与测试副本逐字节一致。两模块的 SDK 检查均为 0 错误、0 警告。`verify.py` 与 `registry.py` 核对两条路由、24 个 RomFS 路径、图标、任务 ARC 及每条任务的 9 个散装文件、物种、地图和出生区、报酬、清单及选招签位。另用本地 Node 模拟宿主核对 27,648 个选招组合，不代表物理判定实测。
- Windows x64 `master-35b4798b-frontier1`，断网、静音、隔离存档。自动进镇后用按键到柜台选任务，未指定任务、强制击杀或修改血量。入口在前测标准型，反序测辿异型；两条图标、星级、接取和出发正常。雪山从营地跨区，未从柜台一路打到 8 区。另一次旧版单包测试直接指定 8 区进战，不能视为自然跑图。
- 辿异型从营地进战，宿主记录了 483 表、攻击窗、贴图场景和 PCM 请求；三次猫车后显示任务失败，回到酒馆。只启用怪物时，两项回到原生 G★ / G★★★★ 列表。只启用入口且没有其他适用的怪物包时，柜台保持原来的五行。
- 联合登记保留原六项和树海眠鸟三项，共 11 条。`hunt-collections` → `mhfz-em140` → `hypnoc-forest` 0.3.0：当前角色显示 5 项 G 级，关闭 Forge 进入辿异战斗；另叠加十个测试包副本时，★ 列表内标准型和眠鸟并列，选雪山后正常出发。两轮均 3 个 Runtime Mods 加载、0 个失败。十包混装时 `garuga-santa-bundle` 和 `zz-ol-expansion` 另有 5 份随从装备清单因 `head_def` 不被识别而解析失败，未改动第三方包。MH4G 基础和增量、MHXR、雷轰龙仅检查路径。
- **未验证**：自然成功讨伐、胜利报酬与完成记录、全部血量阶段和怒态、逐招判定及视听等价。Android ARM64 入口仅编译；联机和 Switch 未测。
