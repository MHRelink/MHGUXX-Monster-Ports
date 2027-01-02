# 让 AI 登记移植项目 / Register ports with AI

<a id="prompt"></a>
## 复制给 AI / Copy into your assistant

替换方括号，只把本地位置交给能访问工程的助手。Replace the brackets. Keep local paths private.

> 请按 https://github.com/MHRelink/MHGUXX-Monster-Ports 最新 main 的 AGENTS.md 和 AI-REGISTRATION.md，处理 [怪物或武器名称、来源作品]，项目位置 [目录]，模块 [ID 或请从清单核对]，负责人 [账号]。任务是 [预留 / 更新 / 补源码 / 接入验证]，允许公开及团队修改的范围和依据为 [说明]。先查占用、共享运行包、已有源码和未合并 PR。列出拟提交文件和待确认项，继续可做的检查。请 [仅准备本地改动 / 推分支并提 PR]，不要自动合并。新模块首个 PR 只交预留。回报验证、缺口和后续源码关联步骤。

> Follow AGENTS.md and AI-REGISTRATION.md on current main of https://github.com/MHRelink/MHGUXX-Monster-Ports for [monster or weapon, source title], project [path], module [ID or inspect manifest], maintainer [login]. Task [reserve / update / add source / activate and verify]. Approved public scope and editing rights [basis]. Inspect claims, runtime group, source and open PRs. List proposed files and gaps. [Local changes only / push a branch and open a PR]. Do not merge. Reserve only in the first PR for a new module. Report checks and source handoff.

<a id="plan"></a>
## 1. 先查归属 / Inspect ownership

