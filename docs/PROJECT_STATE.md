# RulePilot 项目状态

## 2026-12-05 多材料载体核验

R007 试点修正已知本体铭牌误拒。两款新商品的独立原图对照，原视觉试点与候选均为 4/4；人为将本体读数标成包装时，两者均误拒 2 单。尚缺该纠错机制跨版式的独立收益。[配对验证与压力测试](CARRIER_19.md)

## 2026-12-05 视觉证据定位与跨材料检查

6 个独立新整单的视觉试点联合正确 6/6，默认审核为 2/6。冻结 OCR 定位在有整行参考框的 7 张图上仍为 0/7。揭晓后裁区实验在其中两张图恢复定位。已复现产品铭牌误归为包装、申报改为真实包装型号仍遭拒的反例。扩大自动审核前，优先核实多材料字段归属。[字段定位评估](VISION_LOC_18.md)

## 2026-12-05 视觉模型证据试点

同一批 8 张新图，默认 CLI 联合正确 3/8，真实视觉提取加本机规则裁决为 7/8。按 R047 原文修正了试点过严的首页限定，两个额外的全新 R047 案例均正确。首次 8 张的整行定位仅 2 个框达到诊断 IoU 0.5。已达到扩大评测的条件，默认业务版本仍为 `b4fa389`。[试点分项与限制](VISION_PILOT_17.md)

## 2026-12-05 整单泛化与完整产物

已完成 62 条目基线构建、60 行根内台账和带迭代报告的候选构建。主控用双版 B001 配置独立生成根 `102e4797cc03996014c65327e00f9dbc3cb85f95b65670f69d0181056d7ea205`。本机独立登记的无变化候选通过小规模保护门槛，选用候选和回滚后各实际推理一次，轨迹均指向所选根。[登记及回滚收据](../runtime/release-main-15/gate/verification.json)

独立合成的十类新材料共 30 单，冻结实现联合正确 1 单，29 单转人工。已有公开集表现不能支撑跨版式自动审核率的判断。当前工程重点为物体、页面与字段的证据绑定。[十类整单评估](WHOLE_CASE_BLIND_15.md)

