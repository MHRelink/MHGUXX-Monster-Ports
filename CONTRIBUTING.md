# 协作与占号 / Collaboration and reservations

[交给 AI / AI prompt](AI-REGISTRATION.md#prompt) · [代码和外链 / Source and links](AI-REGISTRATION.md#source) · [验证清单 / Checklist](AI-REGISTRATION.md#verify)

从根目录运行 `python -B tools/registry.py plan MODULE --json`。填写登记目录名，新 ID 也可以查。可加 `--compat ../MHGUXX-Mod-Compatibility` 找两库同名项目。它只查本地副本，不能确定编号空闲或替代跨库检查。

Use the registration directory name with `plan`, including for proposed IDs. An optional `--compat` checkout helps identify existing projects. This local lookup cannot establish availability or replace cross-repository checks.

## 共同维护已有模块 / Maintaining existing modules

有写权限的成员可从最新 `main` 新建分支，修改其他作者已授权团队共同维护的源码，包括怪物行为、动作、音效与特效代码、装备、地图、武器、酒馆菜单和构建工具。只读成员和外部贡献者可从 fork 提交 PR。保留作者署名、许可和来源说明。授权范围不清时先向作者确认。

`maintainer` 负责协调同一模块的工作，其他成员也可提交修复和功能。先查看进行中的 PR，协调重叠改动。沿用模块 ID、负责人、物种、任务、资源和共享运行关系。维护已有模块无需重新占号。新增占用先预留，负责人交接在 PR 中单独说明。共享工具和菜单改动请列出受影响模块，单独评审。

所有成员（含管理员）均通过 PR 合入 `main`。合并前须同步最新 `main`，通过 `ports` 和 `compatibility` 两项检查，并解决所有评审讨论。无需其他成员批准。禁止强推或删除主分支。

Writers can branch from current `main` and work on code that other authors have authorized for shared maintenance. This includes monster behavior, motion, sound and effects code, equipment, maps, weapons, the Pub menu and build tools. Read-only members and external contributors can submit PRs from forks. Preserve attribution, licenses and provenance. Confirm unclear permissions with the author before editing.

The `maintainer` coordinates overlapping work. Other contributors may submit fixes and features. Check open PRs first. Keep the existing module ID, maintainer, species, quests, resource claims and shared runtime bindings. Reserve only new claims. Explain maintainer transfers explicitly. List affected modules and review shared tools or menu changes separately.

Everyone, including administrators, must use a PR to merge into `main`. Update the branch from `main`, pass both `ports` and `compatibility`, and resolve all review threads before merging. Approval from another member is optional. Force pushes and deletion of `main` are disabled.

## 新增移植先预留 / Reserve new ports first

在仓库根目录运行以下命令。把示例名、来源、账号、物种和地图换成实际值。可先审阅并启用仓库内的提交前检查。`git config --local core.hooksPath .githooks` 仅设置当前克隆，已有本地钩子时请手动合并。

Run from the repository root. Replace the example values with the real module ID, title, GitHub login, species and map. Review the optional pre-commit hook before enabling it with `git config --local core.hooksPath .githooks` in a fresh clone. Preserve any existing hooks.

先给下方 `reserve` 命令加 `--dry-run`，复核默认编号和路径后去掉该参数。推送前确认授权。First preview the reservation with `--dry-run`, review all IDs and paths, then omit that flag. Push only when authorized.

~~~sh
git fetch origin main
git switch -c reserve/example-port origin/main
python -X utf8 tools/registry.py list
python -X utf8 tools/registry.py reserve --module example-port --name "示例 / Example" --maintainer your-login --source Frontier --era spinoff --species 600 --map 23
python -X utf8 tools/registry.py check --base origin/main
git add ports/example-port/port.json
git diff --cached
python -B tools/source_check.py --preview
git commit -m "Reserve example-port"
git push -u origin reserve/example-port
~~~

1. **预留**。新增怪物的首个 PR 只提交该模块目录的 `port.json`。打开的 PR 之间可能同时申请同一编号。先合并者保留，后合并者同步 main 后重选。合并前检查 PR 的最新合并结果。请勿直推 main。
2. **开发**。从最新 main 新开 `port/<module>` 分支。实现放在对应模块的目录里，新增 `recipe.py` 自动出现在 4G 构建入口。共享工具、柜台或上游改动请分开评审。登记的负责人负责协调同一怪物。
3. **接入**。在开发分支把 `reserved` 改成 `active` 后重建入口和怪物。检查实际叠加目录，实测接取、出发、出生、战斗、结算、回城和禁用回退。在 PR 附上宿主版本、混装顺序、实测与未测范围。
4. **退役**。改为 `retired`，保留旧编号和路径，避免旧存档或旧包指向另一只怪。只有 `active` 会生成菜单条目。不要提交生成表、游戏文件、日志、存档、密钥、SDK、第三方源码、反编译源码或编译产物。

1. **Reserve** only the new module's `port.json` in its first PR. Open PRs can still request the same ID. The first merged reservation wins. Update the other branch against main and choose another free ID. Check the current merge result before merging. Avoid direct pushes to main.
2. **Develop** on `port/<module>` from current main. Keep changes in the relevant module directory. The 4G builder discovers new `recipe.py` files. Submit shared tool, menu and upstream changes for separate review. Coordinate changes with the listed maintainer.
3. **Activate** on your development branch. Change `reserved` to `active`, rebuild the menu and mod, check the staging tree, then test acceptance, departure, spawn, combat, completion, return and menu fallback. Report the host, module order, coverage and gaps.
4. **Retire** with `retired`. Preserve IDs and paths for old saves and installations. Only `active` entries reach the menu. Keep generated tables, game data, logs, saves, keys, SDKs, third-party or decompiled code and build outputs out of Git.

<a id="portrait-paths"></a>
### 任务头像的路径 / Quest portrait paths

新怪物默认使用大写的 GUI 目录。以蛮颚龙为例，登记、清单和实际文件应使用以下拼写。

New monster reservations use an uppercase GUI directory. Keep the same spelling in all three places, as shown for Anjanath.

| 位置 / Location | 示例 / Example |
| --- | --- |
| port.json → icon.path | `GUI/icon/anjanath_mr` |
| content.json 和 actions.json 中的 JSON 字符串 / JSON string in both manifests | `"GUI\\icon\\anjanath_mr"` |
| 模块内纹理 / Texture in the module | `romfs/nativeNX/GUI/icon/anjanath_mr.tex` |

Relink 合并同名目录时保留先加载的拼写。与其他使用 GUI 的 MOD 混装时，小写 gui 可能导致任务可接但头像空白。资源占用仍按忽略大小写的路径查重。构建后用下方命令核对实际文件名及清单，Windows 上也要检查。升级时，先把旧模块目录备份到加载目录外，再放入新目录，避免合并复制保留旧拼写。保留个人设置和启用顺序。

Relink keeps the spelling of the first directory when merging overlays. A lowercase gui path can leave a blank portrait even when the hunt appears in the list. Claims still collide regardless of case. Run the command below to check the exact texture and manifest paths, including on Windows. When upgrading, back up the old module outside the load directory and install the fresh folder so the old casing cannot survive a folder merge. Keep personal settings and load order.

~~~sh
python -B -X utf8 tools/registry.py check --mods out/play/runtime_mods
~~~

## 武器 / Weapons

武器按运行模块登记，先读[预留、导入和构建示例](weapons/README.md)。新增武器模块的首个 PR 只提交对应的 `weapons/<module>/weapon.json`。模块名、物品、文件和 Hook 与怪物一起查冲突。武器不占物种号或任务号。

Reserve each weapon runtime with one `weapons/<module>/weapon.json` in its first PR. See the [weapon examples](weapons/README.md). Module names, items, file paths and hooks share conflict checks with monster ports. Weapons need no species or quest IDs.

<a id="retirement"></a>
## 单独退役 / Retire one registration

~~~sh
python -B -X utf8 tools/registry.py retire --module example-port --dry-run
python -B -X utf8 tools/registry.py retire --module example-port
python -B -X utf8 tools/registry.py check --base origin/main
~~~

先预览。第二条命令只将这一份登记改成 `retired`。保留原目录、物种、任务、报酬、物品、图标、路径、武器编号和 `runtime_module`。主登记也能退役，仍在用的形态继续沿用原来的运行目录、地图和地图提供者登记的附加路径。清空整组前，先处理其他任务对该地图的依赖。武器种类仍有其他模块在用时也会阻止退役。

**重建怪物包和酒馆。** 排除已退役形态的怪物、任务、图标、专用物品、奖励和私有文件。单改酒馆表会让旧包中的任务回到普通柜台。用空目录核对 `check --mods`，退出游戏，备份存档，移走旧运行目录后再装重建的版本。全部退役才移走整个包。仓库命令不修改玩家的安装目录、开关和存档。

Preview first. The second command marks only the selected record as `retired`. Keep its directory, claims and original runtime binding. A retired primary still identifies the runtime, maps and extra map-provider files for surviving forms. Resolve external map or weapon-type dependencies before removing their last provider.

**Rebuild the monster and Pub together.** Exclude retired actors, hunts, icons, private items, rewards and files. Changing the menu alone can return old hunts to the regular counter. Audit a clean staging tree with `check --mods`. Back up saves, close the game and replace the old module directory instead of overlaying stale files. Remove the whole module when the last form retires. Registry commands leave installations, preferences and saves alone.

## 登记字段 / Claims

| 字段 / Field | 约定 / Convention |
| --- | --- |
| `module`, `maintainer`, `source` | 目录名等于登记 ID。mod.ini 用运行 ID，默认等于登记 ID，共用包见下一行。填写协调人和来源作品。Match the folder to the registration ID and mod.ini to the runtime ID. Give the maintainer and source game. |
| `runtime_module` | 副形态直接指向同一负责人的主登记。未退役成员的状态须一致。酒馆和 `--mods` 始终使用主包 ID。Point directly to a primary with the same maintainer. Non-retired members must agree on status. The Pub and staging audit retain the primary runtime ID. |
| `era` | `modern` = 新时代 / New. `legacy`、`spinoff` = 旧时代 / Old. |
| `species`, `icon` | 登记完整物种号和独占图标编号、路径。模板可复用。Use the full species ID and a unique icon code and key. Base templates may be shared. |
| `quests` | 每项写 `id`、`map`、`stars`、`rem`、`order`。可另填 `template`。同一怪物多任务需不同任务号与报酬后五位。Use unique quest IDs and private reward suffixes per hunt. Stars 1–8 control grouping. Order breaks ties by quest ID. |
| `items`, `ranks` | 新物品 ID、捕获及破坏报酬档位。New item IDs and per-species reward ranks. |
| `maps` | 只登记自己提供的自制地图基础号。使用同一地图无需重复占号。Only declare custom base maps you provide. Other quests can share them. |
| `paths` | 相对 romfs/nativeNX 的其余独占路径，使用 /。怪物 ARC、图标、任务 ARC、EXT、QDL 和七种文本会自动登记。Extra exclusive paths relative to romfs/nativeNX. Omit automatically claimed enemy, icon and quest files. |
| `hooks` | GU 1.4.0 相对偏移、模式、范围。仅按物种过滤的 before/after 可共用，仍需换序混装实测。GU 1.4.0 relative offset, mode and scope. Only species-scoped before/after handlers can share a location. Test both loading orders. |

`check --base origin/main` 保留已合入的占用。`check --mods` 读取隔离构建目录下的模块，不根据启用表过滤。分别检查所有权、声明与实际文件、地图依赖及任务 ARC 与散装文件。登记检查无法发现所有代码行为或 ARC 内部共享资源冲突，仍需审查和实测。共享菜单的七处入口由菜单独占。

`check --base origin/main` preserves merged claims. `check --mods` examines all modules in the staged tree regardless of enabled state. It checks ownership, declared resources, map dependencies and consistency between quest archives and loose data. Review runtime behavior and shared internal archive paths separately. Seven Pub hooks are reserved for the menu.

对于占用多个指令位置的独占修改，用 `mode: "exclusive"` 并显式填写字节数 `size`。例如狱狼龙按 14 段、每段 8 字节登记，第二个指令位置也会拒绝重叠。只有物种条件匹配后才执行的独占修改，仍要登记为独占。

For an exclusive patch spanning several instruction words, set `mode` to `exclusive` and declare its byte length in `size`. Stygian Zinogre reserves fourteen 8-byte ranges. Each second word is checked for overlap too, even when the behavior runs only on the specified species.

体型入口 `+0x684B4` 由樱火龙、苍火龙和狱狼龙以 `before` 共用，只处理各自的物种、任务和抽签值。双火龙共用的弹体槽初始化为 `+0xD0CA90`。苍火龙另在 `+0x48C4F0` 过滤本次追击请求。更改结果或跳过原分支的 AROUND 在登记表中使用 `exclusive`。樱火龙 `+0xB0A30` 始终续接一次，仅修正转身三连第一发的起播边界。苍火龙 `+0x75338` 仅在指定飞行追击完整收招时改走原生空中收招。跨物种验证请交换加载顺序，再用原版 11306 核对雌雄火龙。

Pink, Azure and Stygian share the size selector at `+0x684B4` with species, quest and draw checks. The two Rath variants share shell assignment at `+0xD0CA90`. Azure filters its pursuit request at `+0x48C4F0`. Reserve an AROUND handler as `exclusive` if it can change a result or replace a branch. Pink forwards `+0xB0A30` once and corrects the first spinning shot at its entry boundary. Azure redirects `+0x75338` to native aerial recovery only at the end of its verified pursuit. Swap load order and compare both retail species in quest 11306.
