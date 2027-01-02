# 武器登记与构建 / Weapon registration and builds

一个独立 Runtime MOD 使用一个 `weapons/<module>/weapon.json`，可含多把装备。先从最新 `main` 开分支，按[协作说明](../CONTRIBUTING.md)提交占号 PR。下面的编号仅作示例，不占用仓库编号。请换成自己的模块名、账号和实际空闲编号。

Use one `weapons/<module>/weapon.json` per Runtime Mod. A module can provide multiple weapons. Branch from current `main` and [reserve first](../CONTRIBUTING.md). Replace the example login, module and IDs. These examples do not allocate any IDs.

[让 AI 协助 / AI workflow](../AI-REGISTRATION.md#prompt) · [登记后的源码和清单 / Source handoff](../AI-REGISTRATION.md#source)

先用 `python -B tools/registry.py plan example-blade --json` 查重。以下每条 `reserve-weapon` 都可加 `--dry-run` 预览含目标路径的 JSON，不创建文件。首个 PR 只交 `weapon.json`，合入后再提交实现。

Check the ID with `plan` and add `--dry-run` to any reservation command below to preview the target and record without creating files. Submit only `weapon.json` first. Add implementation after merge.

## 预留 / Reserve

```sh
python -B -X utf8 tools/registry.py list-weapons
python -B -X utf8 tools/registry.py reserve-weapon --module example-blade --name "试作大剑 / Trial Blade" --maintainer your-login --source Original --weapon 0 --equipment 48011
python -B -X utf8 tools/registry.py check --base origin/main
```

已有本地 Relink 批次时，改用下面的导入命令。导入只提取占号信息，不复制原文件。可重复传 `--path` 声明自己的模型和动作等独占文件。图标 TEX 路径自动登记。

For an existing Relink batch, use the import command instead of entering IDs manually. It reads claims only. Pass `--path` for each extra exclusive nativeNX file. Icon TEX paths are automatic.

```sh
python -B -X utf8 tools/registry.py reserve-weapon --module example-blade --name "试作大剑 / Trial Blade" --maintainer your-login --source Original --content local/blade/content.json
```

以下两条示例先登记独立武器种类及风格，再用另一个模块追加装备。追加模块不重复申请种类、图标和风格。种类提供者先转为 `active`，再启用追加模块。只需要风格时，原生种类可单独传 `--style`。

The first module defines an independent class and style. The second adds equipment for that class and depends on the first. Activate the provider first. GU classes also support style-only reservations.

```sh
python -B -X utf8 tools/registry.py reserve-weapon --module example-type --name "试作武器 / Trial Type" --maintainer your-login --source Original --weapon 81 --style 61122 --icon-slot 9 --equipment 48012
python -B -X utf8 tools/registry.py reserve-weapon --module example-branch --name "试作派生 / Trial Branch" --maintainer your-login --source Original --weapon 81 --equipment 48013
```

| 字段 / Option | 登记规则 / Ownership |
| --- | --- |
| `--weapon` | GU 允许 0–14，跳过 5。15 保留。独立种类为 16–65535。GU 0–14 except 5. ID 15 is reserved. Independent types start at 16. |
| `--equipment` | 可重复。原生低编号按种类查重并避开原版行。256–65535 跨所有种类全局独占。Repeat for more equipment. Low GU indices are per class. High IDs are global across GU and custom classes. |
| `--style` | 10–65535 全局独占，与种类绑定。Global style ID bound to its class. |
| `--icon-slot` | 新种类可引用原版 0–127。私有槽 128–255 还需 `--icon-path gui/example`，对应 `gui/example.tex`。独立于怪物图标编号。New classes can reference stock slots. Private slots require an extensionless key and the matching TEX. |
| `--model` | 显式追加的原生模型号按种类查重。w14 从 150 开始，其他从 200 开始。复用原版模型不用占号。Reserve only explicit custom model IDs in native classes. |
| `--item` | 只登记本模块新增的物品。配方引用已有怪物素材不再占号。Claim only new items. Referencing an existing drop in a recipe does not take ownership. |
| `paths`, `hooks` | 文件路径和入口与怪物共用检查。手写 Hook 的 `scope` 为 `weapon` 或 `global`，按独占处理。Extra files and hook locations are checked against monster modules. Weapon hooks are exclusive. |

## 激活和构建 / Activate and build

占号合并后，在开发分支将自己登记的 `state` 改为 `active`。把原创的 [Relink 内容批次](https://github.com/MHRelink/MHGUXX-Relink/blob/1.0-preview/docs/RUNTIME-MODS-API.md)放到同目录 `content.json`，或用 `--content` 指向本地文件。最小例子复用 GU 模型，不需要附带游戏文件。

After the reservation merges, set your own record to `active` on a development branch. Add an original Relink `content.json` next to it or use `--content` for a local file. This example uses an existing GU model.

```json
{
  "weapons": [
    {"weapon": 0, "equipments": [
      {"id": 48011, "name": "Trial Blade", "details": "Offline workshop example",
       "model_id": 1, "price": 200, "rarity": 2, "shop": true,
       "levels": [{"attack": 82, "sharpness_type": 1}]}
    ]}
  ]
}
```

```sh
python -B -X utf8 tools/registry.py check --base origin/main
python -B -X utf8 tools/build_weapon.py --module example-blade --version 0.1.0 --out out/blade
python -B -X utf8 tools/registry.py check --mods out/blade/runtime_mods
```

- 有自制资源时加 `--native-nx <目录>`。仅复制登记过的文件。需要本机通用包时，可另加 `--zip out/试作大剑_v0.1-Relink.zip`。输出须使用新路径。只把原创清单和源码提交到仓库，游戏资源、存档、构建产物留在本地。
- 构建器通过 `rm.register_content` 提交一份数据批次。独立种类依赖自动写入 `mod.ini`。使用自己的 Native、WASM 或 RMS1 控制器时，保留自己的加载入口和可核对的 `content.json`，避免重复注册。
- 把所有依赖和相关怪物放进隔离测试目录，再运行 `check --mods`。它核对声明、编号和文件，不执行控制器。退出游戏并备份存档后将 `runtime_mods` 合入 Relink 数据目录，启用并重启。在日志查 `register_content <module>: registered (rc=0)`，再检查购买或锻造、装备、重启读档和实战。退役见[单独退役](../CONTRIBUTING.md#retirement)。

- Supply `--native-nx` for additional resources. Only declared files are copied. Optional `--zip` creates one universal Windows x64 and Android ARM64 archive. Use fresh output paths. Commit only original source and manifests. Keep game files, saves and build products local.
- The builder queues one data batch via `rm.register_content` and writes class dependencies to `mod.ini`. Custom Native, WASM or RMS1 controllers should keep their own entry point and an auditable `content.json`. Submit each batch once.
- Stage all dependencies and relevant monsters together for `check --mods`. This checks declarations and files without running controllers. Close the game, back up saves, merge `runtime_mods` into the Relink data root, enable the modules and restart. Check the host registration result, then test purchasing or forging, equipping, reloading and combat. See [retirement](../CONTRIBUTING.md#retirement).
