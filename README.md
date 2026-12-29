# MHGUXX Monster Ports · 怪物移植协作仓库

面向有权限的 MHRelink 组织成员。每只怪物一个目录、一名登记负责人。合并编号预留后再开始移植。独立的酒馆菜单从登记文件生成列表，使用上游 [MHGUXX-Relink](https://github.com/MHRelink/MHGUXX-Relink) 的 Runtime Mods 接口。

Private development workspace for authorized MHRelink members. Keep one directory and a named maintainer per monster. Merge a reservation before starting the port. The independent Pub menu reads a generated catalog and runs on upstream Relink.

[登记与冲突处理 / Contributing](CONTRIBUTING.md) · [双端构建与换图 / Build and maps](BUILD.md) · [安装与卸载 / Installation](menu/INSTALL.txt) · [检查 / Checks](https://github.com/MHRelink/MHGUXX-Monster-Ports/actions/workflows/registry.yml)

## 柜台分组 / Pub groups

- **新时代怪物 / New Era Monsters** — 世界及以后的正传。Mainline titles from World onward.
- **旧时代怪物 / Old Era Monsters** — 世界之前的正传和全部外传，包括边境。Earlier mainline titles and every spin-off, including Frontier.

| 分组 / Group | 模块 / Module | 物种 / Species | 任务 / Quest | 仓库内容 / Included |
| --- | --- | ---: | ---: | --- |
| 新 / New | [蛮颚龙 Anjanath](ports/anjanath-lab) | 180 | 12000100 | 登记 / Registry |
| 新 / New | [冰狼龙 Lunagaron](ports/sunbreak-lunagaron) | 181 | 12000133 | 登记 / Registry |
| 旧 / Old | [狱狼龙 Stygian Zinogre](ports/stygian-zinogre) | 313 | 12000313 | 登记 / Registry |
| 旧 / Old | [大轰龙 Molten Tigrex](ports/molten-tigrex) | 544 | 12000544 | 登记和源码 / Registry + recipe |
| 旧 / Old | [樱火龙 Pink Rathian](ports/pink-rathian) | 257 | 12000257 | 登记和源码 / Registry + recipe |
| 旧 / Old | [苍火龙 Azure Rathalos](ports/azure-rathalos) | 258 | 12000258 | 登记和源码 / Registry + recipe |
| 旧 / Old | [眠鸟 Hypnocatrice](ports/hypnoc-forest) | 174 | 11974001 | 登记和源码 / Registry + source |
| 旧 / Old | [苍眠鸟 Breeding Hypnocatrice](ports/mhfz-em078) | 430 | 11974002 | 登记和[共享源码](ports/hypnoc-forest) / Registry + shared source |
| 旧 / Old | [苍白眠鸟 Silver Hypnocatrice](ports/mhfz-em082) | 686 | 11974003 | 登记和[共享源码](ports/hypnoc-forest) / Registry + shared source |
| 旧 / Old | [司银龙 Harudomerugu](ports/mhfz-em140) | 330 | 11914001 | 登记和源码 / Registry + source |
| 旧 / Old | [辿异种司银龙 Zenith Harudomerugu](ports/mhfz-em140-zenith) | 586 | 11914002 | 登记和[共享源码](ports/mhfz-em140) / Registry + shared source |

**司银龙 0.6.1**：启用 `mhfz-em140` 和本分支的 `hunt-collections`，从旧时代怪物进入 ★「雪山流银」或 ★★★★「圣域的银刃」。两项均为 G 级。Windows 已测柜台接取、出发和辿异任务失败后回城，尚未完成自然讨伐。见[构建与验证范围](ports/mhfz-em140)。

**Harudomerugu 0.6.1**: enable one `mhfz-em140` WASM and this branch’s `hunt-collections`. Both G-rank quests appear under Old Era Monsters (★ and ★★★★). Windows tests covered acceptance, departure and a return after a failed Zenith hunt, not a successful clear.

**树海三种眠鸟**分别在旧时代怪物的 G★1、G★2、G★3 显示。只需启用一个 [`hypnoc-forest`](ports/hypnoc-forest) 和本分支构建的酒馆 `hunt-collections`。三项共用树海（地图 78），从营地经 6 区前往 7 区。

**The three Hypnocatrice hunts** appear under Old Era Monsters at G★1, G★2 and G★3. Enable the single [`hypnoc-forest`](ports/hypnoc-forest) module and the `hunt-collections` menu built from this branch. All three use the Great Forest (map 78). Travel from camp through Area 6 to Area 7.

原六项使用塔之秘境。完整登记（含预留）请运行 `python tools/registry.py list`。换图可参考[密林示例](BUILD.md#maps)。

The original six hunts use the Tower. Run `python tools/registry.py list` for all claims, including reservations. See the [Jungle example](BUILD.md#maps) to change stages.

## 使用范围 / Scope

仓库提供入口 v1.3、三套 4G v0.2 构建脚本、[边境 Z 眠鸟三种 v0.3.0 源码与构建说明](ports/hypnoc-forest)、[司银龙两型 v0.6.1 源码与构建说明](ports/mhfz-em140)和登记工具。自行准备合法本地资源、SDK 及工具链。没有可直接下载的成品或游戏数据。仅登记的三项需另装兼容版本。将双端通用包解压到 Relink 数据根目录，启用入口与所选怪物并重启。仅限离线单人。

This repository includes menu v1.3, three MH4G v0.2 recipes, the [MHF-Z Hypnocatrice trio v0.3.0 source and build instructions](ports/hypnoc-forest), the [Harudomerugu pair v0.6.1 source and build instructions](ports/mhfz-em140) and the registry. Supply your own lawful local inputs, SDK and toolchain. This repository provides no prebuilt downloads or game assets. The three registry-only entries describe separately maintained compatible mods. Extract each universal Recomp ZIP to the active Relink data root, enable the menu and selected ports, then restart. Offline solo use only.

MHGU 1.4.0、原生 ABI 17、官方 [Relink 1.0-preview](https://github.com/MHRelink/MHGUXX-Relink/releases/tag/1.0-preview)。Windows 实测两组、原六怪混装、受控结算回城和密林 2 区樱火龙。Android ARM64 仅编译。三种眠鸟 v0.3.0 尚待双端游戏内实测。联机、任意地图及跨区 AI 未验证。自动检查只覆盖登记和模拟数据。当前私有仓库无服务端强制分支保护，请合并前检查最新结果。

Target MHGU 1.4.0 and native ABI 17 on official Relink 1.0-preview. Windows checks covered both groups, the original six ports loaded together, assisted completion and return, and Pink Rathian in Jungle area 2. Android ARM64 was built only. The Hypnocatrice trio v0.3.0 awaits in-game testing on both platforms. Multiplayer, arbitrary maps and cross-area AI are untested. CI uses registry and synthetic data. This private repository currently lacks enforced branch protection. Check the latest result before merging.
