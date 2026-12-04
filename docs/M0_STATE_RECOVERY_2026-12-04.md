# RulePilot 状态恢复报告

**核查日期为 2026-12-04。当前源码已实现 B001 人工事实审核后端、前端任务创建和 CLI-1 双版本构建校验。当前获批的开发阶段、工单编号和下一项实施任务均无法从项目文件确认。**

## 1. 当前项目阶段

已在指定的 `C:\Users\lenovo\Desktop\RulePilot\` 核查。以下文件和目录均不存在：

| 指定核查项 | 结果 |
|---|---|
| `AGENTS.md` | 缺失 |
| `docs/PROJECT_STATE.md` | 缺失 |
| `docs/ROADMAP.md` | 缺失 |
| `docs/EXECUTION_LOG.md` | 缺失 |
| `docs/work-orders/` | 目录缺失，无法定位当前工单 |

现存资料能恢复各模块的进度。11 月 30 日交接文档记录了基础模块的验收决定，12 月 1 日冲刺方案注明须经负责人确认后生效，后续 B001 和 CLI-1 说明记录了更晚的实现。**不能仅凭今天是 12 月 4 日，就把项目登记为冲刺 D3。** [阶段交接文档](C:/Users/lenovo/Desktop/RulePilot/docs/PROJECT_HANDOFF_2026-11-30.md:10) · [冲刺方案](C:/Users/lenovo/Desktop/RulePilot/docs/SPRINT_8D_PLAN_2026-12-01.md:1)

## 2. 已完成且有证据的工作

本次没有运行测试。下表区分了**源码实现、历史测试记录和负责人验收记录**。现有材料不支持给出当前整库回归通过数。

| 模块 | 实现与验收状态 | 测试证据 |
|---|---|---|
| V1.2、A1 协议基础 | V1.2 架构有批准记录。A1 的严格 JSON/JSONL 读取、Schema 和语义校验入口存在，交接文档记载**已验收、冻结**。 | A1 初版记录 47 项通过。后续 A2-1 回归及 B001 联测记录中，A1 为 54 项。[A1 验收记录](C:/Users/lenovo/Desktop/RulePilot/docs/A1协议基础建设验收记录.md:54) |
| A2-1 路径策略、A2-1.1 身份接口 | 实现和专项测试均存在。交接文档记载 A2-1 **有条件验收、冻结**，A2-1.1 **已验收、冻结**。 | A2-1 专项记录为 68 通过、2 跳过，当时全量为 123 通过、2 跳过，另有 44 个子测试通过。A2-1.1 独立运行总数未知。[安全验收记录](C:/Users/lenovo/Desktop/RulePilot/docs/A2-1路径安全设计与验收记录.md) · [交接证据索引](C:/Users/lenovo/Desktop/RulePilot/docs/PROJECT_HANDOFF_2026-11-30.md:589) |
| A2-2B-0 Snapshot 数据契约 | 旧审查提出的四项修订均能在当前源码和测试中定位：状态与验证结果配对、单文件预算不超过总预算、已释放租约拒收结果、Windows `DEVICE` 与 `NORMAL` 属性约束。**修订已实现，最终冻结未知。** | 旧交接记载修订前 246 项通过。冲刺草案记载修订后专项 374 项通过；本次找到对应测试，未找到该轮独立运行输出或冻结签认。[契约源码](C:/Users/lenovo/Desktop/RulePilot/backend/app/security/snapshot_contracts.py:267) · [修订测试](C:/Users/lenovo/Desktop/RulePilot/tests/test_snapshot_contracts.py:523) |
| B001 3.0 / 3.1 | 确定性规则入口已实现，消费显式版本和人工事实。两个版本的包装最长边阈值分别为 100 mm 和 80 mm。交付说明写明**待主控审查**。 | 交付说明记载 B001 166 项与 A1 54 项合计 220 项通过，另有 42 个子测试通过，退出码 0。该记录只覆盖这两个测试文件。[规则入口](C:/Users/lenovo/Desktop/RulePilot/backend/app/rules/b001.py:416) · [B001 交付说明](C:/Users/lenovo/Desktop/RulePilot/docs/B001_IMPLEMENTATION.md) |
| 人工审核 API 与工作台 | 后端已接入任务创建、列表、详情、执行和结果查询，调用 B001，并用 SQLite 保存运行和报告。前端已接入人工事实表单及任务创建。 | 找到 API 幂等、并发、回滚及前端表单测试。当前版本的通过记录、浏览器端到端结果和正式验收未知。[审核路由](C:/Users/lenovo/Desktop/RulePilot/backend/app/api/audits.py) · [审核服务](C:/Users/lenovo/Desktop/RulePilot/backend/app/audit/service.py:123) · [前端表单](C:/Users/lenovo/Desktop/RulePilot/frontend/src/components/ManualAuditForm.jsx:80) |
| CLI-1 | `build` 支持 B001 两个版本；项目另有 `load`，使用外部保存的根摘要校验构建产物。两者都有实际实现。 | 找到真实构建子进程、版本选择、篡改拒绝和失败目录测试。实施说明将执行结果留在交付终端，未找到可核实的通过总数或最终验收记录。[CLI 入口](C:/Users/lenovo/Desktop/RulePilot/backend/app/cli/__main__.py) · [构建专项测试](C:/Users/lenovo/Desktop/RulePilot/tests/test_cli_build.py:260) |

## 3. 尚未完成的工作

- **比赛命令和规则覆盖。** `infer`、`annotate`、`iterate`、`evaluate` 虽已注册命令名，调用时均明确返回 `not_implemented_in_cli1`，退出码为 2。当前构建仅覆盖 B001，未找到 R001–R060 执行实现、视觉模型或 OCR 提取器、双插件评估及完整提交包验收证据。[CLI 分支](C:/Users/lenovo/Desktop/RulePilot/backend/app/cli/__main__.py:19) · [当前事实提取器](C:/Users/lenovo/Desktop/RulePilot/backend/app/audit/extractors.py)
- **前端审核闭环。** 页面能创建任务。任务列表尚未加载历史数据，详情页仅显示任务 ID，结果页尚未请求运行数据，也没有从页面发起审核的完整链路。后端已有相应接口。[列表页](C:/Users/lenovo/Desktop/RulePilot/frontend/src/components/AuditList.jsx) · [详情页](C:/Users/lenovo/Desktop/RulePilot/frontend/src/components/AuditWorkspace.jsx) · [结果页](C:/Users/lenovo/Desktop/RulePilot/frontend/src/components/AuditResult.jsx)
- **Snapshot 执行层。** A2-2A 主体安全设计有条件通过。纯数据契约已有代码，但未找到 SnapshotManager、WorkerRunner、HostImportManager 或 B-1 至 B-5 的完整运行实现。CLI-1 的产物校验也不足以认定 A2-2C/D 已完成。[阶段定义](C:/Users/lenovo/Desktop/RulePilot/docs/PROJECT_HANDOFF_2026-11-30.md:198) · [CLI-1 实施范围](C:/Users/lenovo/Desktop/RulePilot/docs/CLI1_IMPLEMENTATION.md:3)

## 4. 冻结模块与禁止修改范围

历史记录明确保护 **V1.2 架构基线，以及 A1、A2-1、A2-1.1 的源码、测试和原验收记录**。本次对交接文档列出的 14 项 SHA256 逐项复算，12 项一致。发生变化的是当时明确暂缓冻结的 `snapshot_contracts.py` 和对应测试；两者均能定位到后续修订。该核对只覆盖表内文件。[冻结范围](C:/Users/lenovo/Desktop/RulePilot/docs/PROJECT_HANDOFF_2026-11-30.md:420) · [摘要表](C:/Users/lenovo/Desktop/RulePilot/docs/PROJECT_HANDOFF_2026-11-30.md:560)

**Snapshot 修订版和 B001 的最终冻结状态均无法核实。** B001 交付说明保留主控审查，后来的 CLI-1 将 B001 当作冻结依赖使用。项目内未找到连接这两份记录的批准文件。本次只读授权覆盖整个项目，所有文件均禁止修改。

## 5. 当前未解决的技术问题

| 问题 | 已核实的边界 |
|---|---|
| B001 同号证明日期冲突 | 对不同日期文本中含非法日期或倒置区间的情形，规则解释仍待澄清。当前入口返回 `rule_clarification_required`、`label=null`。这一分支影响正式审核输出。[规则源码](C:/Users/lenovo/Desktop/RulePilot/backend/app/rules/b001.py:158) |
| 构建与真实审核的版本绑定 | 人工审核服务使用固定标识 `dev-b001-manual-no-build-v1`。CLI-1 能独立验证产物，但实际人工审核没有消费这份构建收据。正式推理尚缺加载、验证与执行贯通的生命周期。[人工服务版本](C:/Users/lenovo/Desktop/RulePilot/backend/app/audit/service.py:17) · [CLI-1 加载边界](C:/Users/lenovo/Desktop/RulePilot/docs/CLI1_IMPLEMENTATION.md:155) |
| Windows 路径安全 | 真实符号链接因 Windows 1314 权限错误跳过，其他 Reparse Point 标签缺少真实夹具。已有 Junction 结果只覆盖记录中的本机情形。[A2-1 验收记录](C:/Users/lenovo/Desktop/RulePilot/docs/A2-1路径安全设计与验收记录.md) |
| 标注校验与部署 | A1 记录中，标注 `value` 类型和目标页码一致性的补充检查仍暂停。CLI-1 还依赖固定官方根目录及 Windows/Python 环境，跨机部署未验证。[A1 暂停项](C:/Users/lenovo/Desktop/RulePilot/docs/A1协议基础建设验收记录.md:48) · [CLI-1 限制](C:/Users/lenovo/Desktop/RulePilot/docs/CLI1_IMPLEMENTATION.md) |

## 6. 下一项计划任务

**下一项已批准工单未知。** 可查的冲刺草案把“负责人确认方案、补 Snapshot 冻结记录”列为首项。四项代码修订已经存在，当前缺的是复审和冻结决定。草案另将 12 月 4 日排为 D3，计划交付规则引擎核心及 F10/F01/F02；其前置目标包括 62 条规则构建、正式 `infer` 和 B001 视觉验证，当前源码与记录不足以认定这些前置目标已完成。[冲刺排期与生效条件](C:/Users/lenovo/Desktop/RulePilot/docs/SPRINT_8D_PLAN_2026-12-01.md)

## 7. 本次已有授权范围

本次仅执行了本地只读检查，包括目录枚举、读取项目文档与相关源码和测试、比对已有文件摘要。**没有修改任何文件或官方 O2 资料包，没有运行测试、构建或服务，没有读取密钥、调用真实 API、外发材料或产生费用。**

## 8. 文档与源码冲突

| 记录 | 本次核查结果 |
|---|---|
| README 和 11 月 30 日交接仍描述为健康接口、状态页，业务审核和 CLI 尚未实现 | 当前已有 B001、人工审核 API、SQLite、前端创建表单及 CLI-1。后端 CORS 也已允许 `GET` 和 `POST`。这些旧描述已过时。[README](C:/Users/lenovo/Desktop/RulePilot/README.md:3) · [应用入口](C:/Users/lenovo/Desktop/RulePilot/backend/app/main.py) |
| 旧交接写 Snapshot 四项缺口“尚未修复” | 当前源码和测试已包含四项修订。旧结论已过时，后续正式验收仍缺记录。[旧交接](C:/Users/lenovo/Desktop/RulePilot/docs/PROJECT_HANDOFF_2026-11-30.md:13) · [修订测试](C:/Users/lenovo/Desktop/RulePilot/tests/test_snapshot_contracts.py:523) |
| B001 交付说明写 manifest 和真实产物绑定尚未实现 | 后续 CLI-1 已实现构建 manifest 与加载校验；人工审核仍使用开发版本标识。应分别记录构建侧和执行侧的进度。[构建实现](C:/Users/lenovo/Desktop/RulePilot/backend/app/cli/build.py:174) · [人工审核服务](C:/Users/lenovo/Desktop/RulePilot/backend/app/audit/service.py:17) |
| A1 历史保留清单记录了六个文件的摘要 | 本次复算三项一致，三项已变化：`backend/app/main.py`、`frontend/src/main.jsx`、`frontend/src/style.css`。该清单记录的是 A1 当时的状态；缺少后续执行日志，无法据此判断变更授权，也不能宣称这六项至今全部原样保留。[A1 保留清单](C:/Users/lenovo/Desktop/RulePilot/docs/a1-preserved-files.json) |

只读核查已结束，停在本报告，等待明确授权。
