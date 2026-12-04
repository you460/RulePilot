# RulePilot 8 天冲刺方案（2026-12-02 — 2026-12-09）

性质：作战计划与接口冻结草案。明早开工时由负责人确认后生效；本文不修改任何冻结模块。
依据：赛题包协议 1.3.1 全文、64 单元公开开发集实测结构、04 最小样例实跑结论、60 条规则逐条梳理（2026-12-01 侦察）。

## 0. 战略结论

- 评分主体：基础闭环 45（B001 质量 20 + 对照 4 + SOP 6 + 标注 7 + 建设 4 + 迭代过程 4）；进阶 30（质量 20 + 对照 4 + 覆盖 4 + 复用 3 + 增量 3）；产品 15；插件 10。
- 原生 Windows 句柄级安全（B-1~B-5、A2-2C/D）不直接计分，8 天内不实施。冻结代码原样保留，不删不弱化；运行时改用"只读输入副本 + SHA256 + 独立输出目录"的简版隔离，并在运行说明中如实声明。
- Snapshot 契约四项修订已完成且专项 374 项通过（2026-12-01 实测）。开工第一步补一页冻结记录，结束 A2-2B-0。
- 以 04 样例为骨架：official/ 四件套（contracts.py / quality.py / normalization.py / artifact_hash.py，与 02 校验工具字节一致）直接随提交包内置；CLI 参数形状沿用；规则引擎、模型调用、iterate 判断、evaluate 编排全部重写。
- 核心架构：**多模态模型提事实 + 确定性代码判规则**。事实提取输出严格 JSON，规则函数只消费事实与元数据，可单测、可回查、可版本隔离。

## 1. 冻结接口 v1（改一项需在本文追加一行变更记录）

### 1.1 五命令（与协议一致，提交入口 run.sh）

```text
build    --rules RULES_JSONL --config CONFIG_JSON --out BUILD_DIR
infer    --input INPUT_JSONL --artifacts BUILD_DIR --out PREDICTIONS_JSONL
annotate --input INPUT_JSONL --targets TARGETS_JSONL --artifacts BUILD_DIR --out ANNOTATIONS_JSONL
iterate  --base BUILD_DIR --feedback FEEDBACK_JSON --input REPAIR_JSONL --out CANDIDATE_DIR
evaluate --plugin PLUGIN_ID --inputs INPUT_JSONL --outputs PREDICTIONS_JSONL --references REFERENCES_JSONL --out REPORT_JSON
```

- 材料路径基准 = `--input` 所在目录；拒绝绝对路径/`..`/反斜杠/符号链接。
- 每个命令支持 `--trace-extra <path>`（可选，写运行轨迹，不改变官方输出字段）。
- build 额外产物：`iteration 不适用`。infer 额外写 `<out>.trace.jsonl`；annotate 额外写 `<out>.errors.json`（格式 `[{annotation_id, error}]`）。

### 1.2 产物目录布局（build --out）

```text
BUILD_DIR/
  engine/                          # 共享代码+共享能力（digest 并入 build_report，不作为独立 entry）
  policies/general.json            # 总则+补充的版本化快照
  rules/<rule_id>@<version>/spec.json   # 单规则参数、依赖声明、共享能力声明、SOP 引用
  plugins/manifest.json            # 插件注册表（id/version/entrypoint/timeout_seconds）
  artifact_manifest.json           # entries: [{rule_id, rule_version, artifact_version, path:"rules/R001@3.0", sha256}]
  build_report.json                # 依赖图、规则原文 SHA、耗时、复用证据、手工修改计数
```

- `artifact_version = "rv-" + sha256(spec 目录)前 12 位`；infer 必须回填该 rule 在 manifest 中的版本，禁止硬编码。
- 规则 id+version 在 manifest 唯一；engine 复用通过 spec.shared_capabilities + build_report 记录，覆盖与复用分均从此取证。

### 1.3 内部事实 Schema（模型输出，严格 JSON）

