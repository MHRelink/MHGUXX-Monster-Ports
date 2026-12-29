# 构建与地图 / Build and maps

## 本地输入 / Local inputs

从仓库根目录运行。Python 3.10+ 标准库可做登记和测试。双端构建使用 x86_64 MinGW-w64 GCC、Android NDK r27c 和与上游 1.0-preview 匹配的原生 ABI 17 头文件目录，其中应有 `mod_native.h`、`mod_native_content.h`、`mod_native_lookup.h`、`mod_native_pcm.h` 等。请自行准备工具链。示例使用 PowerShell，`PORT_SDK`、`PORT_CC`、`PORT_NDK` 分别指向头文件目录、编译器和 NDK 根目录。每次选用新的输出目录。

Run from the repository root. Python 3.10+ and its standard library suffice for registration and tests. Supply x86_64 MinGW-w64 GCC, the Android NDK r27c and native ABI 17 headers from upstream 1.0-preview. The PowerShell examples use `PORT_SDK` for the runtime header directory, `PORT_CC` for the GCC executable and `PORT_NDK` for the NDK root. Use fresh output paths.

~~~powershell
python -B -X utf8 tools/registry.py check
python -B -X utf8 -m unittest discover -s tests
$native = @('--sdk', $env:PORT_SDK, '--cc', $env:PORT_CC, '--ndk', $env:PORT_NDK)
python -B -X utf8 tools/build_menu.py @native --out out/menu
~~~

只打包入口时在上面最后一条命令末尾加 `--zip out/HuntCollections_v1.3-Recomp.zip --notes menu/INSTALL.txt`。ZIP 同时包含 Windows x64 和 Android ARM64 库。生成的 `hunts.tsv` 由所有 active 登记合成，其他怪物包无需改写这张表。入口源码无需游戏数据。

To package the menu, append `--zip out/HuntCollections_v1.3-Recomp.zip --notes menu/INSTALL.txt` to the last command. One ZIP contains both platform libraries. The builder generates `hunts.tsv` from all active claims. No monster package writes this table. Building the menu requires no game assets.

## 武器 / Weapons

先按[武器指南](weapons/README.md)预留编号。数据型武器用 `python -B -X utf8 tools/build_weapon.py --module example-blade --out out/blade` 生成 Windows 和 Android 共用的运行目录。武器不改酒馆任务表。共用种类时，在同一隔离目录放入种类提供者和追加装备，然后运行 `python -B -X utf8 tools/registry.py check --mods out/play/runtime_mods`。

Follow the [weapon guide](weapons/README.md) to reserve IDs. The data-only builder uses Relink’s Lua content API on both platforms. Stage class providers and dependent equipment together for the installation check. Weapon modules leave the Pub catalog unchanged.

## 边境 Z 眠鸟三种 / MHF-Z Hypnocatrice trio

