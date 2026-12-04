# B001 3.0 / 3.1 确定性规则引擎：最终交付说明

更新日期：2026-12-02。状态：交付整理完成，等待主控审查；本文不宣布冻结。
本文替代旧版分轮说明，以当前代码及此前实际测试记录为准。本轮仅整理文档和补丁，没有重新运行测试。

## 1. 交付范围与基线声明

完整补丁包含五个文件：
- backend/app/rules/__init__.py
- backend/app/rules/b001_facts.py
- backend/app/rules/b001_normalization.py
- backend/app/rules/b001.py
- tests/test_b001.py

主控明确批准以上五个文件采用 /dev/null 新增文件基线。
这是本次交付补丁采用的明确基线假设，不是已经找到或验证了历史开发前快照。
B001_IMPLEMENTATION.patch 从当前五文件完整内容重新生成，不沿用第二轮增量，不包含本文或其他文档。
补丁描述源码交付，不是官方 artifact manifest，也不构成正式运行产物绑定。

## 2. 已实现入口与输入输出

入口为 app.rules.b001.evaluate_b001(task, facts, *, artifact_version, trace_id)，返回 AuditReport。
调用方需让 backend 位于 Python 导入路径。当前输入是人工或测试构造的事实 JSON，尚未接入视觉识别模型。
入口本身不打开商品图片、不调用模型；官方契约验证依赖冻结 A1 对固定官方文件的读取。

task 沿用官方任务结构，明确提供 rule_id=B001、rule_version=3.0/3.1、顶层 review_date 和 metadata。
版本不能从日期猜测；审核日期不使用系统当前日期。artifact_version、trace_id 由调用方明确提供。
facts 接受字典、严格 JSON 字符串或 UTF-8 bytes，字符串/bytes 解析复用 A1。

内部 B001Facts 包含：
- materials：source、access、content_kind、source_type、inspection；每个任务源页一项。
- labels：record_id、sources、field_sources、scope_complete、voided、model、material_number、
  carrier、printed_or_pasted、attachment、connection_visible、connection_source。
- certificates：record_id、sources、field_sources、scope_complete、voided、material_number、
  covered_models_status、covered_models、start_date、end_date。
- TextFact：status 为 value/absent/unreadable/unknown；只有 value 可以携带非空文本。
- Source：material_id、从1开始的 page_index、可选归一化 xyxy bbox。
- metadata 使用 market、category、power_mode、declared_model、package_longest_edge_mm。

实际字段名为 covered_models，不是 coverage_models；review_date 位于 task 顶层，不移入 metadata。
事实必须保留重复证明，使用不同 record_id；相同 record_id 拒绝。
结构拒绝额外字段、错误类型、非有限数值。bbox 必须为四个满足归一化范围和顺序要求的数值。
事实来源的真实性、材料是否完整、标签分组是否正确，仍由事实提供方负责。

AuditReport 分离：
- prediction：保持官方输出结构，包含任务/规则/产物标识、执行状态、结论、适用性、原因和证据等。
- review_date、findings、uncertainties、errors：内部追溯信息，不擅自新增到官方输出字段。
正常标签为小写 pass/reject/ambiguous；执行错误为 execution_status=error、label=null。
无效官方任务信封抛 B001InputError；有效任务中的事实校验、材料访问、执行、输出契约错误分别处理。
错误不能伪装成 ambiguous。输出仍通过冻结 A1 Schema/语义校验。

## 3. 规范化、版本与判断顺序

型号：Unicode NFKC、首尾去空白、忽略半角空格和半角连字符、拉丁字母大小写不敏感。
不将 O/0、I/1 等同，不使用模糊匹配；覆盖型号采用规范化后的完整字符串精确匹配。
材料编号仅 NFKC 和首尾去空白，必须匹配大写 QLAB- 加六位 ASCII 数字。
小写 qlab 不自动修复为大写。这是此前已核对的官方口径，本轮未重新访问官方资料。
日期采用 YYYY-MM-DD 和真实公历校验，审核日期按 start_date <= review_date <= end_date 闭区间判断。

