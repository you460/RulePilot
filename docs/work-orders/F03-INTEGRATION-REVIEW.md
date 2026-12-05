# F03 联合候选集成评审

## 主线实施与本机验证 · 2026-12-05

R013、R015、R016、R017 已从本页记录的封存候选接入正式 build/load/infer，保留当前容量及反馈迭代逻辑。R018 加入同一发布：读取任务的 language_mode，核对包装版别标记，分别定位“产品名称”和“Product Name”完整栏位，判断是否非空。区域不清、版本冲突与材料错误分别沿用对应协议状态。单语与条件缺失、同页两栏、跨页日期端点及多图资料的回归入口为[正式测试](../../tests/test_cli_f03_release.py)。

五个新增规则的单条构建、显式加载及图片推理均退出 0。按外部收据重算各单包根与 entry 摘要，并核对 trace、材料字节和实际执行版本，见[五项独立核验](../../runtime/f03-main-integration-01/singles.json)。

27 版本整包的[外部构建收据](../../runtime/f03-main-integration-01/full/trust/build.json)对应四批共 173 个单元。每条均通过 A1 输出校验，实际执行版本与 manifest 对齐，材料观察中的源页可核对到原图摘要。147 项旧数据的判定、证据、字段事实与观察没有回退。R018 的 26 项判断与封存原型逐一相符，其中 5 项仍未确定。173 项中 21 个应能确定的样本输出 ambiguous，未发现错误确定；这批数据均为自造材料。[逐规则验证结果](../../runtime/f03-main-integration-01/quality.json) · [观察对比](../../runtime/f03-main-integration-01/observation-comparison.json)

已在仓库测试中增加单份干净目录启动五条新规则的混构建与图片推理：每条都检查清晰、遮挡或不充分样本，同时检查两个独立标签各缺一端时不会拼成完整日期区间。包含申报语言和标签版别冲突、缺申报条件及明确单语的判定测试。[图片专项](../../runtime/f03-main-integration-01/regression.xml) · [适用性测试](../../runtime/f03-main-integration-01/language.xml)

[干净目录启动](../../runtime/f03-main-integration-01/bootstrap/evidence/verification.json)已按更新后的源码清单重建 B001 3.0，验证 infer、annotate 和独立质量评估。

## 历史候选评审 · 2026-12-05

**评审时状态：PENDING_APPROVAL · F03-INTEGRATION-REVIEW-01**

**建议保留封存候选，先单独审批并验证整包容量方案，再决定四条规则的正常登记。** 当前活动树已有 22 个规则版本，五条小包已证实的路径与全登记构建之间存在可复现的文件数阻断。候选可作为合入基准；它的外部收据只对应指定源码与产物。

## 1. 比较基底与完整交付差异

以下路径均相对项目根。候选目录记为 `C = runtime/f03-localization-integration-02`。对照对象是评审时磁盘上的活动源码。独立逐文件核对了活动 `runtime.PROJECT_FILES` 的 65 项、候选的 75 项以及 `C/source-index.json` 登记的 SHA-256。活动集合全部在候选中；60 个共同文件逐字节相同，5 个共同文件修改，新增 10 个，无删除。比较范围是这次业务发布的源码与配置，未把仓库其余目录算作删除。`C/source.patch` 的两处修改仅对应在上一联合候选基础上引入的 R016、R017 定位修正；该补丁不足以从活动树得到本候选。

