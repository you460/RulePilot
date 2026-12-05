# ITERATE-DESIGN-01 · 四参数迭代的最小实施工单
## 本机实施与验证 · 2026-12-05

五命令中的 `iterate` 已实现。正式入口接受 base、feedback、input、out 四个参数，从已签发的外部收据核对反馈父根，并复用正式推理观察修复材料。每条反馈保存提议、来源、裁决、依据以及可取得的规则引用与材料页。候选报告放入产物根并参与完整目录摘要；独立收据目录保存相应配置。调用方式和切回基线的命令见[运行说明](../../README.md)。

本次验证使用同一份新源码和 22 个登记组合。默认模式保持原有材料提取；候选仅对经复核的 B001 版本启用单记录包装标签复读。在可辨识的闭合标签框中，编号须经两次读取一致，框中余区须能排除其他印迹；要有足够空间判断另一个字段是否缺失。范围不完整、遮挡、作废、型号可见及仅有贴标文字而没有实物边界的场景均设有独立对照。

- 同一张自造包装图及配套证明，在 B001 两个版本各形成一个修复任务。两项复核建议在同一材料上使 `ambiguous/void_state_unknown` 变为 `reject/model_absent`。一条放宽尺寸的提议被拒绝，一条未具体说明字段的建议保留待澄清。[逐项裁决](../../runtime/iterate-b001-verified-mx9w7qrq/candidate/iteration_report.json)
- 同一父根、反馈、修复输入在两个新目录各自运行一次。两个候选的 179 个文件摘要逐一相同。只改变 B001 3.0 与 3.1 的条目身份，其他 20 个条目的摘要全部复用。[复跑核对](../../runtime/iterate-b001-verified-mx9w7qrq/determinism.json)
- 使用同一版源码仍可产生 no_change 候选，并以原收据重新加载原产物。已测拒绝错父根、重复反馈标识、不合法的反馈结构、占用输出路径和被改动的候选报告。[专项测试](../../runtime/iterate-b001-verified-mx9w7qrq/iterate-tests.xml)

首版采纳限于明确、可验证的 B001 型号缺失与作废状态复核。活动版本由调用方选取产物与对应收据。当前实际候选为 22 组合、179 文件；62 组合的普通构建结构已占满 498 文件额度，另含报告的满额候选仍需单独评审。后续产品侧持久化激活与回滚、组织方保护集与隐藏集验收仍待完成。

### 公开集与回滚

| 项目 | 本次重建基线 | 反馈候选 |
|---|---:|---:|
| 公开审核联合正确 | 56/64（87.50%） | 58/64（90.625%） |
| 公开微平均 Q | 0.866346 | 0.899760 |
| B001 3.0、3.1 | 各 7/10 | 各 8/10 |
| 进阶公开单元 | 42/44 | 42/44 |
| 公开标注联合通过 | 1/3 | 1/3 |
| 缺失、执行错误、无效 | 均为 0 | 均为 0 |

两条新增联合正确均为 B001 包装应拒案例，从作废状态未知改为有证据支持的型号缺失。基线与前一轮 64 项公开预测业务字段一致。当前剩余 6 个联合错例中，4 个来自 B001 标签载体，R005、R060 各 1 个。3 条标注内容均一致。五个边界场景各跑两个 B001 版本，合计 10 条对照的标签、适用性、理由及证据保持一致。

从候选切回基线产物及其外部收据后，两个修复任务的业务输出、条目版本及整包根均恢复。当前仅完成本机命令行选择与回滚。公开开发集成绩仅用于开发复核。[运行输出封存](../../runtime/iterate-b001-verified-mx9w7qrq/comparison-seal.json) · [逐规则计分及回滚复核](../../runtime/iterate-b001-verified-mx9w7qrq/scores.json) · [基线收据](../../runtime/iterate-b001-verified-mx9w7qrq/trust/build.json)

## 原设计与历史审批状态

**DRAFT / PENDING_APPROVAL**　｜　只读调查，2026-12-05　｜　实施、候选发布及激活均待授权。

**结论**　先在同一份含 iterate 的发布快照里构建双方可执行的 baseline，再冻结根收据。现有 B001 已能按规则和图像处理附签及标签，但构建配置没有可以按反馈切换的执行策略。只生成报告可交付可复跑的 no_change；要交付 changed，须先验收一个受限策略在正式 infer 子进程中的真实行为差异。