B001 3.0 包装最长边阈值为100mm；3.1为80mm。
尺寸只取 metadata.package_longest_edge_mm，不从图片像素推算。
达到阈值要求外包装标签；低于阈值时允许满足其他要求的固定附签，也可使用合格外包装标签。

以下为固定附签、其余条件完整时的已有测试结果：
| 最长边 | 3.0 | 3.1 |
|---|---|---|
|79mm|pass|pass|
|80mm|pass|reject|
|99mm|pass|reject|
|100mm|reject|reject|

适用条件是 market=Q、category=桌面灯、power_mode=可充电。
已知申报条件排除适用时 not_applicable+pass；信息不足时 unknown+ambiguous。
适用后，先处理已确认的特别冲突，再检查未作废标签和证明。
同标签的型号/编号、标签载体与位置、包装实拍及附签连接、跨材料编号、覆盖型号、有效期均有确定性判断。
作废材料保留在事实证据中，不用于满足要求；作废状态未知不能假定有效。
缺失只有在相关检查范围完整时才构成确认缺失；不可读和未知不补猜。
没有特别冲突时，确认违规优先 reject，其余未知保留；无违规但有相关未知为 ambiguous；全部满足为 pass。

## 4. 来源预算：项目资源保护

所有实际来源引用次数累计，不去重：
total = len(materials) + sum(
    len(record.sources)
    + sum(len(refs) for refs in record.field_sources.values())
    + (1 if record.connection_source is present else 0)
)

records 包含 labels 与 certificates。每个 material 必有一个 source。
当前只有 LabelFact 定义 connection_source；CertificateFact 没有该字段且拒绝额外字段。
同一 Source 出现在材料、记录来源、字段来源、连接来源四个位置，计为四次。
总数最多800；恰好800接受，超过800拒绝。

此外，各顶层列表最多100项，每个 sources/字段来源列表最多64项，每条记录最多16个字段映射。
原“每条记录最多4个来源”的限制已经废弃，不是最终口径；bbox的四坐标格式仍保留。
上述数量是项目资源保护策略，不冒充官方业务限制。官方输出证据限制继续由 A1 校验。
专项测试覆盖100个材料+700其他引用、801拒绝、字段/连接引用贡献、同对象四处复用、materials 100/101边界。
全部使用公开模型验证，没有绕过 materials 上限或验证器。

## 5. 页面定位与证据追溯

内部页面定位使用 (material_id, page_index)。同ID不同页不会覆盖，页面类型和证据分别保存。
同页不同 bbox 可以分别记录；字段来源及连接来源必须属于相应记录的授权页面。
绑定按页面身份比较，不要求 bbox 相同，不放宽跨页/跨材料非法绑定。

内部测试可以直接构造同ID多页事实；官方入口仍受 A1 唯一 material_id 约束。
不能宣称官方入口已支持重复 material_id 的多页任务，不能绕过或模拟替代官方校验。

Finding 保留 clause、outcome、code、reason、records、sources、context、rule_quote。
FactLink 保留 record_id、field、material_id、page_index、bbox、precision。
field_sources 提供字段定位；没有字段级来源则复用记录范围并标记 precision=record。
没有证据的元数据或缺件判断只保留上下文，不制造 Source 或 bbox。

精确映射包括：
- model_not_covered：只关联证明 covered_models，任务 metadata.declared_model 单独存入 context。
- tag_detached：关联 attachment、connection_visible、实际 connection_source。
- connection_source 使用自身 material_id/page_index/bbox，不回退到 record.sources。
  没有 bbox 时 precision=record 且 bbox=None；缺少 connection_source 时不制造该来源链接。
  connection_visible 使用实际连接来源时遵循相同定位精度处理。
- invalid_calendar_date：context 保留 review_date，以及
  facts.certificates.<record_id>.start_date / end_date；证明日期保存 TextFact 的原始值和状态。
  多证明记录分别保留标识，任务审核日期与证明观测值不混淆。