|相对路径|活动 SHA-256 前 12 位|候选前 12 位|合入职责|
|---|---|---|---|
| `backend/app/cli/build.py` | 2379894d2e98 | 49abfb0955cc | _plan 输出四种 facts_contract；扫描器及上限相同 |
| `backend/app/cli/count_geometry.py` | 新增 | ecae71f4932a | 件数字段的几何工具；本快照与 id_geometry 字节相同 |
| `backend/app/cli/id_geometry.py` | 新增 | ecae71f4932a | 编号的字段锚点、版面与墨迹工具 |
| `backend/app/cli/infer.py` | 67eae49c260c | e34a6c3ffdeb | execute_tasks 增加四条进阶路由，保留同版本复合键 |
| `backend/app/cli/official.py` | cf8e5fe69e1f | 32b3014b05bb | 四条规则映射到已有、固定摘要的进阶 JSONL |
| `backend/app/cli/r007.py` | 35c565e485bf | 3fb8b14e6736 | inspect_task 选择逐页读取器，prediction 选择判定器 |
| `backend/app/cli/r013.py` | 新增 | 9838b67a4cf5 | inspect_page 图像取证，返回 IdField |
| `backend/app/cli/r015.py` | 新增 | d1f09f31b8f1 | inspect_page 图像取证，返回 CountField |
| `backend/app/cli/r016.py` | 新增 | 200207753fa7 | inspect_page 图像取证，返回 AddressField |
| `backend/app/cli/r017.py` | 新增 | 04eb1403064c | inspect_page 图像取证，返回 DateLabel / Endpoint |
| `backend/app/cli/runtime.py` | f09d2ad243b6 | f7c9cbf06e22 | ARTIFACT_KEYS / RULE_PAIRS、executor_description、probe 和 PROJECT_FILES 指纹登记 |
| `backend/app/rules/r013.py` | 新增 | 630b3ca1b7d9 | 事实结构、evaluate 判定及 readiness 分支 |
| `backend/app/rules/r015.py` | 新增 | 801168f4a734 | 事实结构、evaluate 判定及 readiness 分支 |
| `backend/app/rules/r016.py` | 新增 | 17292121c95b | 事实结构、evaluate 判定及 readiness 分支 |
| `backend/app/rules/r017.py` | 新增 | 6709f01397b5 | 事实结构、evaluate 判定及 readiness 分支 |

源码清单文件 SHA-256 为 `2e88613d77f05cf754193bf22e47758112e724809992dbdde1bb56086a4c1543`。逐文件完整候选摘要见 `C/source-index.json → files`。若活动侧任一基底摘要有变，应重新比较对应函数。两个几何文件目前分别按模块名导入并进入指纹；擅自删去一份会破坏既有封存的复现。

**实际依赖。** 四条规则均使用冻结的 `b001_facts.Source / StrictModel`；R013、R015、R016 使用 `b001_normalization.normalize_text`。四个读取器依赖 `b001_extract.recognize / pixel_rows` 和本机 Windows OCR。R013 额外依赖 `number_reading` 和 `id_geometry`；R015 依赖 `count_geometry`、既有 `cli/r014.separator` 与 `cli/r041.glyphs`；R017 直接从新 `cli/r016.py` 导入九个定位工具，并复用 `r014.separator`。R016 用标准库解析可见地址。R017 的读取器与 R016 的接口应成组验收。R014 的提取和判定文件与活动树相同，本轮仅验证了它的一条既有批次号正例。

**冻结边界与版本。** A1 校验、路径授权、B001 引擎及事实结构、原测试均未出现在改动表；候选没有改动冻结模块或容量政策。CLI 主分派、annotate 和公共产物哈希工具保持原字节。修改的五个入口和十个新模块都在运行时文件清单内，`capture_runtime / verify_runtime` 将其与产物绑定，因而包括 R014 在内的旧版本也要重新取得构建身份。不能以当前共享解释路径搭配候选收据直接部署。合入后应重新构建并由可信启动方在产物外保存新收据；回退应成套恢复先前源码、产物、配置和对应外部收据。

## 2. 独立收据与输出核验

本次只读复算。使用官方固定摘要的 `02_协议与评分/校验工具/artifact_hash.py`，对 `C/first/build` 执行 tree_digest，并逐条对 engine 子目录执行 path_digest。根为 `55837fbe42c353e01256a25d01f3544a3491a014f148ea09aa2e9b56995ef101`，与 `first/trust/build.json`、五份 verified load 收据和 infer 轨迹吻合。外部收据由当时本机启动方保存，核对依赖该封存副本可信；没有组织方签名证明。输入固定清单、源码清单、首轮及审计封存所列文件也重新核过 SHA-256。