```json
{
  "material_id": "m…", "page_index": 1,
  "source_type": "photo|design|render|unknown",
  "readable": true,
  "fields": [{"name":"型号","value_raw":"AB-1","value_norm":"AB-1",
              "status":"value|unreadable|absent","bbox":[0.1,0.2,0.4,0.3],
              "label_group":"L1"}],
  "visual": {"faces":["front"], "shapes":[{"kind":"hollow_circle","bbox":[…]}],
             "texts":["…"], "matrix_cells":[{"row":"T1","col":"P470","value":"有记录|null","status":"value|unreadable","bbox":[…]}]},
  "decorations": ["档案号…","运输记录…"]
}
```

- 模型不输出结论（pass/reject），只输出可观察事实；结论一律由规则代码产生。
- 装饰信息（档案号/运输记录/批次备注/页脚）禁止作为事实锚点。

### 1.4 规则函数接口

```python
@rule("B001", "3.0")
def evaluate(ctx: RuleContext) -> Decision

# RuleContext: metadata, review_date, materials, facts, spec.params, caps
# Decision: label, applicability, reason_code, reason, evidence[], confidence, trace_notes
```

共享能力（`engine/capabilities/`，全部带独立单测）：
`normalize_model`（NFKC+trim+大小写/空格/连字符归一，O≠0/I≠1）、`parse_date`（真实日历+闭区间+闰日）、
`code_qlab`（QLAB-6 位）、`batch_no`（YYYYMMDD-NNN）、`unit_convert`（仅原文允许的换算）、
`same_label`（同标签归属）、`attachment_link`（附签三要素）、`doc_validity`（起止日+撤回日+作废）、
`conflict_priority`（冲突/作废优先）、`applicability`（三态）、`evidence`（引用+bbox 构造）。

### 1.5 证据与标注

- infer evidence 每条含 material_id/page_index/fact；需视觉判断的 completed 必须至少一条图像引用；6 类元数据豁免严按 `contracts.py` 的 `visual_evidence_required` 判定。
- annotate 只回传 target 的三标识+页码；value 为 string_or_null；status∈{value,unreadable,invalid_value}；bbox 归一化 xyxy；失败进 errors 侧文件，不伪造。
- 标注文本比较：双方 NFKC + strip；业务型号的忽略大小写仅用于业务判定，不扩大到标注值。

### 1.6 插件

- 签名 `evaluate(inputs, outputs, references, context) -> dict`；报告字段 plugin_id/plugin_version/input_schema_version/metrics/diagnostics/errors。
- `evaluate --plugin` 接受 manifest 中的 id；子进程隔离、JSON 序列化副本、前后变异检测、超时、崩溃/非法输出单独记录；一个插件失败不影响其他插件。
- 至少两个插件：结论质量（复用官方 quality.metric，须通过 L-FUNC-02 的精确数值）、证据内容（结构 + 语义引用检查）。

### 1.7 迭代

- iterate：校验 feedback schema 与 `base_artifact_sha256`（整目录摘要）→ 逐条 decision(accept/reject/defer) 含 rule_citations 与原文依据 → 需要改动时只写 candidate 目录 → 输出 `iteration_report.json`。
- 激活门槛用官方 `quality.gate`：保护集无新增联合错误、repair 准确率不降、无新增 error/invalid/missing 且对照完整。
- 正确 baseline 允许 no_change，但须有证据。

### 1.8 UI 数据模型（P-TASK 支撑）

- SQLite 单文件持久化：rules / builds / jobs / artifacts / versions / plugin_config / audit_units / evidences。
- 重启后四类对象（规则、构建任务、版本指针、插件配置）ID 与状态不变（P-TASK-16）。
- 16 项操作全部有 API+页面入口；证据视图支持 bbox 叠加；版本比较复用官方 quality.compare 口径。

## 2. 八天排期

每日固定节奏：上午主会话集成，下午并行代理实现 + 晚上自测回归。每日结束跑一次当日验收命令并留记录。

