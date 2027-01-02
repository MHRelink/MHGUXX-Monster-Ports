# 团队共同维护 / Shared maintenance

接到预留、接入、更新或上传源码请求，先读 [AI 登记指南](AI-REGISTRATION.md)。用 `python -B tools/registry.py plan MODULE --json` 区分登记 ID 与运行 ID，有兼容库副本时加 `--compat PATH`。新怪物和武器分别用 `reserve` 和 `reserve-weapon` 加 `--dry-run` 预览。首个 PR 只提交该模块的预留 JSON，合入后再提交实现。字段 `source` 填来源作品，外链写在模块说明中。分别核实公开、团队修改和推送权限。逐文件审核并暂存后运行 `python -B tools/source_check.py --preview`。按 [PR 模板](.github/pull_request_template.md) 回报状态、源码位置、验证和缺口，默认交给维护者合并。

For reservations, activation, updates or source sharing, follow the [AI guide](AI-REGISTRATION.md). Run `python -B tools/registry.py plan MODULE --json` with the registration ID. Add `--compat PATH` for a local compatibility checkout. Preview new claims with `--dry-run`. The first PR contains only the new reservation JSON. Submit implementation after merge. Keep the source game in `source` and approved pointers in the module README. Verify disclosure, edit and push permissions. Stage reviewed files individually and run `python -B tools/source_check.py --preview`. Report evidence and gaps using the PR template. Leave merging to maintainers by default.

先读 [协作与占号](CONTRIBUTING.md) 和 [构建说明](BUILD.md)。在仓库根目录执行命令。

1. 从最新 `main` 新建分支，核对登记和进行中的 PR。有写权限的成员可修改他人已授权共享的源码。保留署名、许可、负责人、编号和资源归属。协调重叠改动，保护其他成员未合并的工作。
2. 查看 `python -B tools/registry.py list`。已有模块沿用原登记，新增占用先预留。保留退役编号。共享模块中可独立退役的怪物与同一怪物的多形态分别处理。司银龙两形态一起提供。
3. 提交前运行 `python -B tools/registry.py check --base origin/main` 和改动相关测试。共享入口变更要隔离混装并交换加载顺序。说明平台、实测范围、未测项和回退方法。
4. 游戏资源、第三方源码、反编译源码、存档、密钥、原始日志、SDK 和构建产物留在本地。按授权推送工作分支。所有成员（含管理员）均通过 PR 合入 `main`。合并前须同步最新 `main`，通过 `ports` 和 `compatibility` 两项检查，并解决所有评审讨论。无需其他成员批准。

Read [Contributing](CONTRIBUTING.md) and [Build](BUILD.md) first. Run commands from the repository root.

1. Branch from current `main`. Check registrations and open PRs. Writers may edit code authorized for team maintenance by other authors. Preserve credits, licenses, maintainers, IDs and resource ownership. Coordinate overlapping edits and protect pending contributions.
2. Run `python -B tools/registry.py list`. Reuse existing registrations, reserve new claims first and retain retired IDs. Distinguish independent monsters sharing a runtime from multiple forms of one monster. Both Harudomerugu forms ship together.
3. Run `python -B tools/registry.py check --base origin/main` and relevant tests before committing. Test shared changes in isolation with both load orders. Document platforms, evidence, gaps and rollback.
4. Keep game assets, third-party and decompiled code, saves, keys, raw logs, SDKs and builds local. Push your branch when authorized. Everyone, including administrators, must use a PR to merge into `main`. Update the branch from `main`, pass both `ports` and `compatibility`, and resolve all review threads before merging. Approval from another member is optional.