从 `C/inputs/tasks.jsonl`、`C/first/out/predictions.jsonl`、manifest 和自造预期独立联查。147 个唯一 ID 按原序全部完成，每行以原任务和对应规则/版本的实际 artifact_version 调用 A1 的 validate_semantics。对比选定历史流的适用性、标签、理由码、理由、证据和执行结果，差异为 0。下表版本列给出 artifact_version 的摘要前缀，完整值见 `first/build/artifact_manifest.json`。样例可按审核 ID 在预测和同目录 trace 中定位，按任务材料相对路径打开源 PNG。

|规则 / 3.0|实际版本摘要前缀|单元|pass / reject / ambiguous|预期确定仍未知|抽查审核 ID、页、实际事实|
|---|---|---:|---|---:|---|
| R013 | d0c9fc5edba4 | 22 | 7 / 9 / 6 | 3 | `3cbd4c5458485a01b894a4742f9d05ae`，页 1，包装材料编号双读取值，原图核对分隔符、字距和字形数量 完整读数 'QLAB-000042'。 |
| R014 | 58f5af6b68c5 | 1 | 1 / 0 / 0 | 0 | `13a1bbe807ca43d6b4da89e1fbcc0eaa`，页 1，整行与局部读取的数字组一致，原图逐字形核对分隔符。 完整读数 '20240229-007'。 |
| R015 | 6e4983d44556 | 21 | 8 / 10 / 3 | 1 | `f5b06d745a1152068b3bf34aa1f6fc37`，页 1，两尺度整行读数及原图数字、标点与单位范围核对 完整读数 '3件'。 |
| R016 | 93a4950c419a | 71 | 15 / 23 / 33 | 10 | `475a2abe8c9c5bb7860081dd06199c97`，页 1，完整载体与字段范围内，两尺度均为同一连续单段，原字面相同且覆盖墨迹。图上原值 https://desk.example/a |
| R017 | 2132c64df47b | 32 | 12 / 11 / 9 | 2 | `dfec5a3d7f845fbc9c4fc46ad135f651`，页 1，启用日：两尺度年份、月份、日数字组相符；原图逐字形核对两个分隔符和字距，图上读数 2028-02-29 |

五组计数为原始 95、跨规则 24、地址新组 9、日期新组 7、地址成对组 12。来源有重叠，241 次历史引用按任务和页图内容合为 147 个唯一任务。输入锁有 129 张 PNG 和一份 JSONL。已封存的同页对照中，四条规则各 6 项有匹配的原值、理由和字段框，15 个非目标规则的成对对照稳定；见 `first/audit/integration.json`。这些是已知自造回归。所有 147 个任务各有且仅有一份 package_photos；证据合法不能覆盖多材料冲突、其他版式或未知现场样本。本轮只复核记录及数据关联，未逐图重新识别。

**16 个已知不足。** 用 baseline.units 的自造 expected 逐行比对，16 项均来自 original95，标签均为 ambiguous；未发现错误确定。下表给出实际任务及预测里的原始诊断。完整材料 ID、页码和区域保存在 `first/audit/integration.json → prior_unknown[].source`，可与预测独立对照。