## 核对依据

- 官方入口为 `iterate --base BUILD_DIR --feedback FEEDBACK_JSON --input REPAIR_JSONL --out CANDIDATE_DIR`。反馈包版本 1.3.1，四个必填字段为 schema_version、feedback_id、base_artifact_sha256、items。每项必含 packet_id、audit_unit_id、teacher_proposal、teacher_source。包和单项拒绝额外属性；items 可空，schema 本身没有去重或外键约束。建议可能错误。依据为官方包 `02_协议与评分/{迭代反馈协议.md,feedback.schema.json,产物目录哈希规范.md,验收项目与评分细则.md}` 的 B-ITER-01～04，以及 `04_最小对接样例/app.py::iterate`。报告名与字段是协议推荐，样例把报告放在 out 根内。
- 工作区 HEAD 为 `cdef581`，含未提交 CLI、执行器、测试、产品和文档。依据是当前文件字节。PROJECT_STATE 的 iterate/evaluate 共用占位行已落后；`backend/app/cli/__main__.py::main` 已分派 evaluate，iterate 仍以 REMAINDER 接参并返回 2；`tests/test_cli_build.py::test_iterate_not_implemented` 还锁定旧行为。
- 已独立只读复算 `runtime/annotate-b001-01/release/build`，使用 `backend/app/cli/official.py::HASH_PATH` 对应的官方脚本（脚本字节摘要与 PINS 一致）。完整根为 `f9d33885f710d3fac07bf71b315ceb23dd112422b4e5290dc6135256549bacae`，等于外部 `release/trust/build.json` 的 root_sha256。两条 B001 3.0/3.1 的 entry.sha256 均与其子树独立复算相同；公开 config 位于同一 trust 目录。旧 runtime.json 所记 __main__.py、runtime.py、b001_extract.py 三项均与当前源码摘要不同。此次未运行该旧构建，也未读取预测评分。此封存目录只作审计样本。
- 官方根哈希包含 manifest、隐藏普通文件和原始字节；按相对路径及官方规范序列化文件摘要字典，最后再次 SHA-256。清单项只覆盖指定子树。使用固定官方工具；拒绝链接、特殊文件和超限文件，并保留 RulePilot 现有更严格限制。

## 一次调用的数据流（设计）