[眠鸟、苍眠鸟、苍白眠鸟](ports/hypnoc-forest/README.md#build)分别登记，由 `ports/hypnoc-forest/build.py` 一次生成一个 Relink WASM 模块。用上面的命令重建酒馆，将两份输出的 `runtime_mods` 合并到空测试目录后运行 `python -B -X utf8 tools/registry.py check --mods out/play/runtime_mods`。

Follow the [Hypnocatrice build instructions](ports/hypnoc-forest/README.md#build) for the three MHF-Z hunts. The dedicated builder emits one WASM module. Build the Pub from the same checkout, combine both `runtime_mods` trees in an empty staging directory and run the registry check above.

## 4G 构建 / MH4G recipes

这三套配方使用本机 MHGU 1.4.0 和日版 MH4G 1.2。把 `PORT_INPUT` 设为本地 `04_assets` 的父目录，放在仓库外。另在本地 Python 虚拟环境中安装依赖。请勿启用 Python 的 -O 优化。纹理压缩使用 Pillow，重建结果可能与旧本机工具的压缩细节不同。

The three examples use local MHGU 1.4.0 and Japanese MH4G 1.2 inputs. Set `PORT_INPUT` to the parent of `04_assets` outside this repository. Use a local Python virtual environment without -O. The Pillow texture encoder may differ from earlier local tools.

~~~text
04_assets/
  MHGU_romfs/romfs/nativeNX/
  MH4G romfs/000400000011D700/data/
  MH4G exefs/exefs_up/code.bin
~~~

~~~powershell
python -m pip install -r requirements.txt
foreach ($id in 'pink-rathian','azure-rathalos','molten-tigrex') {
    python -B -X utf8 tools/build_port.py $id @native --root $env:PORT_INPUT --out "out/$id"
    if ($LASTEXITCODE) { throw "$id failed" }
}
~~~

将各输出中的 `runtime_mods` 合并到空的隔离测试目录，再运行 `python -B -X utf8 tools/registry.py check --mods out/play/runtime_mods`。先保留自己的存档和启用顺序。使用原版 Relink 在测试副本启用需要的模块。入口不带怪物文件，未安装或未启用的任务不占菜单计数。

Combine each output's `runtime_mods` in a fresh isolated playtest directory. Run `python -B -X utf8 tools/registry.py check --mods out/play/runtime_mods`. Preserve personal saves and enabled order. Enable the required modules in the upstream test instance. The menu contains no monsters and counts only eligible, enabled hunts.

<a id="maps"></a>
## 换图示例 / Jungle example

在自己的分支中编辑 `ports/pink-rathian/port.json`。保留任务号，把现有 `quests[0]` 改为下方对象。用新的输出目录重建菜单和樱火龙，再一起检查。恢复古塔时移除 `template` 并将 `map` 改回 17。这个示例沿用完成记录，两个版本只能安装一个。若希望两项并存，在原模块增加独立任务号及报酬号，并让配方生成两份任务资源。

On a test branch, replace `quests[0]` in `ports/pink-rathian/port.json` with the object below. Rebuild the menu and Pink Rathian in fresh directories and check them together. To restore the Tower, remove `template` and set `map` to 17. This variant shares progress with the original. Install only one at a time. For simultaneous hunts, reserve a second quest and reward ID in the same module and generate both sets of resources.

~~~json
{ "id": 12000257, "map": 23, "template": 11210, "stars": 3, "rem": 91257, "order": 50 }
~~~

`template` 指向原版 GU 的 `q0011210.arc`，使用密林 2 区的固定出生点。适用于一只大型怪物、无附加路线的任务。构建时会同步更新任务包、散装 EXT 和 QDL、出生名和七种委托文本。EXT 的 +20 是地图单字节，+21 保留模板对应值。夜间图使用基础号加 100，出生名使用基础号。已有单体任务也可用 `python tools/map_port.py --help` 查看独立转换方式。工具不自动生成生态、跨区 AI 或新地图。请逐图核对出生点、体型和攻击范围。

The donor is GU `q0011210.arc` with a fixed spawn in Jungle area 2. The converter supports one large target without secondary routes. It updates the quest archive, loose EXT and QDL, spawn and seven localized requests. EXT +20 holds the map byte. The adjacent byte comes from the donor. Night stages add 100 to the base number while spawn names retain the base. For an existing port see `python tools/map_port.py --help`. Ecology, cross-area AI and new maps require separate work. Verify terrain, body clearance and attacks on each stage.

## 新增模块 / Adding a recipe

同类 4G 项目在自己的目录内提供 `port.json`、`recipe.py`、`hunt_data.py` 和 `native.c`，参照 [樱火龙](ports/pink-rathian)。`recipe.py` 提供 `MOD`、`VERSION`、`LIBRARY` 和 `build(mod, run)`，生成内容清单与资源。以各自 `hunt_data.py` 维护图标、报酬、原作任务号、说明和猎人笔记。共享构建器自动发现配方，在单独的进程中加载，生成双端库和 mod.ini。其他来源可自带构建脚本，遵循同一登记规则。

For comparable MH4G projects see [Pink Rathian](ports/pink-rathian). Provide `port.json`, `recipe.py`, `hunt_data.py` and `native.c` in the port directory. The recipe exports `MOD`, `VERSION`, `LIBRARY` and `build(mod, run)`. It emits the manifest and resources. Keep icon, reward, donor, description and notes data in the local `hunt_data.py`. The shared builder discovers the recipe, loads it in its own process and emits the two native libraries and mod.ini. Other source games can use a dedicated builder under the same registry rules.

自行生成非古塔任务时，使用 `tools/registry.py render --out out/hunts.tsv` 生成新表，设置 `MH_PORT_ROUTES` 指向它，`MH_PORT_ROOT` 指向输入根目录。调用 `stock_quest(..., map_id=...)` 时原版地图省略 `required_map`。自制基础地图 28–99 还需登记提供者并在任务清单声明 `required_map`。只用原版模板的转换器不支持生成这些地图。

For custom builds, generate a fresh catalog with `tools/registry.py render --out out/hunts.tsv`. Point `MH_PORT_ROUTES` to it and `MH_PORT_ROOT` to the input root. Pass `map_id` to `stock_quest`. Omit `required_map` on retail stages. Custom base maps 28–99 require both a registered provider and `required_map` in the quest manifest. The retail donor converter cannot generate custom maps.