|规则|审核 ID|自造预期|实际取证不足|
|---|---|---|---|
| R013 | `5a0d9cf72246405cbc1f49cb2366f0c6` | reject | 双读或原图字形无法确认完整编号：text_passes_uncertain |
| R013 | `6eb35c2887d34ec9920b36196d42f8d9` | reject | 双读或原图字形无法确认完整编号：text_passes_uncertain |
| R013 | `f387f2f6af6e5ffdaa73e83a2feb15cc` | reject | 双读或原图字形无法确认完整编号：text_passes_uncertain |
| R015 | `ea79ba545bd2413bb7c92884e9c8047e` | reject | 整页两尺度未完整读取值区 |
| R016 | `06562b6aed32439983307f68b283d9ae` | reject | 取值带无唯一的双读单段；存在分词、缺读或同排多段 |
| R016 | `096c393eb6e746508c589e232c17dd42` | reject | 完整包装轮廓或标签框外的包装正面标识未确认 |
| R016 | `144a8053333e410e81dc621436dac475` | reject | 两次原文字面不一致，或一个词框内仍有分段 |
| R016 | `2ee8e33a966843af9434cc50b4c2bb18` | pass | 完整包装轮廓或标签框外的包装正面标识未确认 |
| R016 | `30f3c54385fa446b80e5360f49e06575` | reject | 取值带无唯一的双读单段；存在分词、缺读或同排多段 |
| R016 | `7b4b34bacfcf4b4c828a9acaacfe2138` | reject | 完整包装轮廓或标签框外的包装正面标识未确认 |
| R016 | `b2b28cdf58594bb7a01ebf4708a0969f` | pass | 取值带无唯一的双读单段；存在分词、缺读或同排多段 |
| R016 | `b411acd4c5c64bf79c9dda81b1f010f2` | pass | 取值带无唯一的双读单段；存在分词、缺读或同排多段 |
| R016 | `df94eab7f1c747e48a83df277c6a44ec` | reject | 码形与取值带相交 |
| R016 | `fec0ea63701d4cc294c4b059e3501923` | reject | 完整包装轮廓或标签框外的包装正面标识未确认 |
| R017 | `32f145e8ad8047dc9851991f0993cd54` | reject | 启用日：两尺度数字组、原像素分隔字形或完整字距未获确认 |
| R017 | `dc5f22adde9a4efc9bd608a38aac4446` | pass | 启用日：两尺度数字组、原像素分隔字形或完整字距未获确认 |

## 3. 正常入口、可携带夹具与复现缺口

`C/first/commands.jsonl` 记录了源码副本下真实的 `python -B -X utf8 -m app.cli` 调用：一次 build（--rules、--config、--out），五次 load（--artifacts、--config、--root-sha256、--rule-id、--rule-version），一次 infer（--input、--artifacts、--out）。infer 由启动环境传入 `RULEPILOT_BUILD_RECEIPT`。规则与页图均经正常入口读取。当前活动树缺少表中的十个模块及四条登记；直接从活动 backend 启动无法复现这五条联合执行。如需在原机器独立重演，候选内 `run.py <新的子目录名>` 可新建一套输出，随后按 `first/report.md` 的顺序执行 audit、integration_check、report；本次没有启动这些命令。

项目内 `tests/fixtures/f03_format/{generate.py,render.ps1,verify.py,check_pixels.ps1}` 提供 32 张原始 F03 自造图的制作与检查，其中还包括 R018。`tests/test_cli_r014.py` 与 `tests/r014_images.ps1` 可用于既有规则回归。完整 147 项的输入锁、同页及邻行留出、合并预期、旧预测、trace、五份 load 收据、run/audit/integration_check/report 脚本及拟新增业务源码仅见于被 .gitignore 排除的 runtime。重新组织原始对照的 prepare.py 还读取同级 f03-candidate-bundle-01、f03-cross-rule-holdout-01、f03-cross-rule-blind-infer-01、r016-neighbor-row-01、r017-multifield-localization-01。已有联合包齐备时运行 infer 无需 prepare 或预期。一般协作者只得到正常项目目录，无法还原整个验收集。

复现还依赖已装的 Windows OCR 语言/运行库、相容解释器与锁定依赖、`docs/a1-official-files.json` 指向并能按已钉摘要读取的官方规则、协议和哈希工具，以及外置收据的正确选择。现有封存含本机绝对路径；迁机、换 OCR 或移植配置仍待干净目录复核。申请合入时应带上可重建对照的最少测试代码、独立预期和输入摘要，将专项回归放到正常测试入口。历史 trace 与收据继续作为审计证据，预期和历史预测留在测试侧。

## 4. 容量与审批顺序