- 型号不一致、跨材料编号不一致、有效期、附签连接不明等已有针对性关联仍保留。

原始记录不机械附加相同规则引用；Finding 仅在已确认依据处附加相应原文。
内部条款定位不新增官方 rule_id。官方 evidence 只使用允许字段，不添加内部关联字段。
结构关联合法不代表模型已提供准确坐标，也不证明图片内容真实性。

## 6. 待澄清：同号证明有效期冲突

同号未作废证明的合法有效期不同，特别冲突优先 ambiguous；作废证明排除。
同号不同日期文本中包含非法日期或倒置区间时，当前实现不能确认其是否构成官方特别冲突，
使用 RuleClarificationRequired 停止该未明确判断，入口返回 error、label=null、
error_code=rule_clarification_required。

这是规则解释不明确时的安全暂停，不是已获官方明确确认的新业务规则。
若另有独立确认的标签编号冲突或合法有效期冲突，现有实现仍保留特别冲突优先 ambiguous。
相同非法日期文本不构成“不同有效期”，按现有非法日期判断处理。
本轮没有修改任何相关业务代码和测试，仍等待官方或主控澄清。

## 7. 测试记录与配置

最新此前实际执行记录：
220 passed、42 subtests passed、0 failed、0 skipped，退出码0，耗时2.25s。
其中 B001 为166项，A1为54项；42个子测试来自A1。
本轮没有重新运行测试，不把补丁应用验证称为业务测试。

此前使用项目 .venv Python 3.12.14、-B，pytest参数：
    -p no:cacheprovider tests/test_b001.py tests/test_protocol_a1.py -q
执行包装使用 pytest.main，同步设置有效官方路径并阻断网络，记录 NETWORK_EVENTS=[]。
有效 RULEPILOT_O2_ROOT 仅在测试进程设置；它控制可选集成测试和公开规则文件核验，
不重定向冻结A1，A1仍使用原有固定配置。
未配置或路径无效时，可选测试会明确skip，不得算作通过。
第二轮未配置/无效路径的26通过124跳过是历史记录，不能套用为最终版本重新执行的结果。

覆盖版本阈值、型号归一与相似字符、编号格式与一致性、日期边界/非法日期、
冲突优先级/作废/重复记录、适用性、缺失/未知、源页绑定、bbox、
字段Finding上下文、来源预算、输入与执行错误、官方输出Schema和语义校验。
已有进程内 health() 回归包含在测试文件中；没有据此声称前后端完整业务联调。

## 8. 完整补丁验证与修改保护

本轮用标准 git apply（--no-index，不创建仓库、不修改Git索引）执行：
- --numstat：格式解析，退出码0；
- --check：空临时目录应用预检查，退出码0；
- 实际应用：退出码0；
- 五个应用结果逐字节等于当前五文件，文件集合也完全一致。

补丁新增行数依次为1、115、29、468、806，合计1419行，无文档条目。
验证使用独立临时目录，完成后已清理，不在项目中生成还原文件。
本轮只更新本文和完整patch；五个实现/测试文件及允许核验的 tests/test_protocol_a1.py 前后摘要不变。
禁止范围未访问或修改，因此不宣称本轮对官方资料、安全模块或V0-B做了全目录摘要核验。

## 9. 未实现能力与关闭条件

当前是人工/测试事实驱动的确定性 B001 模块：
- 尚未接入视觉模型或OCR，不提供真实图片识别准确率结论。
- 尚未实现 manifest、官方哈希与真实运行产物绑定；artifact_version 仍由调用方提供。
- 尚未完成完整商品审核业务闭环。
- 不宣称 R001—R060、官方五命令、双插件、完整产品已经完成。
- 本轮不涉及 SnapshotManager、前端、模型接入或其他规则开发。

代码与此前测试的验收由主控负责；本文和补丁整理完成后，可交主控决定是否关闭
“B001基础规则引擎”阶段。未决规则解释及能力边界必须保留；不得据此宣称完整比赛交付完成。
