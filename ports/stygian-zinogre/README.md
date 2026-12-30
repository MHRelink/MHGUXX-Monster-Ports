# 狱狼龙 / Stygian Zinogre v0.8-Relink

狱狼龙使用物种 313、原生模板 57、标准酒馆任务 12000313 和塔之秘境地图 17。普通入口在酒馆下位 ★★★，启用怪猎任务合集后在旧时代怪物 ★★★。两个入口共用任务进度，战斗按 G 级处理。

Stygian Zinogre uses species 313, native template 57 and Hub quest 12000313 in the Forlorn Arena (map 17). Pick Low Rank ★★★ at the Pub or Old Era Monsters ★★★ with Hunt Collections enabled. Both routes share quest progress and use G-rank combat settings.

## 本地输入 / Local inputs

**仅有两作的原版文件还不能完成构建。** 本配方沿用旧移植的两份私有输入，须自行准备有权使用的匹配版本。仓库不提供这两份文件或游戏内容。所有输入都放在仓库外，令环境变量 `PORT_INPUT` 指向下面的 `04_assets` 的父目录。

**Both retail games alone are insufficient.** This recipe also requires two matching, privately prepared inputs from the earlier port. Supply your own authorized copies. Neither these files nor game content is distributed here. Keep all inputs outside the checkout and set `PORT_INPUT` to the parent of `04_assets`.

~~~text
04_assets/
  MHGU_romfs/romfs/nativeNX/
  gu-native/exefs/main
  MH4G romfs/000400000011D700/data/
  MH4G exefs/exefs_up/code.bin
  private_arc/stygian_313/combat.arm
  private_arc/stygian_313/em057_01.arc
~~~

- GU 1.4.0 的 `main` 为明文 NSO。构建时从中读取 14 处战斗入口的原指令，运行时在初始化和首帧各核对一次。使用日版 MH4G 1.2 更新的 `code.bin` 及本地 RomFS，含 `em049.arc`、`em_data.arc`、`quest01.arc` 和 `core_common.arc`。
- `combat.arm` 是旧移植适配物种 313 后的私有战斗段，长度 79,184 字节，对应私有镜像 `[0x3498, 0x169e8)`。`em057_01.arc` 保留转换后的模型、特效、动作适配等资源，已移除旧的指令、攻击、碰撞和剥取表。成品里的同名 ARC 不能充当输入。

- Provide the plaintext GU 1.4.0 `main` NSO. The builder reads the original instructions at 14 combat sites. Relink checks each pair during initialization and again on the first frame. Use the Japanese MH4G 1.2 update's `code.bin` and local RomFS, including `em049.arc`, `em_data.arc`, `quest01.arc` and `core_common.arc`.
- `combat.arm` is the earlier port's private combat section adapted to species 313, covering `[0x3498, 0x169e8)` in the private image (79,184 bytes). `em057_01.arc` contains converted models, effects and motion adaptations with the old command, attack, collision and carve tables removed. The finished mod's archive of the same name is unsuitable as input.

## 构建 / Build

在仓库根目录按[公共构建说明](../../BUILD.md)设置 `PORT_SDK`、`PORT_CC` 和 `PORT_NDK`。使用 Python 3.10+、Relink Runtime ABI 17 头文件、x86_64 MinGW-w64 GCC 和 Android NDK r27c。NDK 工具目录还需包含 `llvm-readobj` 和 `llvm-objcopy`。建议在虚拟环境安装依赖，保持 Python 断言开启，指定全新的输出目录。

From the repository root, set `PORT_SDK`, `PORT_CC` and `PORT_NDK` as described in the [shared build guide](../../BUILD.md). Use Python 3.10+, Relink Runtime ABI 17 headers, x86_64 MinGW-w64 GCC and Android NDK r27c. The NDK tool directory must also contain `llvm-readobj` and `llvm-objcopy`. Install dependencies in a virtual environment, leave Python assertions enabled and choose a fresh output directory.

~~~powershell
python -m pip install -r requirements.txt
python -B -X utf8 tools/build_port.py stygian-zinogre --root "$env:PORT_INPUT" --sdk "$env:PORT_SDK" --cc "$env:PORT_CC" --ndk "$env:PORT_NDK" --out out/stygian
~~~

`recipe.py` 使用 Capstone、Unicorn 和 LZ4 从本地输入重建战斗分派、体型、蓄电和判定数据。`hunt_data.py` 对接共享任务工具，`tune.py` 处理体判定、耐力与异常状态。NDK 编译自制 ARM 客体代码，公共构建器再生成 Windows x64 和 Android ARM64 两套库。`behavior.h` 和 `size_bands.inc` 只生成在临时目录。

`recipe.py` uses Capstone, Unicorn and LZ4 to rebuild combat dispatch, size selection, charge and hit data from local files. `hunt_data.py` supplies the shared quest tools. `tune.py` converts body collision, stamina and status data. The NDK compiles the custom ARM guest code before the shared builder produces Windows x64 and Android ARM64 libraries. `behavior.h` and `size_bands.inc` exist only in the temporary build directory.

结果位于 `out/stygian/runtime_mods/stygian-zinogre/`。构建器会检查登记，不安装或启动游戏。混装时用隔离目录，保留 `+0x684B4` 的共享体型回调和 [port.json](port.json) 登记的 14 处独占入口。游戏资源、私有输入和编译输出均留在本地。

Output goes to `out/stygian/runtime_mods/stygian-zinogre/`. The builder checks registration without installing the mod or launching the game. Use an isolated mix test to verify the shared size callback at `+0x684B4` and the 14 exclusive sites in [port.json](port.json). Keep game content, private inputs and all build output local.
