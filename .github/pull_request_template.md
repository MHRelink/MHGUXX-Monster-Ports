<!-- AI 提交清单 / AI checklist: AI-REGISTRATION.md#verify -->
## 共同维护 / Shared maintenance

- 变更类型与涉及模块（已有模块修复、新增预留、共享工具或文档） / Change type and affected modules
- 原作者、授权依据、保留的署名与许可（涉及他人源码时） / Original authors, permission, credits and licenses for cross-author changes
- 与负责人协调的重叠改动、关联 PR 及回退方法 / Overlapping work, related PRs and rollback
- 合并前同步 `main`，通过 `ports` 和 `compatibility`，解决所有评审讨论。无需其他成员批准。 / Update from `main`, pass `ports` and `compatibility`, and resolve all review threads. Approval from another member is optional.

## 怪物或武器与负责人（如适用） / Monster or weapon and maintainer (if applicable)

- 模块、负责人、来源作品、年代 / Module, maintainer, title, era
- 预留或实现、关联 PR / Reservation or implementation, related PR
- 怪物的物种、任务、地图、区域、模板及共享运行包 / Species, quest, map, area, donor and shared runtime
- 武器的种类、装备、风格、私有图标及依赖 / Weapon classes, equipment, styles, private icons and dependencies
- 退役时保留的编号和仍在用的成员 / Retained IDs and surviving members on retirement

## 源码对应关系 / Source and runtime

- 首次预留只提交登记 JSON。实现 PR 补充已合入的预留、主运行 ID、成员、源码和构建入口 / For new reservations submit only the record. For implementation link the merged reservation, runtime ID, members, code and build guide.
- 外链只列获准公开的提交及路径。说明候选源码与正式版差异、兼容库关联状态 / Give only approved pointers. Describe release drift and compatibility registry status.

## 冲突与验证 / Compatibility

- [ ] 已合并最新 main 并运行登记检查 / Updated against main and checked reservations
- [ ] 仅提交获准共享的源码、文档与登记信息 / Only authorized source, documentation and metadata
- 共享处理、依赖和回退 / Shared hooks, dependencies, fallback
- 构建与实测范围、未测项目 / Builds, in-game checks and remaining gaps

仅预留编号时可标明未构建。不要附游戏文件或存档。
For reservations, mark unbuilt work explicitly. Keep game and save files local.
