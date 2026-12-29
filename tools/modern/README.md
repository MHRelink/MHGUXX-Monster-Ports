# 新时代怪物的构建工具 / Modern port toolchain

从仓库根目录执行 [BUILD.md](../../BUILD.md) 中的命令。入口为 [build_modern.py](../build_modern.py)。工具不会下载游戏、安装 MOD、修改存档或改写 SDK。每个输出都在检查通过后才放到指定的新目录。正常构建自动清除中间文件。排错时可传 `--work <新目录>` 保留本地中间产物，工作目录里可能有游戏数据，请放在仓库外。

Run [build_modern.py](../build_modern.py) from the checkout root with the [build instructions](../../BUILD.md). It stages a new output only after validation. It never installs mods, edits saves, fetches game data or changes the SDK. The default scratch directory is temporary. For diagnostics, use `--work <fresh-directory>` outside the repository. Intermediates can contain private game data.

## 共同依赖 / Shared dependencies

先按 [requirements.txt](requirements.txt) 安装 Python 依赖。完整转换使用 Rust nightly、Cargo、MinGW-w64 GCC、Android NDK r27c 与 Relink 1.0-preview 的 `runtime` 源码目录。请用简短英文路径。写入器以 `cargo +nightly build --release --locked` 构建，网络受限时先备齐依赖再用 `--offline`。只重编蛮颚龙已有输入时不运行 Rust、音频或模型转换。

Install [the Python dependencies](requirements.txt). Full builds use Rust nightly, Cargo, MinGW-w64 GCC, Android NDK r27c and the Relink 1.0-preview `runtime` source directory. Prefer short ASCII paths. The writer builds with the committed lockfile. Supply cached crates for `--offline`. Recompiling Anjanath from prepared inputs skips the Rust, audio and model conversion stages.

以下相对路径均位于自备的 `MHGU_TOOLS` 下。第三方工具及其许可留在各自的来源项目中。请使用对应作者授权的副本。

Paths below are relative to your own `MHGU_TOOLS` directory. Use authorized local copies under each upstream project’s terms. Third-party source and executables stay outside this checkout.

| 用途 / Use | 本地位置 / Location | 参考版本或来源 / Reference |
| --- | --- | --- |
| 两者 / Both | `frontier-weapon-sdk/crates/mhgu-resource/{Cargo.toml,src}` | [super-wzk/mhgu-mods · db645f5](https://github.com/super-wzk/mhgu-mods/tree/db645f5dc1f6b151fb1a61c4e46461517d4f39fe/crates/mhgu-resource) |
| 两者 / Both | `mhw_audio_tools/wwiser-master/wwiser.py` | [bnnm/wwiser](https://github.com/bnnm/wwiser) · v20260808 |
| 两者 / Both | `mhw_audio_tools/vgmstream-r2168/vgmstream-cli.exe` | [vgmstream](https://github.com/vgmstream/vgmstream) · r2168 |
| 蛮颚龙 / Anjanath | `mhw_anim_tools/core` | [mhw-anim-tools](https://github.com/wowo-dot/mhw-anim-tools) · v1.1.0 |
| 蛮颚龙 / Anjanath | `mhw_efx/{efx_format,epv_format}` | [MHW-EFX-Editor](https://github.com/Dimcirui/MHW-EFX-Editor) · 0.7.1 |
| 冰狼龙 / Lunagaron | `reasy-8c35b7c/{source,python}` | [REasy · 8c35b7c](https://github.com/yun-wulian/REasy/tree/8c35b7c39e47b26f27b9ef46e13fdd330c9ddbba) |
| 冰狼龙 / Lunagaron | `re-engine/RE_RSZ/rszmhrise.json` | [RE_RSZ · 0f38c0b](https://github.com/seifhassine/RE_RSZ/tree/0f38c0b45a16ac9ebd1b0657b4e02916a297a6ba) |
| 冰狼龙 / Lunagaron | `re-engine/REE.PAK.Tool/Projects/MHR_NSW_Release.list` | [REE.PAK.Tool · 8d00ed4](https://github.com/seifhassine/REE.PAK.Tool/tree/8d00ed423d10d48006c098ba3e043af68ebaafdc) |

冰狼龙用 REasy 匹配当前 Python 的 fastmesh 扩展、枚举及 RSZ 表。特效纹理转换需 `--sdk` 下的 `nvn/astc.c` 及 NDK 的 `clang.exe`、`ld.lld.exe`。蛮颚龙外部解析器也可用 `--anim`、`--efx` 分别指定含 `core` 和 `efx_format` 的父目录。

Lunagaron needs the REasy fastmesh extension matching your Python build, enums and RSZ tables. Its effects pipeline uses `nvn/astc.c` under `--sdk` with the NDK’s `clang.exe` and `ld.lld.exe`. For Anjanath, `--anim` and `--efx` may point directly to the parents of `core` and `efx_format`.

## 源码分工 / Layout

- [bridge](bridge) 负责源数据、骨架、动作及 GU 物种资源。The adapters read source assets and assemble skeleton, motion and species data.
- [formats](formats) 和 [rise](rise) 处理本地格式、音效事件、特效及动作图。They supply local format readers, audio, VFX and motion helpers.
- [writer](writer) 将转换后的数据写为 GU 资源。[project.py](project.py) 在临时目录复原各模块需要的相对路径，再调用本地编译器。The writer emits GU resources. The project driver creates the expected relative paths in a fresh work tree and invokes the local compilers.
- [蛮颚龙 / Anjanath](../../ports/anjanath-lab) · [冰狼龙 / Lunagaron](../../ports/sunbreak-lunagaron)