R007 增强候选在另一批 15 单独立确认中与基线同为 4/15，11 个确定案例仍全部转人工，未合入业务版本。本机从交付源码重建相同的 62 条目根；331 项既有业务回放一致，其中公开审核 63/64、公开标注 3/3。完整可校验交付包对应本机提交 `b4fa389`。[交付清单](../runtime/release-main-15/delivery/delivery.json) · [独立确认明细](WHOLE_CASE_BLIND_15.md#r007-第二批独立确认)

本文件是当前状态的唯一汇总入口。当前协作状态更新于 2026-12-05。历史快照保留当时的信息边界，见 [M0 原报告](M0_STATE_RECOVERY_2026-12-04.md)。

## 当前协作状态 · 2026-12-05

| 范围 | 本轮实测 | 剩余工作 |
|---|---|---|
| 规则执行 | 全部 60 条进阶规则及 B001 两版已同包构建。F10 专项 63/63，独立复测 14/14；公开审核 63/64，标注 3/3。[F10 整包验收](work-orders/F10-MAIN-INTEGRATION-08.md) | F03 历史图片联合复测从 152/173 提升至 172/173，20 项过度不确定得到纠正。保留的 1 项为 R018，名称行远端实心点的性质无法确认。[F03 质量复验](work-orders/F03-MAIN-QUALITY-09.md) |
| 审核及标注 | 62 条目整包与 F09 的公开输出一致。[F10 整包验收](work-orders/F10-MAIN-INTEGRATION-08.md) | R060 示例 59 缺少允许位置完整性证据，保留不确定。[复核](../runtime/r060-review-09/HANDOFF.md) |
| 批次工作台 | 同一轮实际重启 Chrome、前端和后端后，60 条规则、真实已完成任务、基线版本指针及插件选择全部恢复。[重启记录](work-orders/F07-RESTART-05.md) | 本轮为本机隔离演练，跨机及组织方现场验收待完成。 |
| 干净部署 | 本轮离线清单在本机新目录完成五类 CLI 的 B001 抽样。[本轮收据](../runtime/f10-main-integration-08/bootstrap/evidence/verification.json) | 跨机及组织方现场验收待完成。 |
| 版本选择 | 发布工作台持久保存同一基线与候选的选择。本机用 2 项自造反馈、64 项公开回归登记候选。切换后新进程 infer 与 annotate 均绑定候选根；回滚后两种入口均恢复基线根。[发布与回滚实测](../runtime/round-one-workbench/version-selection.json) | 公开回归替代了本机演练中的保护样本，组织方的 16 项反馈和 64 项保护另行运行。 |

### 构建性能与评估插件

62 条目整包与 F03 已验收版本在 331 项回放中的业务输出一致，涵盖 173 项 F03、77 项 F10、14 项 R060、64 项公开审核和 3 项公开标注。本机干净目录的五类命令抽验通过。同一台 Windows 机器的隔离对照中，62 条目构建耗时从 233.64 秒降到 76.54 秒，每种条件各运行一次。文件读取按已锁句柄的实际长度分配缓冲，仍核查长度、摘要与文件身份。[整包回归](../runtime/build-perf-main-11/verification.json) · [性能与失效对照](../runtime/build-perf-11/HANDOFF.md)

评估插件的 16 项功能及 4 项结构要求均有本机验证，主控核对了 65 处证据引用的文件摘要。[逐项证据](../runtime/eval-accept-12/acceptance.json)

## 历史截面 · 第一轮集成前

| 范围 | 已取得的证据 | 待完成或待决定 |
|---|---|---|
| 正式 CLI | build、infer、annotate、iterate、evaluate 均有实现；iterate 新增四参数反馈处理、正式可加载候选和收据选择回滚。quality、evidence 插件有本机专项记录。 | 候选的持久化产品激活、组织方保护集门槛及跨机验收待完成。 |
| 规则执行 | B001 两版可运行。60 条进阶规则中，20 条已有登记、单独构建、显式加载和图片推理记录。 | 其余 40 条未进入活动执行表。R013、R015、R016、R017 有隔离候选，合入待批。 |
| 公开样例 | 同一源码的 22 版本基线和反馈候选分别完成 64 项公开审核。联合正确从 56/64 提至 58/64，B001 两版各 7/10→8/10，进阶维持 42/44。缺失、错误和无效均为 0，标注保持 1/3。见[本轮验收](work-orders/ITERATE-DESIGN-DRAFT.md)与[原基线](PUBLIC_QUALITY_BASELINE_2026-12-05.md)。 | B001 的 4 个载体错例已完成原图与正反例复核，暂保留不确定，待澄清模拟包装正面字段框的含义（见执行日志 B001-CARRIER-RECHECK-01）。R005 和 R060 各 1 项待解决。正式赛成绩未知。 |
| 工作台 | 源码包含任务列表和结果、规则导入、B001 3.0 单项构建、插件批次、结果比较和证据查看。 | 其他规则的网页构建及跨机整体验收尚无通过记录。 |
| 发布 | 容量专项已对 22 个登记组合逐项显式加载；当时容量改动前后的公开业务输出一致。本轮 22 组合基线有 178 个文件，含反馈报告的候选有 179 个文件。见[发布核验](work-orders/BUILD-CAPACITY-REVIEW.md)和[成绩单](PUBLIC_QUALITY_BASELINE_2026-12-05.md)。 | 62 组合上限仅有结构测试，40 条进阶规则仍待实现或集成。当前整库回归、跨机验收和 F03 合入仍待完成。 |

本次 Git 交接从暂存区导出干净副本，验证了 B001 3.0 离线启动和 R010 evidence 专项。前端 275 项在本机现有依赖下通过。命令范围及收据见[交接验证记录](EXECUTION_LOG.md#github-协作交接验证)。

逐规则依据见[覆盖台账](RULE_COVERAGE.md)，决策范围见[构建容量评审](work-orders/BUILD-CAPACITY-REVIEW.md)和 [F03 集成评审](work-orders/F03-INTEGRATION-REVIEW.md)。架构、A1、A2-1、A2-1.1、B001 的冻结范围继续有效。下文保留各历史工单当时的状态及证据，历史收据与对应版本绑定。

## 历史工单记录 · 项目、环境与当时授权

RulePilot 参加 SHEIN AI Innovation Challenge O2（AI Product Auditor）。目标是按 O2 协议 v1.3.1 从商品材料提取可追溯事实，由版本化确定性规则给出审核结论，并支持标注、迭代和评估。负责人交接的比赛截止日期为 2026-12-09（CHAT_HANDOVER）。

项目根目录为 `C:\Users\lenovo\Desktop\RulePilot\`。Windows 11，项目解释器 `.venv\Scripts\python.exe`（Python 3.12.14），FastAPI + Uvicorn、React + Vite、SQLite。官方包 `C:\Users\lenovo\Desktop\O2_AI商品审核官_资料包` 始终只读。环境版本依据历史交接，本次未重新探测全部版本。

已具备 B001 人工事实审核后端、前端任务创建和 CLI-1 构建加载。M1-PROJECT-CONTROL 的授权仅限六份管理文档及必要父目录，交付后待独立审查。12 月 1 日冲刺草案缺少生效确认，不按日历认定 D3。

B001-EVIDENCE-02 已完成本机离线专项。冻结 B001 通过正式 infer 对两份未作废材料执行了跨材料编号比对。CLI-2 首跑证据见 [9]，E02 证据见 [10]。

B001-EVIDENCE-03 已在本机从同一对公开 90 mm PNG 复现版本分歧。3.0 通过，3.1 因尺寸拒绝。新旧任务除版本外相同，两次轨迹中的 facts 相同。公开 20 行均通过原任务及清单版本校验，4 行的标签与首要理由变化。图片、证据区域、失败样例和新收据见 [11]。

ANNOTATE-B001-01 已在本机从官方标注样例的三项目标一次生成并封存八字段 JSONL。两项完整行和一个遮挡区已逐图核对；同产物独立 infer 的三项整单标签和原因与标注轨迹一致。见 [12]。

B001-CARRIER-04 已完成本机专项。两种有独立色块边界且标签位于包装内的自造图由不确定变为通过。四张公开包装页仍缺可证实的包装边界。公开两版 Q 各为 0.69，标注联合通过 1/3，与冻结基线相同。当前建议保留候选，尚无推广至常规实拍的验证。见 [C04]。

## 证据口径

| 标记 | 适用证据 |
|---|---|
| LOCAL_SOURCE | 本地源码、测试文件、设计或决策文档；测试文件只证明存在用例。 |
| LOCAL_TEST_RECORD | 本地文档中保存的历史执行记录或结果转述，作用域限于当时版本。 |
| EXTERNAL_ACCEPTANCE_RECORD | 负责人提供的历史独立验收及 ChatGPT 审查结论；本地未找到完整原件。 |
| CHAT_HANDOVER | 负责人在 M1 中提供的项目交接基线。 |
| CURRENT_INSPECTION | M0 对实际源码、测试、文件存在性和指定摘要的只读核实。 |
| UNKNOWN | 证据不足，当前无法确认。 |

## 历史工单记录 · 模块状态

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
| CLI-1 | B001 双版本 build、load、就绪探测 | 有 | 外部专项 49 通过、0 失败、0 跳过、退出 0 | 是，外部记录 | 有条件通过 | 未知 | 本轮新增真实任务生命周期及本地启动器收据选择，见 [9]；E2 范围止于 CLI-1 |
| B001 infer | 三参数命令、独立核验子进程内真实判定、只读输入、单行输出及独立轨迹 | 有 | 首单及第二任务目录各退出 0；公开 3.0、3.1 各完成 10，错误/缺失/无效各 0 | 未进行 | 本机专项，未独立验收 | 未冻结 | 依赖 Windows 和 A1 登记的官方资料绝对路径 [9] |
| B001 annotate | 官方 input、targets、artifacts、out；型号与材料编号完整文本行 | 有 | 自造 PNG 的四目标 IoU 为 0.997 至 1.000，错行反例为 0；公开三行完成并回查 | 未进行 | 本机专项 | 未冻结 | 公开目标未对参考框计分；清晰单记录、可定位遮挡版面 [12] |
| iterate / evaluate | 占位返回 2 | 有占位拒绝测试 | 正式功能不适用 | 不适用 | 不适用 | 不适用 | 尚待实施 |
| 真实材料提取 | 整页及局部 OCR、编号字形、独立作废检查；以包装框、标签框及可见连接区判定载体 | 有 | 五种新版面、同图换版、旧六组原图及公开两版各 10 行经正式 infer | 未进行 | 已本机专项验证 | 未冻结 | 清晰单记录平面图；遮挡、无独立包装框及未解释墨迹均保留不确定性 [10,11] |
| R001—R060、双插件 | 尚未实现 | 完整功能测试未知 | 未知 | 不适用 | 不适用 | 不适用 | 未纳入本工单 |

### 本地及交接证据索引

1. LOCAL_SOURCE：[11 月 30 日交接](PROJECT_HANDOFF_2026-11-30.md)，含架构批准、历史验收、冻结范围和 14 项摘要。
2. LOCAL_SOURCE / LOCAL_TEST_RECORD：[A1 验收记录](A1协议基础建设验收记录.md)、`backend/app/protocol/`、`tests/test_protocol_a1.py`。
3. LOCAL_SOURCE / LOCAL_TEST_RECORD：[A2-1 记录](A2-1路径安全设计与验收记录.md)、`backend/app/security/path_policy.py`、`tests/test_path_policy{,_identity}.py`。当时全量 123 通过、2 跳过、44 子测试通过，退出 0。
4. CURRENT_INSPECTION / LOCAL_SOURCE：`backend/app/security/snapshot_contracts.py` 和 `tests/test_snapshot_contracts.py` 均可定位状态/验证结果配对、单文件预算不超过总预算、已释放租约拒收结果、DEVICE 与 NORMAL 属性约束。LOCAL_TEST_RECORD：246 来自旧交接，374 来自[冲刺草案](SPRINT_8D_PLAN_2026-12-01.md)，未见新版原始输出或最终签认。
5. LOCAL_SOURCE / LOCAL_TEST_RECORD：[B001 交付说明](B001_IMPLEMENTATION.md)、`backend/app/rules/b001.py` 的 evaluate_b001、`tests/test_b001.py`。规则对同号证明不同日期文本涉及非法日期或倒置区间的未决情形返回 rule_clarification_required、label=null。维持冻结。
6. CURRENT_INSPECTION / LOCAL_SOURCE：`backend/app/api/audits.py`、`backend/app/audit/{extractors,service,storage}.py`、`tests/test_audit_api.py`；`frontend/src/components/`、`frontend/tests/`。ManualFactExtractor 校验人工 facts，人工服务绑定 dev-b001-manual-no-build-v1。浏览器端到端结果未知。
7. CHAT_HANDOVER：CLI-0 选定独立 app.cli / argparse 五命令，CLI 不经 HTTP 回调自身、不连正式 SQLite；公共 B001 判定与视觉/材料提取分离。正式预测、内部报告、轨迹分别保存；插件需隔离异常和超时；annotate 依据目标观察记录，不能机械转换 Finding。
8. LOCAL_SOURCE：[CLI-1 说明](CLI1_IMPLEMENTATION.md)、`backend/app/cli/{__main__,build,runtime}.py`、`tests/test_cli_build.py`。官方五命令为 build、infer、annotate、iterate、evaluate；load 是本地验证入口。

9. LOCAL_TEST_RECORD：[CLI-2 执行日志](EXECUTION_LOG.md)、[本机逐行复核结果](../runtime/cli2-first-run/verification.json)、[单行预测](../runtime/cli2-first-run/first/outputs/predictions.jsonl)。运行证据在本机 Git 忽略目录。首单结果为 completed / ambiguous / applicable。未读取参考答案，语义正确率未知。

10. LOCAL_TEST_RECORD：B001-EVIDENCE-02 的[六组图片对照](../runtime/b001-evidence-02/accepted/controls/verification.json)、[公开逐项差异](../runtime/b001-evidence-02/accepted/comparison.json)和[新收据](../runtime/b001-evidence-02/accepted/trust/build.json)。20 单元中 10 项标签或首要理由变化，其中 6 项标签变化。公开首单的包号 QLAB-753826、证号 QLAB-753827，经原引擎返回 cross_material_number_mismatch。详见执行日志。

11. LOCAL_TEST_RECORD：B001-EVIDENCE-03 的[逐项变更和图片](../runtime/b001-evidence-03/accepted/comparison.md)、[材料、前后证据与轨迹索引](../runtime/b001-evidence-03/accepted/verification.json)、[独立保存的新收据](../runtime/b001-evidence-03/accepted/trust/build.json)。旧六组中两项因仅有文字提示转为载体未知。新 150 mm 对照使用相同文字，框内通过，框外载体未知。

12. LOCAL_TEST_RECORD：ANNOTATE-B001-01 的[公开原始输出](../runtime/annotate-b001-01/public/out/annotations.jsonl)、[封存摘要及命令](../runtime/annotate-b001-01/public/out/public-seal.json)、[字段、标签来源、源图、IoU 与失败复核](../runtime/annotate-b001-01/verification.json)及[构建收据](../runtime/annotate-b001-01/release/trust/build.json)。同次任务的标注状态按指定页字段计算，标签取同一次完整 B001 审核；写出时复用 A1 并补验目标页、类型、状态和坐标。

- [C04] LOCAL_TEST_RECORD：[五个新图片对照及旧图回归](../runtime/b001-carrier-04/controls.json)、[新构建外部收据](../runtime/b001-carrier-04/release/trust/build.json)、[20 行审核和三行标注的封存摘要](../runtime/b001-carrier-04/prediction-seal.json)、[两次成绩单逐项比较](../runtime/b001-carrier-04/comparison.json)。

### 外部验收证据清单

- **E1 / EXTERNAL_ACCEPTANCE_RECORD**：负责人在 M1 转述此前 ChatGPT 对话中的正式审查，确认 B001 规则引擎已冻结。本地交付说明仍写待主控审查，项目内缺统一最终冻结原件。冻结约束有效。
- **E2 / EXTERNAL_ACCEPTANCE_RECORD**：负责人提供的最新独立验收报告及 ChatGPT 审查给 CLI-1 有条件通过，专项结果见表。历史正式产物根 SHA256 为 `3e367638d302ecf9fad9d3aa9786eeed83aa2a6a0053a8333a1c6d8a9eb904d2`。本次未重算、未加载该产物；本地未找到完整验收原件。
- E2 确认双版本独立注册。固定附签场景下，3.0 的 99 mm 通过、100 mm 拒绝，3.1 的 79 mm 通过、80 mm 拒绝。manifest 使用官方结构，根摘要收据存于产物目录外，load 重新核验内容，VerifiedLoader 从已核验缓冲区 compile 普通 Python 源码，就绪探测在受保护的子进程生命周期内完成。
- E2 只覆盖 CLI-1。CLI-2 的本地运行记录见 [9]。子进程不提供 OS 沙箱保证；根摘要不具备数字签名的来源认证能力。该历史验收时正式 infer 尚未实现。完整 O2 产品尚未验收。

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
