# MHGUXX Monster Ports · 怪物移植与武器登记

这是 MHRelink 用于怪物移植与武器登记的公开仓库。有写权限的成员可在分支上共同维护其他作者已授权共享的源码。每只怪物保留一个目录和一名协调人。新增移植先合并编号预留，维护已有模块沿用原登记、署名和许可。独立的酒馆菜单从登记文件生成列表，使用上游 [MHGUXX-Relink](https://github.com/MHRelink/MHGUXX-Relink) 的 Runtime Mods 接口。

This is MHRelink's public repository for monster ports and weapon registration. Writers may edit code that other authors have shared for team maintenance on a branch. Each monster has one directory and a coordinating maintainer. Reserve IDs before starting a new port. Keep existing registrations, credits and licenses when updating a module. The independent Pub menu reads a generated catalog and runs on upstream Relink.

[团队协作与登记 / Contributing](CONTRIBUTING.md) · [双端构建与换图 / Build and maps](BUILD.md) · [安装与卸载 / Installation](menu/INSTALL.txt) · [检查 / Checks](https://github.com/MHRelink/MHGUXX-Monster-Ports/actions/workflows/registry.yml)

## 从这里开始 / Start here

| 要做什么 / Task | 入口 / First step |
|---|---|
| 交给 AI 办理 / Ask an AI assistant | [复制提示词 / Copy prompt](AI-REGISTRATION.md#prompt) · [协作规则 / Instructions](AGENTS.md) |
| 查共享运行包、源码和依赖 / Find runtime, code and dependencies | 在仓库根目录运行 `python -B tools/registry.py plan mhfz-em078`，换成实际登记 ID。Use the registration ID. |
| 新增怪物或武器 / Reserve a monster or weapon | [只读预览 / Preview claims](AI-REGISTRATION.md#reserve) · [武器编号 / Weapon IDs](weapons/README.md) |
| 上传或关联源码 / Share code | [实现与授权 / Source workflow](AI-REGISTRATION.md#source) · [提交前检查 / Verify](AI-REGISTRATION.md#verify) |

**可直接发给 AI**　请先读 https://github.com/MHRelink/MHGUXX-Monster-Ports 的 AGENTS.md 和 AI-REGISTRATION.md。核对我的项目、登记 ID、运行包、两库占用和源码授权。新模块先预览并只交预留，已有模块在原处更新。列出拟公开的文件，未经授权不推送。

[武器登记与构建](weapons/README.md)支持原生武器装备、独立武器种类和风格。武器作者可导入本地清单，只提交编号预留。怪物共用运行包时也能[单独退役](CONTRIBUTING.md#retirement)，保留全部旧编号和其他任务。

[Weapon registration and builds](weapons/README.md) cover equipment for GU classes, independent weapon types and styles. Import a local manifest to submit just its claims. [Retire one monster](CONTRIBUTING.md#retirement) in a shared runtime while keeping its IDs and the other hunts intact.

所有成员（含管理员）均通过 PR 合入 `main`。合并前须同步最新 `main`，通过 `ports` 和 `compatibility` 两项检查，并解决所有评审讨论。无需其他成员批准。

Everyone, including administrators, must use a PR to merge into `main`. Update the branch from `main`, pass both `ports` and `compatibility`, and resolve all review threads before merging. Approval from another member is optional.

## 跨仓库检查 / Cross-repository checks

[兼容库](https://github.com/MHRelink/MHGUXX-Mod-Compatibility/blob/main/CONTRIBUTING.md#monster-ports)对比 PR 前后的预留、正式 MOD 和开发计划。新增阻断需先解决，共享 Hook 等提示仍需混装复核。移植登记以本库为准，合并后兼容库定期生成同步提案。司银龙两个形态同包启停，三种眠鸟共用运行模块，各自保留登记。

The [compatibility registry](https://github.com/MHRelink/MHGUXX-Mod-Compatibility) compares PR changes against releases and development reservations. Resolve new blockers and test shared hooks in both orders. This repository owns port declarations. The compatibility job periodically proposes metadata updates. Both Harudomerugu forms ship together. The three Hypnocatrice entries share a runtime and retain individual reservations.

**核对版本**　下表说明本库收录的源码和任务。正式交付版本请查[兼容库登记表](https://github.com/MHRelink/MHGUXX-Mod-Compatibility/blob/main/REPORT.md)。同一项目可能有较新的候选源码，也可能已在兼容库交付更新。用 `python -B tools/registry.py plan hypnoc-forest --compat ../MHGUXX-Mod-Compatibility` 查看两边入口，核实实际构建提交。

The table describes this checkout. For shipped versions consult the compatibility registry. Compare the source revision and release before updating either side.

## 柜台分组 / Pub groups

- **新时代怪物 / New Era Monsters** — 世界及以后的正传。Mainline titles from World onward.
- **旧时代怪物 / Old Era Monsters** — 世界之前的正传和全部外传，包括边境。Earlier mainline titles and every spin-off, including Frontier.

| 分组 / Group | 模块 / Module | 物种 / Species | 任务 / Quest | 仓库内容 / Included |
| --- | --- | ---: | ---: | --- |
| 新 / New | [蛮颚龙 Anjanath](ports/anjanath-lab) | 180 | 12000100 | 正式版 / Release v1.1-Relink · [候选源码 / Candidate v1.2-Relink](ports/anjanath-lab) |
| 新 / New | [冰狼龙 Lunagaron](ports/sunbreak-lunagaron) | 181 | 12000133 | v0.7-Relink · [源码 / Source](ports/sunbreak-lunagaron) |
| 旧 / Old | [狱狼龙 Stygian Zinogre](ports/stygian-zinogre) | 313 | 12000313 | v0.8-Relink · [源码 / Source](ports/stygian-zinogre) |
| 旧 / Old | [大轰龙 Molten Tigrex](ports/molten-tigrex) | 544 | 12000544 | v0.4-Relink · [源码 / Source](ports/molten-tigrex) |
| 旧 / Old | [樱火龙 Pink Rathian](ports/pink-rathian) | 257 | 12000257 | v0.4-Relink · [源码 / Source](ports/pink-rathian) |
| 旧 / Old | [苍火龙 Azure Rathalos](ports/azure-rathalos) | 258 | 12000258 | v0.4-Relink · [源码 / Source](ports/azure-rathalos) |
| 旧 / Old | [黑铠龙 Black Gravios](ports/black-gravios) | 261 | 12000261 | [本地试用 / Local trial v1.0-Relink](ports/black-gravios/README.md) |
| 旧 / Old | [眠鸟 Hypnocatrice](ports/hypnoc-forest) | 174 | 11974001 | 登记和源码 / Registry + source |
| 旧 / Old | [苍眠鸟 Breeding Hypnocatrice](ports/mhfz-em078) | 430 | 11974002 | 登记和[共享源码](ports/hypnoc-forest) / Registry + shared source |
| 旧 / Old | [苍白眠鸟 Silver Hypnocatrice](ports/mhfz-em082) | 686 | 11974003 | 登记和[共享源码](ports/hypnoc-forest) / Registry + shared source |
| 旧 / Old | [司银龙 Harudomerugu](ports/mhfz-em140) | 330 | 11914001 | 登记和源码 / Registry + source |
| 旧 / Old | [辿异种司银龙 Zenith Harudomerugu](ports/mhfz-em140-zenith) | 586 | 11914002 | 登记和[共享源码](ports/mhfz-em140) / Registry + shared source |

**蛮颚龙候选版** 使用素材编号 3510–3517，旧编号 3180–3187 保留。仅用新测试角色，旧存档不会自动迁移。构建前请阅读[升级限制与回退说明](ports/anjanath-lab)。

**Anjanath candidate** uses item IDs 3510–3517 and reserves the old range 3180–3187. Use a fresh test character. Existing saves are not migrated. Read the [upgrade and rollback notes](ports/anjanath-lab) before building.

**预留中 / Reserved**　[溟波龙 / Namielle](ports/namielle-tower/port.json)（182 · 12000125）、[历战溟波龙 / Tempered Namielle](ports/namielle-tempered/port.json)（184 · 12000127）和[历战王溟波龙 / Arch-tempered Namielle](ports/namielle-at/port.json)（183 · 12000126）共用 `namielle-tower`，暂未加入酒馆。All three registrations share `namielle-tower` and are excluded from the Pub menu.

**司银龙 0.6.1**：启用 `mhfz-em140` 和本分支的 `hunt-collections`，从旧时代怪物进入 ★「雪山流银」或 ★★★★「圣域的银刃」。两项均为 G 级。Windows 已测柜台接取、出发和辿异任务失败后回城，尚未完成自然讨伐。见[构建与验证范围](ports/mhfz-em140)。

**Harudomerugu 0.6.1**: enable one `mhfz-em140` WASM and this branch’s `hunt-collections`. Both G-rank quests appear under Old Era Monsters (★ and ★★★★). Windows tests covered acceptance, departure and a return after a failed Zenith hunt, not a successful clear.

**树海三种眠鸟**分别在旧时代怪物的 G★1、G★2、G★3 显示。只需启用一个 [`hypnoc-forest`](ports/hypnoc-forest) 和本分支构建的酒馆 `hunt-collections`。三项共用树海（地图 78），从营地经 6 区前往 7 区。

**The three Hypnocatrice hunts** appear under Old Era Monsters at G★1, G★2 and G★3. Enable the single [`hypnoc-forest`](ports/hypnoc-forest) module and the `hunt-collections` menu built from this branch. All three use the Great Forest (map 78). Travel from camp through Area 6 to Area 7.

原六项使用塔之秘境。完整登记（含预留）请运行 `python tools/registry.py list`。换图可参考[密林示例](BUILD.md#maps)。

The original six hunts use the Tower. Run `python tools/registry.py list` for all claims, including reservations. See the [Jungle example](BUILD.md#maps) to change stages.

## 使用范围 / Scope

仓库提供酒馆入口 v1.3、上表各项任务的自制源码和构建工具。[三种眠鸟 v0.3.0](ports/hypnoc-forest)共用一个 WASM 模块，[两型司银龙 v0.6.1](ports/mhfz-em140)共用另一个。先读[本地输入和双端构建](BUILD.md)。[狱狼龙](ports/stygian-zinogre)需要原移植的两份私有输入。[蛮颚龙](ports/anjanath-lab)支持从已解出的冰原素材转换，也可复用本地已生成的素材和战斗表。仓库不提供游戏数据、第三方依赖或成品下载。

The repository contains the Pub menu v1.3 and original source and build tools for the hunts above. The [Hypnocatrice trio v0.3.0](ports/hypnoc-forest) shares one WASM module, and the [Harudomerugu pair v0.6.1](ports/mhfz-em140) shares another. Start with [local inputs and builds](BUILD.md). [Stygian Zinogre](ports/stygian-zinogre) requires two private inputs from the earlier port. [Anjanath](ports/anjanath-lab) supports both decoded Iceborne assets and prepared local build inputs. Supply your own game data, external tools and SDK. No prebuilt downloads are hosted here.

使用 MHGU 1.4.0 和官方 [Relink 1.0-preview](https://github.com/MHRelink/MHGUXX-Relink/releases/tag/1.0-preview)（原生 ABI 17）。从同一分支构建入口和所选怪物，先在隔离目录检查。退出游戏并备份存档，再将各自的 `runtime_mods` 合入当前数据根目录，启用后重启。仅限离线单人。

Use MHGU 1.4.0 with [Relink 1.0-preview](https://github.com/MHRelink/MHGUXX-Relink/releases/tag/1.0-preview) and native ABI 17. Build the menu and chosen modules from the same checkout and check an isolated staging tree. Close the game, back up saves and merge each `runtime_mods` into the active data root. Enable the modules and restart. Offline solo play only.

## 验证范围 / Verification

- 六只怪物和酒馆均编译了 Windows x64 和 Android ARM64 库。Windows 隔离启动时七个模块全部加载，六只怪物均注册成功并正常退出。四只 4G 怪物和冰狼龙使用本地源输入重建。蛮颚龙使用已有本地素材和战斗表，完整转换缺少两张公共纹理及音频路由表。详见[蛮颚龙输入说明](ports/anjanath-lab)。
- 早前 Windows 实测覆盖两组任务、受控结算回城，以及密林 2 区樱火龙与冰狼龙交战和大轰龙抛掷。未用本次构建逐只通关。三种眠鸟 v0.3.0 仍待双端游戏内实测。Android 仅编译。联机、任意地图及跨区 AI 未验证。
- Built Windows x64 and Android ARM64 libraries for the six original ports and the Pub. In an isolated Windows launch all seven modules loaded, all six monsters registered and the game shut down normally. The four MH4G ports and Lunagaron were rebuilt using local source inputs. Anjanath used prepared assets and generated combat tables. Its [full conversion](ports/anjanath-lab) still needs two shared textures and an audio routing bank.
- Earlier Windows tests covered both groups, assisted clears and return, Pink Rathian and Lunagaron combat in Jungle area 2, and a Molten Tigrex throw there. The current builds have not been played through individually. The Hypnocatrice trio v0.3.0 still awaits in-game testing. Android is compile-only. Multiplayer, arbitrary stages and cross-area AI are untested.

## 许可 / License

根目录的登记表、检查/构建工具、酒馆菜单与本 README 以**木兰宽松许可证，第 2 版**发布（MulanPSL-2.0，全文见 [LICENSE](LICENSE)）。`ports/`、`weapons/` 等各移植或武器目录保留原有署名与各自的许可声明，不因根目录许可证而改变。

The registry, check/build tools, Pub menu and this README at the repository root are licensed under the **Mulan Permissive Software License, Version 2** (MulanPSL-2.0, see [LICENSE](LICENSE)). Each port or weapon directory under `ports/` and `weapons/` keeps its own credits and license.
