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

上表为首次导入。后续以 `python tools/registry.py list` 为准。新建项目无需改此表。默认六项使用塔之秘境，任务也可以分别使用其他地图。密林示例见[换图流程](BUILD.md#maps)。

This table describes the initial import. Run `python tools/registry.py list` for live ownership and IDs. Leave this table unchanged when adding ports. All six defaults use the Tower. Each quest can select a different stage. See the [Jungle example](BUILD.md#maps).

## 使用范围 / Scope

仓库提供入口 v1.3 的源码、三套 4G v0.2 构建脚本和登记工具。自行准备合法本地资源、SDK 及工具链。没有可直接下载的成品或游戏数据。另三只登记既有模块的占用，安装时还需各自兼容版本。将双端通用包解压到 Relink 数据根目录，启用入口与所选怪物并重启。仅限离线单人。

The source for menu v1.3, three MH4G v0.2 recipes and the registry are here. Supply your own lawful local inputs, SDK and toolchain. This repository provides no prebuilt downloads or game assets. The three registry-only entries describe separately maintained compatible mods. Extract each universal Recomp ZIP to the active Relink data root, enable the menu and selected ports, then restart. Offline solo use only.

MHGU 1.4.0、原生 ABI 17、官方 [Relink 1.0-preview](https://github.com/MHRelink/MHGUXX-Relink/releases/tag/1.0-preview)。Windows 实测两组、六怪混装、受控结算回城和密林 2 区樱火龙。Android ARM64 仅编译。联机、任意地图及跨区 AI 未验证。自动检查只覆盖登记和模拟数据。当前私有仓库无服务端强制分支保护，请合并前检查最新结果。

Target MHGU 1.4.0 and native ABI 17 on official Relink 1.0-preview. Windows checks covered both groups, six ports loaded together, assisted completion and return, and Pink Rathian in Jungle area 2. Android ARM64 was built only. Multiplayer, arbitrary maps and cross-area AI are untested. CI uses registry and synthetic data. This private repository currently lacks enforced branch protection. Check the latest result before merging.