| 日期 | 交付物 | 验收标准 |
|---|---|---|
| 12.2 D1 | ① Snapshot 契约冻结记录；② git init + 基线提交；③ 本文接口冻结确认；④ 包骨架 `rulepilot/`（cli/service/model/facts/rules/capabilities/official）；⑤ 视觉模型 API 定型（DashScope 兼容模式或 Ark，跑通 1 图 1 问） | `build` 对 62 条规则产出 manifest；`infer` 跑 1 个单元产出合法 output（契约校验通过） |
| 12.3 D2 | B001 纵切：事实提取 prompt+解析、B001 3.0/3.1 规则模块、annotate v0、20 个 B001 开发单元回归 | B001 公开 Q ≥ 0.9；3 个公开标注目标结构通过校验；90mm 附签在 3.0/3.1 分歧正确 |
| 12.4 D3 | 规则引擎核心 + F10/F01/F02（18 条）；60 条台账 CSV 自动生成；对照与 trace 落盘 | R005/R010/R060 公开单元全对；trace 含 spec hash 与决策路径 |
| 12.5 D4 | F03/F04/F07/F08（24 条） | R014/R021/R041/R048 公开单元全对；日期/单位/格式边界用例通过 |
| 12.6 D5 | F05/F06/F09（18 条，含 R026/R035/R050 矩阵） | 全部 64 单元跑通；公开整体 Q 记录在案；R050 四个矩阵单元配对正确 |
| 12.7 D6 | iterate 完整实现 + 两插件 + evaluate 多插件编排 | 官方 smoke 等价流程通过；L-FUNC-02 指标 1e-12 内一致；L-FUNC-13/14/15 故障用例通过 |
| 12.8 D7 | 前端 16 项 P-TASK + 双评审体验（规则管理/构建状态/审核证据/版本比较/插件配置） | 16 项逐条演示通过；重启持久化；bbox 叠加正确 |
| 12.9 D8 | 全链路彩排 + 提交包（运行说明、依赖锁定、SOP/policy、台账、badcase、资源报告） | 干净目录从零跑五命令；官方校验全绿；留半天缓冲 |

## 3. 并行分工（最多 2–3 个写入者）

- 主会话（Qoder，本人）：接口冻结、引擎核心、模型层、iterate/evaluate、集成与全部验收。高风险代码不外包。
- Qoder 子代理（worktree）：前端工作台（D3–D7）、标注模块增强（D4–D5）。接口以 1.8 为准。
- Codex（独立分支）：规则族批量实现（D4–D6，按 1.4 接口 + 族内单测，每族一个小 PR 式提交）。
- 网页 GPT：仅设计评审（贴精简上下文），不承担主干实现。
- 合并规则：一人一分支；接口文件（本文）变更需主会话点头；每日合流后全量回归。

## 4. 关键风险与降级

1. 评测环境模型不可用：所有规则在无模型时输出合法降级（元数据可判的照常判；需视觉的 conservative ambiguous），绝不崩溃、不超时；运行说明写明依赖项。
2. 隐藏集含 PDF/多页：D1 定 pypdfium2 渲染 → 逐页页码对齐 page_index；公开集无 PDF，须自造 2 个 PDF 夹具验证。
3. 标注 bbox IoU≥0.5：模型输出归一化框 + 自检测试（3 个公开目标）；不达标时增加二次定位提示词，宁缺毋滥（unreadable 合法但 value 必须 null）。
4. R059/R060 语义缺口：按原文判，不自造"较小"阈值；R060 缺阈值分支走 ambiguous 并记录，覆盖分单独评估是否计入。
5. 时间失控：D5 晚仍是红灯则冻结规则覆盖面，优先保 64 单元可跑通 + 产品 16 项 + 插件 10 分。

## 5. 明早第一件事（按序）

1. 负责人确认本文（或直接修正后生效）；补 Snapshot 冻结记录（1 页）。
2. `git init` + 基线提交（含 docs、backend、frontend、tests）。
3. 确认视觉模型 API（提供 Base URL/模型名/Key 到环境变量）；跑 1 图冒烟。
4. 开 D1 骨架任务：主会话写 CLI/服务/模型层；Codex 领 official 四件套集成与 build 管线。
