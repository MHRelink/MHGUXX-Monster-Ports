# 冰原蛮颚龙 / Iceborne Anjanath · v1.2-Relink (候选 / Candidate)

物种 180，任务和图标 12000100，素材 3510–3517。默认塔之秘境，单装从集会酒馆下位 ★★★ 接取，启用合集后从新时代怪物 ★★★ 接取。v1.1 是酒馆适配版本。日志中的 `Anja v0.9` 指战斗控制器版本。

Species 180, quest and icon 12000100, items 3510–3517. The default hunt uses Forlorn Arena. Pick Low Rank ★★★ at the Pub, or New Era Monsters ★★★ with Hunt Collections. The Hub release is v1.1. The `Anja v0.9` log identifies the battle controller.

**升级限制**　只用新测试角色。旧编号 3180–3187 在怪物项目中保留，不再生成。未迁移旧存档，旧素材可能被其他模块解释为不同道具。不要使用旧版道具补丁，也不要与要求原版道具表的 gu-levels 0.9.21 原包同开。回退须恢复同一版本的模块与配套存档。完整构建与原版 v1.1 素材重建均使用新编号，包括双清单、捕获、破坏、五张剥取表和主报酬。

**Upgrade limits**　Use a fresh test character. IDs 3180–3187 remain reserved in Monster-Ports. Old saves are not migrated and other modules may interpret old materials differently. Do not combine this build with the old item overlay or stock-table gu-levels 0.9.21. Restore matching modules and saves together for rollback. Both source and original v1.1 input builds update both manifests, capture and break rewards, five carve tables and quest rewards.

## 从源素材构建 / Build from source assets

按[构建说明](../../BUILD.md)与[工具清单](../../tools/modern/README.md)准备环境。设置 `MHGU_ICE` 指向自己按补丁顺序合并的已解出 PC 素材目录。其下应有 `em/em100/00`、`ui`、`sound`、`vfx`、`assets`。目录清单见[输入定义](../../tools/modern/bridge/ice_inputs.py)。如果公共文件分开存放，令 `MHGU_ICE_SHARED` 指向同结构目录。优先使用主目录的文件。

Follow the [build guide](../../BUILD.md) and [tool list](../../tools/modern/README.md). Point `MHGU_ICE` to your decoded, patch-merged PC tree containing `em/em100/00`, `ui`, `sound`, `vfx` and `assets`. The [input list](../../tools/modern/bridge/ice_inputs.py) identifies required files. You can supply shared files from a second tree with the same layout via `MHGU_ICE_SHARED`. The main tree takes priority.

~~~powershell
$native = @('--sdk', $env:PORT_SDK, '--cc', $env:PORT_CC, '--ndk', $env:PORT_NDK)
$source = @('--root', $env:PORT_INPUT, '--tools', $env:MHGU_TOOLS, '--iceborne', $env:MHGU_ICE)
python -B -X utf8 tools/build_modern.py anjanath-lab @native @source --check-inputs
python -B -X utf8 tools/build_modern.py anjanath-lab @native @source --out out/anja
~~~

[fresh_base.py](fresh_base.py) 生成模型、动作、攻击、音频和火焰。[prepare_actions.py](prepare_actions.py) 生成动态命中、姿态和喉部材质。两端都编译 [native/anjanath.c](native/anjanath.c)。有动作、反馈和观察接口时选用 `actions.json`，否则保留 `content.json` 回退。两份清单须登记同一任务、图标和物品，不能同时注册。

The first stage builds geometry, motions, attacks, audio and fire. The action stage adds dynamic contacts, poses and throat materials. Both platforms compile the same controller. It selects `actions.json` when action, feedback and observation interfaces are available, otherwise it uses `content.json`. Both manifests must expose the same hunt, icon and items. The controller submits just one.

## 用配套输入重编 / Rebuild with prepared inputs

旧版 v1.1 的小写 gui 图标目录可直接作为输入。构建器保留输入文件，在新目录生成 `GUI/icon/anjanath_mr.tex`，并同步更新 `content.json` 和 `actions.json` 的头像路径。两份清单都需要核对，当前 Relink 使用动作接口时读取后者。详见[头像路径与升级注意事项](../../CONTRIBUTING.md#portrait-paths)。

Existing v1.1 inputs with a lowercase gui directory are accepted unchanged. The rebuild writes `GUI/icon/anjanath_mr.tex` and updates the portrait in both `content.json` and `actions.json`. Check both manifests because the current Relink action interface uses the latter. See [portrait paths and upgrades](../../CONTRIBUTING.md#portrait-paths).

已有 v1.1 本地构建资料时，`ANJA_INPUT` 指向自己完整的 `runtime_mods/anjanath-lab`，`ANJA_GEN` 指向同一控制器版本生成的 `gen`。需要两份清单、怪物 ARC、图标、六页 PCM、两张火焰图集和七个自制构建表。文件名见[输入定义](../../tools/modern/bridge/ice_inputs.py)。此路径读取上述素材，从本机 GU 重新生成任务，编译两端库，不复制原来的 DLL 或 SO。不要把这些输入加入 Git。

For an existing local v1.1 build, set `ANJA_INPUT` to your complete `runtime_mods/anjanath-lab` folder and `ANJA_GEN` to its matching controller tables in `gen`. Supply both manifests, the monster ARC, icon, six PCM pages, two effect atlases and seven generated includes. This path rebuilds the quest from GU and compiles both native libraries. It never reuses old DLLs or SOs. Keep these inputs out of Git.

~~~powershell
python -B -X utf8 tools/build_modern.py anjanath-lab @native --root $env:PORT_INPUT --prepared $env:ANJA_INPUT --generated $env:ANJA_GEN --out out/anja-local
~~~

## 验证 / Verification

使用配套输入完成双端编译和 Windows 混装注册，主清单与回退清单均与现行版一致。完整转换入口已检查导入和输入缺口。本次本地解出树缺少以下三份公共文件，未从原始素材跑完整转换。Android 未上机。

Prepared inputs passed both builds and Windows registration in the six-port mix. The two manifests matched the current release. Full-conversion imports and prerequisite checks ran, but the local decoded tree lacked the three shared files below. The full conversion and Android runtime remain unverified.

- `assets/default_tex/noise_lin.tex`
- `assets/default_tex/sphere_bm.tex`
- `sound/wwise/windows/init.nbnk`