活动登记为 21 个唯一规则、22 个版本组合；候选为 25 个唯一规则、26 个组合。当前正式扫描器 `build._scan` 限 128 个文件、32 MiB、深度 12，并检查路径、链接和文件类型。当前结构每对有 8 个文件，预提交扫描为 8N+1，完成树为 8N+2；此次五条实有 42 个文件。即便仅取各规则的 3.0，活动全登记的 21 项也需要预提交 169 个文件，候选 25 项需要 201；含双版 B001 的候选 26 项需要 209。后两项为结构推算。正式失败标记分别见 `runtime/release-regression-01/p/test_r007_verified_first_run0/release/mixed/BUILD_FAILED.json` 与 `runtime/adv-f02-identity-02/reg-tmp/test_r007_verified_first_run0/release/mixed/BUILD_FAILED.json`，均为 verify_precommit / artifact_resource_limit。对应 16 项和 21 项的实际预提交树为 129 和 169 个文件。

|顺序|能得到的证据|代价及批准条件|
|---|---|---|
|先解容量，再正常登记（推荐发布顺序）|先在现有登记集上独立验证准确目录清单、硬限与失败关闭；再纳入四条，区分容量与规则回退|负责人须单批批准 [容量评审](BUILD-CAPACITY-REVIEW.md) 中的扫描政策，明确支持的组合数和安全边界；通过后另批业务增量|
|保留本次候选、等待决定（当前可执行状态）|保有同根五条的行为和 16 项未决基准，便于以后同输入对照|活动登记无新增；等候期间源码、OCR 或依赖可能变化，合入前重做基底与环境比对。仅合小包无法解除全登记发布阻断|

历史整库去重为 1162 通过、7 失败、2 跳过。失败含 1 个容量阻断、5 个 junction/hardlink 夹具权限问题和 1 个目录 ACL 断言；另两项因符号链接权限及独立重解析点夹具缺失跳过。容量改动需独立复验扫描安全性，这次五条成功没有消除上述红项。见 `runtime/release-regression-01/交接.md`。

## 5. 若获批后的最小合入与发布门槛

1. **负责人决策。** 单独决定容量工单；另行决定是否接受四条 3.0 的图像适用范围、16 个仍未知样本和可携带测试范围。R018、其他版本、冻结行为及活动基线切换均不在此次业务增量内。维持封存直到两类门槛各有证据。
2. **合入范围。** 只按上表十个新增文件及五个已有文件的必要函数/映射增量合并。把原专项中有区分力的 PNG 生成器、已知框、预期和混批校验纳入正常测试目录，保留 R014 原用例。锁定新工作区与实际指纹；在干净目录仅用交付文件、另行提供的官方包和解释器重建。旧收据、历史输入和预期不打进业务产物。
3. **正向验收。** 四条各自单建、逐条 load，再做五条同根混批与批准范围的全登记 build/load；独立外置收据运行 infer。复核上述 147 项的任务集合、受信版本、标签、适用性、理由、材料页和字段区域，分别核对 16 个原有待定及新回退。保留 R014 有效、无效日期、遮挡分支，并抽查 B001 双版同图与现有进阶路由。R017 必须证明两端来自同一标签；R016 必须区分本栏和邻行 URL。对多材料混入另一类单据、同页无关编号/数量和日期跨材料配对另做正反例；本批单图数据无法封住这些风险。
4. **反向验收。** 旧收据配新树、错规则/版本、改动指纹文件、篡改产物和跨任务/页引用均应被既有边界检出。遮挡或读数冲突保留未知；访问失败留执行诊断。容量另验合法最大包和超限、额外文件、篡改、重解析点、硬链接、深度/字节超限，交叉复验旧构建和可回滚的完整发布组合。
5. **发布条件。** 留存新源码清单、可信根、逐条 load、全登记清单、正常测试命令与独立复核结果。错误确定、新增未知、行为差异和环境红项逐项处置后才由负责人决定发布。当前四条没有公开审核单元；147 项只支持此封存候选的已知合成回归，未取得整库或官方验收结论。