1. **入口与只读范围。** 四项必填，拒绝未知项。反馈单个严格 JSON，复用 `protocol.validation.validate_schema("feedback", …)`；repair 用 `cli.infer.tasks_from` 逐行校验并拒绝重复审核单元。预检输出必须全新，base、输入、外部信任目录、官方目录和输出树不得重叠或互为祖先；复用 safe_path、DirectoryLocks、locked_file 及 PathPolicy 的材料白名单，拒绝重解析点和逃逸。任务材料只按 repair 所在目录解析。保留反馈、repair、实际使用图片的原始字节摘要，持有锁或使用逐字节校验的独立只读快照直到结束；发现中途变动则整次失败。所有工作文件均在独立临时目录。
2. **校验起点。** 启动方在 base 外按既有 RULEPILOT_BUILD_RECEIPT 选择受控收据和同目录 config.json。先核收据状态，再要求外部根、feedback.base_artifact_sha256、官方工具计算的完整 base 根三者相同。随后调用 `build.run_verified_build`，验证 entry、官方原文、完整文件集、运行时及 readiness。记录完整父根及各条目版本。外部收据是本项目的信任前提，赛事未规定该环境变量。缺失或错配不得用本次扫描值补签。旧产物要用当时封存的匹配运行环境复查；切换源码后不能用新收据冒充旧基线。
3. **逐包裁决。** 以 packet_id 标识建议、audit_unit_id 关联 repair 行，再按该行规则 ID/版本定位已核验 record、总则、补充口径。重复 packet_id 为不可审计的结构冲突，整包失败；同一单元多条不同建议分别留痕。建议无匹配任务或缺少可辨识材料时逐条 defer，说明缺项；读取故障另记运行错误，不能宣称完成证据核对。先在 base 下执行 repair 取得事实、材料 ID、页码、框及读数，引用原文位置与字节摘要。教师文本只作待检查的主张，首版限定到已登记的有限建议类型；自由文本解析不唯一、建议间冲突或超出实现能力，留待澄清。禁止执行包内代码、键入任意配置、按样本 ID 覆盖结果。
4. **决定与归因。** accept 要求对应版本原文、独立材料观察、可复现的基线缺口、预授权策略和验证通过的实际变化全部具备；reject 用可定位的条文或图像证据说明矛盾（如建议跳过该版本附签尺寸限制）。已满足且无需变更时记录原行为、证据和不采纳理由。支持不足、分歧未解或不能安全实施时 defer。对每项保存来源、原建议、任务与规则版本、decision、reason、rule_citations、证据和涉及的策略差异；相同改动可被多个 packet 引用，用一个差异 ID 归因。整包 action 根据最终生效的策略差异确定；空包可生成空 decisions 的 no_change。候选验证失败则报告运行失败，不留下可用收据。
5. **候选与报告。** 建议沿用样例根布局：out 直接含 artifact_manifest.json、engine、build_info.json 和 iteration_report.json。报告记录父根、反馈标识与输入摘要、按输入顺序的 decisions、规则及策略前后摘要和证据差异。无时间戳、随机 ID、绝对路径进入确定性内容。策略/证据清单用稳定顺序；报告不嵌自己的候选根摘要。报告写好后以官方工具对全根计算摘要。可信启动方将最终核验的根、父根、逐条目版本、对应 config 及发布映射写到 **out 之外**；先暂存并完整复验，重命名发布至新 out，最后登记收据。中断时未登记目录不能作为活动版本，重跑使用另一新目录。不覆盖旧 out。
6. **正式加载。** `build._plan/_manifest/_check_files` 目前逐字节重建预期文件集，额外报告或手改 policy 都会失败。给候选格式增加一个精确的报告槽位，校验结构、父根和外部可信发布记录的报告摘要，继续逐项验证其余字节；禁止笼统忽略 JSON。普通 baseline 继续用原格式。no_change 使用同一 engine 及条目版本；changed 按受影响条目将枚举策略纳入 identity、执行描述和配置摘要。由可信 config 独立重建预期策略，将经核验的每规则版本策略从 `run_verified_build → runtime.verify_runtime/probe → infer.execute_tasks → extract` 传入。子进程从核验缓冲区导入实现，在持锁生命周期内调用冻结 evaluate_b001；任务、预测和轨迹绑定 manifest 的 artifact_version。annotate 沿用 verified_batch，不能另取默认策略。正式 infer 参数不变，启动方选候选的外部收据。候选产物始终是未激活版本。
7. **复跑与选择。** 同一发布、base 收据、反馈、repair 和材料，用另一个空目录重复运行，比较所有文件、决定和条目摘要；运行时间、临时路径等诊断置于产物外。若离线 OCR 重读造成不一致，记录差异，暂缓发布。保留 base 全套只读字节、收据、匹配解释器/依赖/源码，用原收据切回并验证原版本。正式激活需要另一独立授权及外部选择结果。

## 一例有实现依据、仍需图片证明的 changed

B001 的外包装标签可由包装几何和标签字段共同支持。`backend/app/cli/b001_extract.py::extract` 目前仅在 surface_boundary 存在时调用 reread_surface_coordinates，并重新 inspect_record。carrier_geometry 同时已有清晰独立包装轮廓路径。**可候选的有限变化**：若 repair 实际出现独立轮廓内标签的 OCR 型号行坐标偏移，允许该版策略对“独立轮廓且标签完全在内”的页也尝试已有二倍尺度复读。要求局部裁切佐证、唯一行匹配、归一化后包装框/标签框及空间关系前后一致；不能把两次均缺失的 surface_boundary 当相等证明。无一致结果保留原观察。可依次记录原图摘要、原行框、局部及复读文本、两种观察的事实和判定。规则引用须落到该任务版本对包装载体和型号的实际要求。

