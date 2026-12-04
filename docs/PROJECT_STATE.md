# RulePilot 项目状态

本文件是当前状态的唯一汇总入口。最近核对日期为 2026-12-04。历史快照保留当时的信息边界，见 [M0 原报告](M0_STATE_RECOVERY_2026-12-04.md)。

## 项目、环境与当前授权

RulePilot 参加 SHEIN AI Innovation Challenge O2（AI Product Auditor）。目标是按 O2 协议 v1.3.1 从商品材料提取可追溯事实，由版本化确定性规则给出审核结论，并支持标注、迭代和评估。负责人交接的比赛截止日期为 2026-12-09（CHAT_HANDOVER）。

项目根目录为 `C:\Users\lenovo\Desktop\RulePilot\`。Windows 11，项目解释器 `.venv\Scripts\python.exe`（Python 3.12.14），FastAPI + Uvicorn、React + Vite、SQLite。官方包 `C:\Users\lenovo\Desktop\O2_AI商品审核官_资料包` 始终只读。环境版本依据历史交接，本次未重新探测全部版本。

已具备 B001 人工事实审核后端、前端任务创建和 CLI-1 构建加载。M1-PROJECT-CONTROL 的授权仅限六份管理文档及必要父目录，交付后待独立审查。12 月 1 日冲刺草案缺少生效确认，不按日历认定 D3。

当前没有已确认的下一项实施工单；CLI-2 设计调查属于候选任务，尚未获得实施或调查授权。

## 证据口径

| 标记 | 适用证据 |
|---|---|
| LOCAL_SOURCE | 本地源码、测试文件、设计或决策文档；测试文件只证明存在用例。 |
| LOCAL_TEST_RECORD | 本地文档中保存的历史执行记录或结果转述，作用域限于当时版本。 |
| EXTERNAL_ACCEPTANCE_RECORD | 负责人提供的历史独立验收及 ChatGPT 审查结论；本地未找到完整原件。 |
| CHAT_HANDOVER | 负责人在 M1 中提供的项目交接基线。 |
| CURRENT_INSPECTION | M0 对实际源码、测试、文件存在性和指定摘要的只读核实。 |
| UNKNOWN | 证据不足，当前无法确认。 |

## 模块状态

表中“未知”均取 UNKNOWN 含义；“不适用”表示该项仅为设计或尚无实现可验收。独立审查、验收和冻结分别记录。索引在表后。

| 模块 | 实现范围 | 有测试 | 通过记录 | 独立审查 | 验收 | 冻结 | 遗留问题 / 证据 |
|---|---|---|---|---|---|---|---|
| V1.2 | 总体架构设计 | 不适用 | 不适用 | 独立性未知 | 架构获批 | 是 | 后续设计依基线复核 [1] |
| A1 | 严格 JSON/JSONL、Schema 与官方语义校验 | 有 | 初版 47，通过，退出 0；后续记录 54 项 | 独立性未知 | 已验收 | 是 | 标注 value 类型、目标页码一致性的补充检查暂停 [1,2] |
| A2-0 | 官方哈希调查，历史交接记载完成 | 不适用 | 不适用 | 未知 | 未知 | 未知 | 独立调查原件未找到 [1] |
| A2-1 | Windows 路径授权与句柄读写 | 有 | 专项 68 通过、2 跳过，退出 0 | 独立性未知 | 有条件验收 | 是 | 符号链接 1314；其他 Reparse Point 缺真实夹具 [1,3] |
| A2-1.1 | 身份描述接口 | 有 | 专项精确结果未知 | 独立性未知 | 已验收 | 是 | 无单独完整测试记录 [1,3] |
| A2-2A | 仅主体安全设计 | 不适用 | 不适用 | 独立性未知 | 设计有条件通过 | 未知 | 运行时证据缺失 [1] |
| A2-2B-0 | 四项纯数据契约修订已实现 | 有 | 旧版 246 通过、退出 0；草案记新版 374 项通过，退出码未知 | 最终复审未知 | 未知 | 未知 | 需复核修订版签认 [4] |
| Snapshot 执行层 | 未发现 SnapshotManager、WorkerRunner、HostImportManager；B-1 至 B-5 尚未完成 | 完整运行测试未知 | 未知 | 未知 | 无已核实验收 | 未知 | A2-2C/D 尚无完成证据 [1,4] |
| B001 3.0 / 3.1 | 独立版本判定，阈值分别为 100 / 80 mm | 有 | B001 166 + A1 54，共 220 通过、42 子测试通过、退出 0 | 是，外部记录 | 正式审查通过 | 是 | 同号证明日期边界待澄清 [5,E1] |
| 人工审核 V1 后端 | 创建、列表、详情、执行、结果、SQLite、幂等 | 有 | 当前版本未知 | 未知 | 未知 | 未知 | 使用开发标识，尚未绑定 CLI 产物 [6] |
| 人工审核前端 | 人工事实表单与任务创建 | 有 | 当前版本未知 | 未知 | 未知 | 未知 | 缺列表、详情加载、页面执行和结果展示 [6] |
| CLI-0 | 架构调查已完成，属设计交付 | 不适用 | 不适用 | 未知 | 未知 | 未知 | 来源为负责人交接 [7] |
| CLI-1 | B001 双版本 build、load、就绪探测 | 有 | 外部专项 49 通过、0 失败、0 跳过、退出 0 | 是，外部记录 | 有条件通过 | 未知 | 正式任务生命周期和收据信任来源仍待设计 [8,E2] |
| 正式 infer / annotate / iterate / evaluate | 尚未实现；CLI 占位返回 2 | 有占位拒绝测试 | 正式功能不适用 | 不适用 | 不适用 | 不适用 | 五命令中的 build 仅覆盖 B001 [8] |
| 真实材料提取、R001—R060、双插件 | 尚未实现 | 完整功能测试未知 | 未知 | 不适用 | 不适用 | 不适用 | 人工 facts 仅供人工审核；尚缺正式材料处理 [6,8] |

### 本地及交接证据索引

1. LOCAL_SOURCE：[11 月 30 日交接](PROJECT_HANDOFF_2026-11-30.md)，含架构批准、历史验收、冻结范围和 14 项摘要。
2. LOCAL_SOURCE / LOCAL_TEST_RECORD：[A1 验收记录](A1协议基础建设验收记录.md)、`backend/app/protocol/`、`tests/test_protocol_a1.py`。
3. LOCAL_SOURCE / LOCAL_TEST_RECORD：[A2-1 记录](A2-1路径安全设计与验收记录.md)、`backend/app/security/path_policy.py`、`tests/test_path_policy{,_identity}.py`。当时全量 123 通过、2 跳过、44 子测试通过，退出 0。
4. CURRENT_INSPECTION / LOCAL_SOURCE：`backend/app/security/snapshot_contracts.py` 和 `tests/test_snapshot_contracts.py` 均可定位状态/验证结果配对、单文件预算不超过总预算、已释放租约拒收结果、DEVICE 与 NORMAL 属性约束。LOCAL_TEST_RECORD：246 来自旧交接，374 来自[冲刺草案](SPRINT_8D_PLAN_2026-12-01.md)，未见新版原始输出或最终签认。
5. LOCAL_SOURCE / LOCAL_TEST_RECORD：[B001 交付说明](B001_IMPLEMENTATION.md)、`backend/app/rules/b001.py` 的 evaluate_b001、`tests/test_b001.py`。规则对同号证明不同日期文本涉及非法日期或倒置区间的未决情形返回 rule_clarification_required、label=null。维持冻结。
6. CURRENT_INSPECTION / LOCAL_SOURCE：`backend/app/api/audits.py`、`backend/app/audit/{extractors,service,storage}.py`、`tests/test_audit_api.py`；`frontend/src/components/`、`frontend/tests/`。ManualFactExtractor 校验人工 facts，人工服务绑定 dev-b001-manual-no-build-v1。浏览器端到端结果未知。
7. CHAT_HANDOVER：CLI-0 选定独立 app.cli / argparse 五命令，CLI 不经 HTTP 回调自身、不连正式 SQLite；公共 B001 判定与视觉/材料提取分离。正式预测、内部报告、轨迹分别保存；插件需隔离异常和超时；annotate 依据目标观察记录，不能机械转换 Finding。
8. LOCAL_SOURCE：[CLI-1 说明](CLI1_IMPLEMENTATION.md)、`backend/app/cli/{__main__,build,runtime}.py`、`tests/test_cli_build.py`。官方五命令为 build、infer、annotate、iterate、evaluate；load 是本地验证入口。

### 外部验收证据清单

- **E1 / EXTERNAL_ACCEPTANCE_RECORD**：负责人在 M1 转述此前 ChatGPT 对话中的正式审查，确认 B001 规则引擎已冻结。本地交付说明仍写待主控审查，项目内缺统一最终冻结原件。冻结约束有效。
- **E2 / EXTERNAL_ACCEPTANCE_RECORD**：负责人提供的最新独立验收报告及 ChatGPT 审查给 CLI-1 有条件通过，专项结果见表。历史正式产物根 SHA256 为 `3e367638d302ecf9fad9d3aa9786eeed83aa2a6a0053a8333a1c6d8a9eb904d2`。本次未重算、未加载该产物；本地未找到完整验收原件。
- E2 确认双版本独立注册。固定附签场景下，3.0 的 99 mm 通过、100 mm 拒绝，3.1 的 79 mm 通过、80 mm 拒绝。manifest 使用官方结构，根摘要收据存于产物目录外，load 重新核验内容，VerifiedLoader 从已核验缓冲区 compile 普通 Python 源码，就绪探测在受保护的子进程生命周期内完成。
- E2 只覆盖 CLI-1。未来独立正式任务与探测是否同处受保护生命周期尚未解决。子进程不提供 OS 沙箱保证；根摘要不具备数字签名的来源认证能力。正式 infer 尚未实现，完整 O2 产品尚未验收。

## 冻结、差异与下一次核对

V1.2、A1、A2-1、A2-1.1 及 B001 的既定范围受保护。A2-1 的两项未验证条件继续保留。A2-2A 仅为设计有条件通过；CLI-1 的条件仅适用于已审查范围。冻结模块变更须专项授权。

| 来源差异 | 当前采用的口径 |
|---|---|
| README、旧交接只列健康页或称业务和 CLI 未实现 | 采用当前源码的人工审核和 CLI-1 范围。 |
| 旧交接称 Snapshot 四项未修订 | 源码和测试已更新。历史 14 项摘要中 12 项相同，两项变化为契约及测试；最终签认未知。 |
| B001 本地说明待审，M0 未见冻结凭证；CLI-1 说明按冻结依赖使用 | M1 新增 E1 补足决策来源，保留 M0 原结论及本地证据缺口。 |
| M0 查不到 CLI-1 通过数；M1 新增 E2 | 记录外部历史专项结果；当前整库结果未知。 |
| B001 旧说明尚无 manifest | CLI-1 构建侧已经实现，人工审核执行侧仍用开发版本。 |
| A1 保留清单六项中三项已变化 | main.py、前端 main.jsx 与 style.css 的历史变更授权未知，见 M0 第八节。 |

下次在相应授权下核对最新工单及白名单、E1/E2 原件和适用版本、Snapshot 最终签认、人工链路与整库测试记录、CLI 实际可执行范围及产物绑定。代码或证据版本变化应重新核实受影响的验收项。跨环境运行、前端完整闭环与提交包仍待验证；本次管理文档交付不触发重测或复验。