读 [AGENTS.md](AGENTS.md)、[登记规则](CONTRIBUTING.md) 和[构建说明](BUILD.md)。核对[进行中的 PR](https://github.com/MHRelink/MHGUXX-Monster-Ports/pulls)，从最新 `main` 建独立分支，保护已有改动。仓库根目录使用 Python 3.10+，示例值换成实际值。

Read the three guides, check open PRs and branch from current main without disturbing local edits. Use Python 3.10+ at the repository root. Replace all examples.

```sh
python -B tools/registry.py list
python -B tools/registry.py list-weapons
python -B tools/registry.py plan mhfz-em078 --json
```

`plan` 只读。按登记 ID 查，再核对运行 ID、关联模块和实际构建入口。如苍眠鸟登记为 `mhfz-em078`，与另外两种眠鸟共用 `hypnoc-forest`。副登记的 `runtime_module` 直接指向同负责人的主登记，未退役成员状态一致。三种眠鸟可单独退役，司银龙两形态一起提供。

Use the read-only plan for the registration ID. Verify the runtime, related modules and build entry. Breeding Hypnocatrice shares the `hypnoc-forest` runtime. Secondary entries point directly to a primary with the same maintainer. Non-retired members must agree on state. The birds can retire individually. Both Harudomerugu forms ship together.

有最新兼容库副本时先加 `--compat ../MHGUXX-Mod-Compatibility`。例如 `mhfz-em150` 可能先在兼容库出现。检查 `compatibility.members` 和 `compatibility.records`，核对归属后再决定是否预留。未提供副本时该字段为 `null`。本地查不到不能证明可占用。

- `record` 是本库原登记，`members` 是同包成员及状态。`source.entries` 只列常见入口文件，不验证实际交付版本。
- `related` 按运行 ID 标出 `requires` 提供者、`dependent` 使用方和共享 Hook。先核对状态，预留中的模块尚不能直接混装。

Use `--compat` early when available. Check the snapshot and records before reserving, even when this checkout has no entry. The lookup is local. Source entries are hints, not proof of a build. Review providers, consumers and shared hooks by runtime and check member states before testing.

<a id="reserve"></a>
## 2. 选择登记路径 / Choose a route

| 当前情况 / State | 操作 / Action |
|---|---|
| 新模块 / New | 选下方一条预览，核对 JSON 的 `target` 和 `record`。确认后去掉 `--dry-run` 才创建。Preview one record, then omit the flag to create it. |
| `reserved` | 查预留是否已合入。合入后从最新主分支开发，接入时改为 `active` 并验证。Develop after merge, activate and verify on a new branch. |
| `active` | 在原目录增量修改，保留负责人、占用和署名。仅新增占用先预留。Edit in place and reserve only additions. |
| `retired` | 编号和路径保留。按[退役规则](CONTRIBUTING.md#retirement)核对仍在用的成员及依赖。Keep claims and check surviving members and providers. |

```sh
python -B tools/registry.py reserve --module example-port --name "Example" --maintainer your-login --source Frontier --era spinoff --species 600 --map 23 --dry-run
python -B tools/registry.py reserve-weapon --module example-blade --name "Trial Blade" --maintainer your-login --source Original --weapon 0 --equipment 48011 --dry-run
```

- **怪物**　核对物种、任务、地图提供者、报酬、[头像大小写](CONTRIBUTING.md#portrait-paths)、物品、独占路径和 Hook 实际写入范围。预览中的默认值逐项核实。
- **武器**　按[武器指南](weapons/README.md)核对种类、装备、模型、风格、图标和提供者。已有批次可用 `--content local/blade/content.json` 代替手填种类和装备，只提取占用。引用已有素材无需再占号。
- **首个 PR 只提交一个预留文件**，即 `ports/ID/port.json` 或 `weapons/ID/weapon.json`。完成[第 4 步](#verify)并等预留合入，随后另开实现 PR。未合并的申请仍可能撞号。

Check monster species, hunts, maps, rewards, portrait case, items, paths and hook ranges. Review weapon classes, equipment, models, styles, icons and providers. Local content import extracts claims only. Submit just the single reservation file in the first PR. Run [step 4](#verify). Wait for merge before opening a separate implementation PR.

<a id="source"></a>
## 3. 上传或关联源码 / Share or link source

**`source` 填来源作品名。** 代码通过项目目录和运行包归属关联。核对作者、公开与团队修改授权、交付版本和实际构建输入，逐文件整理。保留署名及许可，写明源码入口、工具链、外部输入、构建和测试命令。

The `source` field names the source game. Associate code through its project directory and runtime ownership. Verify rights, credits, license, actual revision and build inputs. Document entry points, tools, local prerequisites, build and test commands.

| 位置 / Location | 提交内容 / What to submit |
|---|---|
| [ports/](ports/) | 模块目录放原创源码和 README。4G 参考[樱火龙](ports/pink-rathian/)，共享包参考[眠鸟](ports/hypnoc-forest/)。Keep shared implementation under its owning runtime. |
| [weapons/](weapons/) | 模块目录放原创清单 `content.json`、允许的源码与构建说明。可用本地输入构建。Submit original manifests, permitted source and build instructions. |
| 外部源码 / External | 在模块 README 关联获准披露的仓库、提交、入口和构建路径。私库名称与路径也会公开。授权不明时只处理已获准的元数据。Document approved pointers only. Private repo details become public. |

例如共用包可把源码对应关系写在成员 README，链接主包的相对路径。外部项目可沿用下列格式，替换占位内容。不要在本库增加兼容库的 `source.json` 或向登记 JSON 添加字段。For shared packages link the primary folder from the member README. For upstream code adapt the example below. Do not extend the registry schema or copy the compatibility repo's source.json here.

> 源码 / Source — `https://github.com/OWNER/REPO/tree/COMMIT`，入口 `src/main.c`，构建 `BUILD.md`。适用版本 [正式版本或开发状态]。作者及授权 [公开依据]。需自行准备 [本地输入]。

对照 [.gitignore](.gitignore) 和 [source_check.py](tools/source_check.py)。游戏资源、第三方及反编译源码、SDK、私人路径、密钥、原始采集、存档、生成表和成品留在本地。未支持的格式单独评审，勿改后缀或强加文件。Keep game data, third-party or decompiled source, SDKs, private information, captures, saves, generated tables and builds local. Review unsupported formats separately.

**跨仓关联**　移植占用以本库为准。合入后核对[兼容库快照](https://github.com/MHRelink/MHGUXX-Mod-Compatibility/blob/main/CONTRIBUTING.md#monster-ports)。正式交付时按[兼容库 AI 指南](https://github.com/MHRelink/MHGUXX-Mod-Compatibility/blob/main/docs/ai-registration.md)用运行 ID 关联，`port` 同运行 ID，避免重复申报。若本库维护源码，可在兼容库链接获准公开的实际交付提交。候选源码和 `active` 均不能单独证明正式版本。另仓写入须有相应授权。

Verify the downstream snapshot after merge. Register releases there under the runtime ID, set `port` to that ID and reuse existing claims. Link the actual released revision where authorized. Active status or candidate source alone cannot confirm a release. Verify permission before writing to another repository.

<a id="verify"></a>
## 4. 检查与交付 / Verify and hand off

```sh
python -B tools/registry.py check --base origin/main
python -B -m unittest discover -s tests
git status --short
```

接入时按 [BUILD.md](BUILD.md) 在全新隔离目录构建，怪物同步重建酒馆，放入地图或武器种类提供者，运行 `python -B tools/registry.py check --mods out/play/runtime_mods`。该检查读取目录内所有模块。实测任务接取、战斗、结算、回城和停用回退，或武器锻造、装备、重载和实战。共享入口交换加载顺序混装。记录平台与未测项。

For activation, build in fresh staging with dependencies. Rebuild the Pub for monsters. Audit the entire staged tree, then test hunt flow and fallback or weapon creation, equip, reload and combat. Test shared changes in both load orders. Record platforms and untested cases.

可选的 `--compat` 用本地兼容库查询同名快照、正式登记和开发计划。跨仓冲突由 `ports_diff.py` 对照 PR 基线检查。下面假设旁边有最新兼容库和干净的目标主分支副本，按实际目录替换。

The optional lookup uses local compatibility records. Check cross-repository conflicts separately against the clean PR base. Substitute the actual checkout paths.

```sh
python -B tools/registry.py plan mhfz-em078 --compat ../MHGUXX-Mod-Compatibility --json
python -B ../MHGUXX-Mod-Compatibility/tools/ports_diff.py . --base ../ports-main
```

用 `git check-ignore -v -- 路径` 排查未出现在变更中的文件。逐项暂存审核过的路径。下例只适用于首次怪物预留。`source_check.py` 检查 Git 暂存区，不能确认授权。Stage reviewed paths individually. This example is for a first monster reservation only. The index check cannot establish rights.

```sh
git add -- ports/example-port/port.json
git diff --cached --check
git diff --cached
python -B tools/source_check.py --preview
```

`--preview` 只列暂存区相对 HEAD 的文件状态及路径，并检查整个暂存区。核对已审清单、未暂存差异和 PR 全部提交，避免遗漏或夹带其他工作。The preview lists staged paths relative to HEAD and validates the full index. Check the complete branch diff separately.

解决冲突后按授权提交、推送自己的分支并用 [PR 模板](.github/pull_request_template.md) 提交到 `main`。回报登记与源码路径、验证、缺口、回退方案和 PR 链接或本地状态。合并前同步主分支，通过 `ports` 和 `compatibility`，解决所有讨论，默认交给维护者合并。

Resolve conflicts. Commit and push only when authorized. Open a PR against main using the template. Report registration, source, checks, gaps, rollback and PR or local status. Update from main, pass both checks and resolve review threads. Leave merging to maintainers by default.