这是假设性 repair 情形。目前已有二读与几何机制，尚无登记的策略开关，也未证实某张 repair 图片能由此纠正。先用自造正例与文字相同但框外、遮挡、重复行等反例跑正式 infer；只有取得对修复建议有意义的事实/预测变化，才能在相应包中 accept。若无可证缺口则 defer。禁止关闭现有已验收能力来人为制造薄弱 baseline。保留附签连接、作废、冻结阈值和引擎。_config 当前仅允许 general、supplement、build_label，前两项须等于官方原文；改 build_label、SOP 文案或报告字节均不足以证明 changed。

## 可独立批准的实施单与验收

| 工单 | 最小改动与前置 | 独立验收证据 |
|---|---|---|
| ITERATE-BASE-01 | 先与进阶窗口固定同一发布快照。修改 cli/__main__.py 的分派、增加 cli/iterate.py；复用 protocol.validation、official.hash_tool、build/runtime 文件防护。将影响执行/验证的新模块列入 runtime.PROJECT_FILES。更新旧占位专项预期，保留参数错误测试。 | 用自造包核对四参数；错父根、伪收据、重复 ID、错路径、过期运行时、输入变动和已存在 out 全部不能发布；原 base、反馈和材料摘要不变。 |
| ITERATE-NOCHANGE-01 | 增加候选报告的严格加载及外部收据发行；逐包决定和证据先覆盖拒绝、待澄清。与上单一起可交付首个可用命令。 | 新目录两次结果逐字节一致；相同 engine 子树、同条目版本及相同正式推理业务字段。样例布局多了报告，候选全根应不同。篡改报告、混用收据须失败。保留逐项原文和证据；过程验收与效果评分分开。 |
| ITERATE-CHANGE-01 | 先批准一个有依据的限定策略，在同一预发布二进制/源码中同时具备默认和候选配置，默认维持既有行为；修改 build.py 的配置/identity、runtime.py 的验证传参、infer.py 和 b001_extract.py 提取边界，新增专项，冻结规则保持原样。须在组织方冻结 baseline **之前**部署这些能力，否则留待下一轮发布。 | 正式 build/load/infer 跑同图同版本 baseline 与 candidate，核对受影响条目新版本、真实观察和归因差异，其他条目字节/版本保持一致；框外、遮挡等不得误放，附签双版本、作废及 annotate 回归。检查无新增 error/invalid/missing；候选收据不能加载父根，反之亦然。去掉策略传递应使差异测试失败。 |
| ITERATE-SELECT-01（后续单） | 组织方冻结 candidate 后独立对比，产品侧另行实现可信活动版本映射与回滚。 | baseline/candidate × 反馈集/保护集四份输出完整合法；保护集无新增联合错误、反馈集准确率不降、无新增 error/invalid/missing 方可激活，否则保持 baseline。infer 和 annotate 选择同一活动收据；回滚后复验原根和依赖。 |

`runtime.PROJECT_FILES` 包含 __main__.py、build.py、runtime.py、infer.py、材料提取器及规则等；`capture_runtime/VerifiedFinder/probe` 绑定源码和依赖。改变分派也会改变新基线身份。比较两方时应先一次性冻结含两种策略的完整发布，再变更经允许的配置；不能用两次不同代码发布作“策略差异”。旧快照不能复现时，应记录具体缺失，不对其签发新的起点收据。

本地可测四组**自造**输出、逐项判断、拒绝错误建议、负例与回滚流程。组织方持有保护集、真实准确率及最终选择权；迭代程序只接触 repair 可见资料，不能读取保护/正式标签、逐例评语或反复择优。no_change 的效果和 B-ITER-03 的质量条件均需真实评估。本工单不生成候选，未运行测试或推理。

## 负责人需决定

1. **冻结时点**：推荐与进阶窗口约定一个包含已审策略能力的发布快照后再建正式 baseline。若只批准 no_change，先交付命令与报告，在下一次授权冻结中验证 changed。
2. **候选报告位置与收据发行**：推荐 out 内保留官方样例报告，受控启动器在独立信任目录发行/选择外部收据，让正式 infer 直接接 out。若组织方启动环境不能保留或选择外部收据，须先约定按冻结根提供的可信映射；不能就地重算代替独立信任。
3. **首个采纳范围**：推荐仅批准上文独立包装轮廓复读策略的自造图片可行性验证。由负责人审阅规则引用与真实前后图证后，再授权该枚举进入发布；无合格样例则维持 no_change。暂不授权通用补丁、自由文本执行或活动指针修改。
