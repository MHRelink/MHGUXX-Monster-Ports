# 司银龙 / Harudomerugu · MHF-Z → MHGU 1.4.0

**0.6.0 · 独立 Relink WASM 验证版，离线单人。** 已在 Windows 进入两条集会所任务，不代表已自然通关或逐招等价。这里仅提供移植代码与登记信息，安装包、原始素材、生成表和工具链不入库。

| 登记 / Reservation | 物种 | 任务 | 地图 / 区域 | 解锁参照 | 常态 / 怒态表 |
| --- | ---: | --- | --- | ---: | --- |
| [标准型](port.json) | 330 | 11914001 雪山流银 | 3 雪山 / 8 | 11106 | 147 / 148 |
| [辿异四星](../mhfz-em140-zenith/port.json) | 586 | 11914002 圣域的银刃 | 16 圣域 / 1 | 11408 | 483 / 487 |

**登记与安装目录不是一一对应的。** 仓库按物种分别预留图标、素材、报酬和任务路径。两型共用战斗逻辑与材料，当前只生成一个 `mhfz-em140` 目录，`mhfz-em140-zenith` 仅为辿异型占号。两项均保持 `reserved`，不生成酒馆路由。仓库的 `registry.py check --mods` 要求每目录一个物种及外置清单，会拒绝这个双物种、内嵌清单的包。下方 `verify.py` 核对两项预留与实际文件，不代替酒馆验收。启用前需先协调双形态归属，再验证酒馆接取、结算、回城与禁用回退。

This is an offline, **single WASM** build of both forms, not two installable ports. Both IDs are reserved pending Pub integration. The shared `--mods` validator does not accept this layout. No menu, shared tools, native hooks or SDK changes are included.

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

在仓库根目录设置好各输入路径。`RELINK_ROOT` 指向含 `runtime` 和 `sdk` 的检出目录；`WASM_CC` 是 Clang 可执行文件的完整路径。`--out` 必须是新目录。

```powershell
$port = 'ports/mhfz-em140'
$out = 'out/em140-060'
python -B -X utf8 tools/registry.py check
python -B -X utf8 "$port/build.py" --root $env:PORT_INPUT --tools $env:FRONTIER_TOOLS --sdk $env:RELINK_ROOT --cc $env:WASM_CC --out $out
if ($LASTEXITCODE) { throw 'em140 build failed' }
python -B -X utf8 "$port/verify.py" $out
if ($LASTEXITCODE) { throw 'em140 verification failed' }
python -B -X utf8 "$env:RELINK_ROOT/sdk/runtime-mod/rmod_check.py" "$out/runtime_mods/mhfz-em140"
```

- 仅安装输出的 `runtime_mods/mhfz-em140`。先退出游戏，移走旧版并备份；不要覆盖 `enabled.txt`，不要混用替换 `em074_01.arc` 或 `em074_02.arc` 的其他模组。启用后重启，使用隔离测试存档。无需 Forge 或 NRO。
- `ai.json`、`combat.json`、`content.json` 和生成的头文件只供本地核查，不是安装文件。`hunt_trace` 默认关闭。宿主日志中的 `attack open` 指判定窗开启，不等于击中。
- `fz_ai.py` 核对两版客户端的选招入口，再从本地 EMD 生成 7 对表、70 个距离档和 2,240 个签位。任务只用上表 4 张，483 与 487 权重相同。随机种子按实例维护，不与原版全局序列同步。
- `combat.py` 读取 92 行攻击来源，采用其中 49 行；两型分别有 30 和 27 个接触窗。位移仅使用水平根轨迹并适配转身。36 个音效请求、232 个特效事件中，音效有部分适配帧，特效有 156 条原表事件和 76 条适配事件。特效显示受宿主绘制预算限制。共用动作、特殊受击、部分离体位置、辿异 144 扩圈及 162/167 子判定仍有差异。

## 验证范围 / Test coverage

- 本地重建与验证包 29 个运行文件逐字节一致。SDK 检查 0 错误、0 警告。`verify.py` 对比 24 个 RomFS 路径、任务 ARC 和散装文件、物种、地图与出生区、报酬、内嵌清单和选招签位。另用本地 Node 模拟宿主核对 27,648 个选招组合；不代表物理判定实测。
- Windows `master-35b4798b-frontier1`，隔离存档，快捷出发、按键操作。单包两任务均进入战斗，宿主接收了场景和 PCM。雪山指定 8 区出发，猫车一次后退出；圣域从营地进场，三次猫车后任务失败。未改血量或强制击杀。静音测试，未核听感。
- 混装顺序为 `mhfz-em140` → `hypnoc-forest` 0.2.0，关闭 Forge 进入圣域；另叠加 10 个本地测试包副本进入雪山。两次均为两个 WASM 加载并注册成功。后一场中 `garuga-santa-bundle` 和 `zz-ol-expansion` 共 5 份随从装备清单因 `head_def` 解析失败。MH4G 基础和增量、MHXR、雷轰龙仅做路径静态检查。
- **未验证**：自然怒态和全部血量阶段、逐招判定及视听等价、成功讨伐结算、酒馆整合、Android、Switch 真机或联机。请勿将本分支视为已通过全程狩猎验证的正式版。
