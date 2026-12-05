# RulePilot 执行日志

每次按授权追加一条记录，沿用下列字段。测试应记录实际命令、作用域、退出码和结果；未运行时说明原因。独立验收后方可据其证据登记结论。

## M1-PROJECT-CONTROL · 2026-12-04

| 字段 | 实际记录 |
|---|---|
| 执行 Agent | Codex |
| 授权范围 | 仅新建本条列出的六个 Markdown 文件及必要父目录 docs/work-orders/。 |
| 实际执行内容 | 逐项确认目标缺失，记录白名单外项目状态，建立会话指令、状态汇总、路线图和候选单，归档 M0 八章原文，建立本执行日志。 |
| 新建文件 | AGENTS.md、docs/PROJECT_STATE.md、docs/ROADMAP.md、docs/EXECUTION_LOG.md、docs/work-orders/CLI-2-DESIGN-DRAFT.md、docs/M0_STATE_RECOVERY_2026-12-04.md |
| 修改已有文件 | 无 |
| 删除文件 | 无 |
| 测试命令 | 无 |
| 测试结果 | 未运行测试；本次为项目管理文档建设任务。 |
| 证据位置 | 本条六个路径；PROJECT_STATE.md 的本地及交接证据索引、外部验收清单；M0 原报告。落笔本条前已逐字回读其余五份文档，M0 保留八章。白名单外 3,634 个文件、459 个目录的状态汇总相同，其中 65 个项目文本文件另校验内容。汇总 SHA256 为 85069a478e502a3cd255d0ceb48773c0cd1250bdb8e98c34da7a11efddacbc6c。六文件最终回读与复核见本次交付报告。 |
| 未解决问题 | B001 冻结、CLI-1 外部验收缺完整本地原件；Snapshot 四项修订的签认未知；正式推理执行绑定及完整工作台尚未完成。 |
| 是否越界 | 否。写入范围限于六个新增文件及获准父目录。 |
| 独立验收状态 | 待 ChatGPT 独立审查和负责人确认。 |
| 后续建议 | 审查 M1 后由负责人决定是否单独授权 CLI-2 只读调查。 |

## CLI-2-B001-FIRST-RUN · 2026-12-04

基线为 main 的 `cdef581119ea72058a7e306cb3291b87205ad24c`，开始时 Git 工作区干净。本轮为单人实施及本地离线验收，无独立审查。变更范围为 backend/app/cli 的分派、构建与核验生命周期、新增 infer.py、b001_extract.py、windows_ocr.ps1，tests/test_cli_infer.py、CLI-1 原占位命令参数化列表，以及状态页与本日志。冻结代码及其测试无变更。

- 首先对公开 audit_inputs.jsonl 第 2 行引用的两张 PNG 用 Windows.Media.Ocr、zh-Hans-CN 实测。两张图各自的原始词、像素词框和图像尺寸保存在本机 runtime/cli2-first-run 下以 material_id 命名的 JSON。正式运行轨迹另存原始词框、聚合行框、材料字节 SHA256、传给规则的 facts 和规则诊断。
- 原图逐页核对：证明 m8b3d2dad1c529119c009dd02a46cec78 第 1 页为 QLAB-753827、EDU-753、2029-01-01 至 2029-07-12。包装 ma3811e7fc78172017eefb97029156f50 第 1 页为 EDU-753、QLAB-753826。两处型号被准确识别；编号、日期的连接符有误识，末日的 12 被分词。字段解析器保留原始识别、对这些完整值返回 unreadable。未把目视转录或申报型号回填 facts。载体、连接和作废状态未获确认。
- 受信本机启动器将成功 build 的 stdout 存入产物目录外 trust-b/build.json，以 RULEPILOT_BUILD_RECEIPT 选择；同目录保存构建所用 config.json。infer 核对收据根、重建期望清单、核验运行时，在持有句柄和 VerifiedFinder 的新进程内提取并执行冻结规则，以清单条目和原任务验证后独立发布。运行信任本机 Windows OCR 组件及启动环境，保留 A1 绝对路径依赖。
- 首次联调发现 Windows 子进程返回含中文的 JSON 使用本地管道编码，父进程拒绝响应。已用 ASCII 转义传输内部 JSON，重新 build、留存新收据并重跑。下列运行使用 release-b，根 ca484d5b581fec63c8912c0a910efbb11e8b14c5d77a8ef6683d6ed9a14c51e6。
- 首条真实命令退出 0。uc6adebe94d8dd1bbe360263760a4bdd0，B001 3.1，completed / ambiguous / applicable，void_state_unknown，trace_id e75e50b28b4649ba9de572db76a2e612。实际版本 cli1-b001-3.1-aa8443baf1c9cef53daedc8444fc1992035555edf4fb6f8347926025fc2a7d95。命令跑通；真实文字部分提取；自动视觉证据不足以确认通过或拒绝。未读取 references。
- 错根收据整次退出 1，root_digest_mismatch，未产生请求的输出。混合输入顺序为无清单条目、缺图、损坏图、正常真实单元：退出 1，共 3 行预测、1 条缺失。无条目仅记轨迹；缺图和坏图分别写合法 material_access_error、image_decode_or_ocr_failed；最后一个单元 completed。
- 从 replica 作为工作目录、其独立 tasks.jsonl 和 assets 复跑，退出 0。除 trace_id、latency_ms，其余输出字段及 evidence 相同。仍使用原桌面的官方公开协议文件、同一安装及收据，未验证跨机。公开 B001 批次退出 0。3.0 完成 10、错误 0、缺失 0、无效 0；3.1 完成 10、错误 0、缺失 0、无效 0。
- 独立重读发布文件，按原始输入逐行调用冻结 A1 validate_semantics，expected_artifact_version 从实际 manifest 获取。核对完整根与预存收据、材料内容摘要、trace_id、重复 ID 和第二目录差异。[逐次验证摘要](../runtime/cli2-first-run/verification.json) · [单行 prediction](../runtime/cli2-first-run/first/outputs/predictions.jsonl) · [首条执行轨迹](../runtime/cli2-first-run/first/outputs/predictions.jsonl.8efee949214c465c999936327f7eb386.trace.json)。
- pytest 本机专项及所选 CLI-1 回归 10 passed，退出 0，201.37 秒。命令为 .venv/Scripts/python.exe -B -m pytest -q -p no:cacheprovider --basetemp runtime/cli2-first-run/pytest-accept tests/test_cli_infer.py tests/test_cli_build.py::test_other_commands_not_implemented tests/test_cli_build.py::test_dual_build_and_actual_verified_imports tests/test_cli_build.py::test_no_root_pin_no_load tests/test_cli_build.py::test_cli_load_matches_both_registered_thresholds。90 mm 为构造 facts 集成测试，使用双版本构建、load、实际版本映射、冻结引擎和输出校验，断言 3.0 pass、3.1 reject / tag_not_allowed_at_size。[pytest 输出](../runtime/cli2-first-run/pytest-accept.txt)。
- 另运行 tests/test_protocol_a1.py 的 ValidationTests 中 test_artifact_version_mismatch、test_evidence_membership、test_wrong_unit、test_reversed_bbox，共 4 passed，退出 0，0.21 秒。整库未重测。运行材料与证据在独立的 Git 忽略目录；本轮无 Git 提交或推送。

## B001-EVIDENCE-02 · 2026-12-04

- 单人离线实施。开始于 main / cdef581119ea72058a7e306cb3291b87205ad24c，上轮 CLI-2 工作区已有改动。基线保存原 20 行预测、轨迹、收据及工作区文件摘要。[基线快照](../runtime/b001-evidence-02/baseline/snapshot.json)。原预测 SHA256 为 0956fa03577516e7affe79c988a76ee7cd473092dacc6a1891b98f4d13d06fdd，交付前重核一致。
- 本轮改动为 backend/app/cli/b001_extract.py、backend/app/cli/windows_ocr.ps1、新增 tests/b001_evidence_images.ps1 与 tests/test_b001_evidence.py、项目状态与本日志。冻结的 A1、A2、B001 和既有测试无本轮改动。
- 页图标题与字段识别材料，检测包围字段的四边框，保留整页词框、局部放大 OCR、字段框及原像素分隔符框。voided=yes 要求同一记录内明确的作废文字两次读到；no 可来自明确有效标记，或在支持的单记录干净版式中由完整字段双读及整页剩余墨迹检查给出。无法确认保留 unknown。编号字符双读取一致后再检视笔画位置、宽高比与字距，真实点号保留，异常空格保留不确定性。初次图片验收发现窄数字 1 的字面留白导致日期误判，已在最终构建前修正。
- 最终专项命令为 .venv/Scripts/python -B -X utf8 tests/test_b001_evidence.py runtime/b001-evidence-02/accepted。由实际 PNG 经过三参数 infer，逐行对原始任务及清单版本验行并断言。异号 reject/cross_material_number_mismatch、同号 pass、作废旧证与同号有效证 pass、状态待核 ambiguous；真点号 reject/certificate_number_format、编号内印刷空格 ambiguous。含一组故意互换 role 的对照。[对照证据](../runtime/b001-evidence-02/accepted/controls/verification.json)。另运行既有 CLI 提取、重复 ID、单行故障隔离回归，3 passed，1 deselected。未跑整库。
- 收据位于 accepted/trust/build.json，目录外保存；最终产物根为 89edd152756e5fe618679dd7efce978f122def06e0f4c3832cfba6262c3950b9。公开 20 单元与上一轮按 ID、原任务及材料字节核对。新目录运行 infer 后重新计算产物根，并按实际 manifest、原任务与源页验证每条正式行。3.0 和 3.1 各完成 10，错误、缺失、无效各 0。新预测 SHA256 为 cced03faf72870c758e5a354bd96ade9ec4a4d7272e93ba9fbbdbb31d016f81b。相对基线 6 项标签变化、4 项仅首要理由变化。[逐项对照与失败材料](../runtime/b001-evidence-02/accepted/comparison.json)。未读取 references、未计分，未外发材料或提交 Git。

## B001-EVIDENCE-03 · 2026-12-04 · 本机离线载体与版本分支

- 起点为 main 的 cdef581119ea72058a7e306cb3291b87205ad24c 及已有 CLI-2/E02 工作区。对照开始前保存[基线文件及摘要](../runtime/b001-evidence-03/baseline/snapshot.json)。结束时逐文件核对 E02 原收据、输入、PNG、预测、轨迹等已归档文件，并用官方哈希工具重算 E02 和 E03 构建目录。E02 根摘要见上一项。E03 根 SHA256 为 4b4f871baefad78cb597998e2554e1939fd3ca094b4870b03fed86b51f681454。
- 命令从项目根执行：`.venv/Scripts/python -B -X utf8 tests/test_b001_carrier.py runtime/b001-evidence-03/accepted`。脚本生成 PNG、执行 build 并在产物外保存收据，随后对五张包装图和一条同图换版任务执行正式三参数 infer。旧六组和公开组输入与基线逐字节一致。另取公开 90 mm 单元原图，仅替换规则版本。三个批次从 backend 运行：`python -B -m app.cli infer --input "$d/$case/inputs/tasks.jsonl" --artifacts "$d/build" --out "$d/$case/outputs/predictions.jsonl"`。python 指项目解释器，d 为 accepted 绝对目录，case 依次取 controls、public、public-90，RULEPILOT_BUILD_RECEIPT 指向 d/trust/build.json。
- 自造 PNG 以明确的记录状态文字双读确认有效；包装与附签框分别定位。90 mm 连线贯通两框，3.0 pass/requirements_satisfied、3.1 reject/tag_not_allowed_at_size。遮挡的像素区为 [613,437,685,496]，ambiguous/tag_connection_unknown；可见两自由端及空隙 [616,464,675,472]，reject/tag_detached。150 mm 对照文字完全相同，标签在框内且贴标说明双读一致时通过；框外且无连接时 ambiguous/label_carrier。
- 公开 90 mm 的 uacad3509c7458635ad08e059c417da11 原版为 3.1。包图 m547268f34146a97385279f9db9f1b0d6 第 1 页连线区 [550,317,670,344]。包、证两份记录的必需字段双读一致且整页墨迹通过原有检查，各有 6 个残留像素。原版拒绝；仅切换到 3.0 后通过。两个独立运行的全部 facts 及两张 PNG 内容摘要相同。换版试验单列，不计入公开 20 条。
- E02 六组原图复跑：same、superseded 从 pass/requirements_satisfied 转为 ambiguous/label_carrier，原因是旧图没有独立可定位的包装外框。两组均未触发异号拒绝。different、uncertain、printed-dot、printed-space 保持原标签和首要理由。沿用旧样张，更新这两项专项测试预期；新增 onbox 作为有空间关系的正例。
- 公开原任务各版 10/10 completed，错误、缺失及契约无效各 0。3.0 为 3 pass / 3 reject / 4 ambiguous；3.1 为 2 pass / 4 reject / 4 ambiguous。4 行的标签与首要理由均变化，均由 void_state_unknown 转为尺寸拒绝或满足要求。另有 14 行只更新了正式 evidence，2 行完全保留原 evidence。各单元、材料、页码与前后证据见[逐行对照](../runtime/b001-evidence-03/accepted/comparison.md)及[复核清单](../runtime/b001-evidence-03/accepted/verification.json)。新 20 行文件 SHA256 为 2c465df88c88d9a65d94807898135e3c9d10307e3505c2ddc0985fe894145586。
- 失败范围：公开包图 mf2fc1e47aed77429889d3a2dc8cfc4f8 第 1 页的型号被灰块覆盖，整页仍有 5061 个未解释像素；保留 voided=unknown。两张只含材料编号的记录也未满足完整字段双读条件。工作范围限于平面、高对比、可定位矩形边界的单记录示意图和近水平连接；复杂实拍版面尚无验收。未读取参考答案、未计分。
- 离线复核命令 `.venv/Scripts/python -B -X utf8 runtime/b001-evidence-03/verify.py` 退出 0，逐行复核 33 条预测的原任务、清单版本、轨迹与材料摘要，以及两个换版对照的完整 facts。
- 独立临时目录重跑 pytest：`tests/test_b001_evidence.py tests/test_b001_carrier.py` 共 2 passed，256.12 秒。另跑 `tests/test_cli_infer.py -k "ocr_field_positions or duplicate_units or unit_failure"`，3 passed，1 deselected，0.49 秒。两次退出均为 0。测试范围为本次专项及上述 CLI 回归。

## ANNOTATE-B001-01 · 2026-12-04 · 离线完整行标注

- 开始时 main 为 cdef581119ea72058a7e306cb3291b87205ad24c。[初始工作区和摘要](../runtime/annotate-b001-01/baseline.json)记录了 CLI-2、E02、E03 的未提交工作。工单来自本轮聊天。公开输入仅使用标注样例 inputs 下的任务、目标及任务指向的六张 PNG。未读取参考输出、未评分。
- 最终收据保存在 release/trust/build.json，根 SHA256 为 f9d33885f710d3fac07bf71b315ceb23dd112422b4e5290dc6135256549bacae。构建命令为从 backend 执行项目解释器的 `-B -m app.cli build --rules <官方包>/01_规则包/基础规则版本.jsonl --config <release>/trust/config.json --out <release>/build`。运行时以 RULEPILOT_BUILD_RECEIPT 指向该外部收据。初期 OCR 开发构建在本工单上一级目录，与最终构建分开。封存后复算了新根及 E03 原根，另核对 E03 收据、公开输出与 verification.json 的基线摘要。
- 正式命令为 `-B -m app.cli annotate --input <inputs>/tasks.jsonl --targets <inputs>/targets.jsonl --artifacts <release>/build --out <public/out>/annotations.jsonl`，退出 0，3 行、0 执行错误。逐行合规校验、实际参数、输入、输出与 trace 摘要见[封存清单](../runtime/annotate-b001-01/public/out/public-seal.json)。结果 SHA256 为 43fffdaa02d3744ebc9e9d4c003b3c7d92092e5220bb206c8cb919d357732dfd。之后从同一产物独立 infer，全部三组 facts、标签、首要理由、版本一致。
- 三个公开目标均为第 1 页，原图 1440×1080，坐标使用左上、右下像素。1：型号：EDU-753，value，ambiguous/label_carrier，框 [172,208,397,235]。2：型号旁灰色实心遮挡区，unreadable/null，ambiguous/void_state_unknown，框 [266,203,395,242]。3：材料编号：QLAB-75382，invalid_value，reject/label_number_format，框 [251,341,595,370]。已查看原图及三张叠框；遮挡后面的字符未知。框、逐材摘要、OCR 原文及标签轨迹见[复核清单](../runtime/annotate-b001-01/verification.json)。
- 自造多材料任务的第 2 页为 Lamp 82 和五位编号，第 5 页为型号遮挡和合法六位编号。四项同一整单 reject，字段状态依次为 value、invalid_value、unreadable、value。IoU 为 1.0000、0.9971、1.0000、0.9972；保持文字不变改指另一行时结构仍合法、IoU 为 0。[已知框与测量](../runtime/annotate-b001-01/images/iou.json)。另一个六目标批次退出 1，写出一条成功标注；错页、无此材料、无此任务、图片读取失败、无法定位字段名五项分别登记。
- E03 图片经新产物重新 infer。[正式三行](../runtime/annotate-b001-01/regression/out/regression.jsonl)及[仅换版本的一行](../runtime/annotate-b001-01/regression/out/replay.jsonl)证实同一对公开 90 mm PNG、相同 facts，3.0 pass、3.1 reject/tag_not_allowed_at_size；150 mm 相同文字的框内 pass、框外 ambiguous/label_carrier。
- 实际批次命令及参数由 runtime/annotate-b001-01/run.py 保存到各 out/*-seal.json。离线复核命令为 `.venv/Scripts/python -B -X utf8 runtime/annotate-b001-01/verify.py`，退出 0。快速用例 14 passed、47 deselected，涵盖边界拒收、执行器异常、CLI 占位及 infer 既有用例。标注限能在单记录页定位并核实的型号或材料编号完整行；两个 OCR 读数都定位不到字段时返回诊断。Windows 文本写入把本轮改动的若干 CLI Python 文件换成了 CRLF；收据绑定的是最终源文件字节，审查逻辑差异可用 git diff --ignore-space-at-eol。
- 另在独立临时目录执行 `.venv/Scripts/python -B -m pytest -q -p no:cacheprovider tests/test_cli_annotate.py --basetemp runtime/annotate-b001-01/pytest`，当时收集 9 项，全部通过，76.65 秒。随后加入的执行器故障测试计入上述 14 项快速测试。

## B001-CARRIER-04 · 本机专项及公开开发集一次评估

- 以 [B001-PUBLIC-EVAL-01](../runtime/b001-public-eval-01/公开成绩单.md) 为对照。[开工状态](../runtime/b001-carrier-04/baseline.json)记录 Git HEAD、未提交文件、原提取器和旧预测摘要。只看公开输入、图片和推理轨迹时，四张 label_carrier 页均有字段框和资料页外框；页眉、运输记录等也在同一资料版面上，未能识别独立包装表面。
- 本轮生产改动限于 b001_extract.py。在单记录平面图上，以外包装字样定位候选色块，要求四边连续、面内外色差可测、资料标题位于面外；标签框完全在包装面内，框中的贴标或印制文字需双读。区域证据包含材料、源页、包装面、包装字样、标签框及放置说明。有些浅色版面引起 Windows OCR 字框偏移，符合条件时在同页双倍尺度复读，保留原始词框，再按现有字段、剩余墨迹及状态条件核验。补读的型号更正要求独立记录裁切读数一致。附签连线和作废状态阈值未改。
- 五张自造 PNG 的用途和预期先于实现定义。两个构建分别运行正式 infer。粘贴与印制正例原均 ambiguous/void_state_unknown，新版均 pass/requirements_satisfied，两张均双读明确有效状态。粘贴图第 1 页包装像素框 [62,145,1468,810]、标签框 [281,311,849,652]；两条边对应的灰度值为 231 和 255。框外同文字、难分背景的外框、边界遮挡三图均保留载体未知。框外图仍有 1088 个未解释像素，后两图的外包装文字未能绑定到独立表面，三者最终首要理由均为 void_state_unknown。五图无误拒、误放或执行错误。[证据及输出](../runtime/b001-carrier-04/controls.json)。
- 共复跑 14 条旧图预测。E03 自造与公开两对 90 mm 图均在仅切换版本时保持相同 facts，3.0 通过、3.1 因 tag_not_allowed_at_size 拒绝；原 150 mm 框内通过、框外 label_carrier，遮挡 tag_connection_unknown，断开 tag_detached。六组旧编号对照均与上轮标签和理由相同，superseded 的旧证 yes、新证 no，未触发跨材料异号拒绝。
- release/build 的新根 SHA256 为 94c5403a6f89a861787e2ddc0d29ebb31e84f27a8ee7d8f59e616ecf1b85e0b7，外部收据位于 release/trust/build.json。新根先后用于对照与公开 20 条 infer / 三目标 annotate。核验原始任务、版本、源页及摘要后封存。封存预测 SHA256 为 e0314dcc9b8205fbc2e7519792a15e8deab422ea1c5c39c3ea1990755c8252f4，三行标注 SHA256 为 43fffdaa02d3744ebc9e9d4c003b3c7d92092e5220bb206c8cb919d357732dfd。[封存记录](../runtime/b001-carrier-04/prediction-seal.json)。
- 正式命令保存在 runs 下各批次 command.json。从项目根运行 `.venv/Scripts/python -B -X utf8 runtime/b001-carrier-04/verify_controls.py` 核对对照，seal.py 封存。独立评分命令为 `.venv/Scripts/python -I -B -X utf8 runtime/b001-carrier-04/score_offline.py --official "C:/Users/lenovo/Desktop/O2_AI商品审核官_资料包"`，固定一次评分，退出 0。compare.py 对照已封存的两次结果。公开 3.0、3.1 各 7/10 联合正确，各自 A=0.70、U=6/9、Q=0.69，误放和误拒均为 0；每版两个可通过和一个应拒绝单元输出不确定。error、invalid、missing 均为 0。公开任务的标签、适用性、首要理由与基线相同。[前后指标](../runtime/b001-carrier-04/comparison.json)。
- 标注联合通过仍为 1/3。目标 1 的标签仍为 ambiguous，框 [0.119444,0.192593,0.275694,0.217593]，IoU=0.510504，整单标签未匹配。三行标注均逐字段与基线相同。建议保留候选；受控平面图有收益，公开 20 单元未观察到改善或回退。质感复杂、透视变形、缺少文字或面边不可确认的实拍仍无通过证据。
- 独立目录执行 `.venv/Scripts/python -B -m pytest -q -p no:cacheprovider tests/test_b001_surface.py --basetemp runtime/b001-carrier-04/pytest-surface`，1 passed（91.31 秒）。既有 CLI/标注边界与执行器故障选测 12 passed、2 deselected（0.53 秒）。两次退出 0。

## GitHub 协作交接验证

2026-12-05，从本地 Git 暂存区以 Windows 换行转换开启的设置导出副本，复用本机 Python 环境，官方规则和协议从仓库外的只读资料包取得。

- 离线启动清单覆盖 71 个项目文件（含 65 个构建指纹）和 12 个官方文件。在干净副本执行 README 中的启动检查，B001 3.0 构建、infer、annotate 及使用自造真值的 quality evaluate 均退出 0。[本机验证收据](../runtime/gh-b23b1aac-bootstrap/evidence/verification.json)
- R010 首次复跑发现 evidence 在新检出仓库中缺少临时文件父目录。修复目录初始化后，在第二份新导出副本运行 `python -B -m pytest -q -p no:cacheprovider evaluation/tests/test_evidence_r010.py`，1 项通过。5 张图片、任务和预测均对回封存摘要，测试覆盖原始 15 条证据和 5 组反例。[夹具摘要](../evaluation/tests/fixtures/r010/sha256.json) · [本机结果](../runtime/gh-c16bb857-r010/test_sealed_predictions_and_co0/checks.json)
- 本机现有前端依赖下，在 frontend 运行 `node --test tests/*.test.js`，275 通过、0 失败、0 跳过。本次仅做交接专项，整库回归仍以对应历史记录为准。

## BUILD-CAPACITY-REVIEW-01 与 PUBLIC-QUALITY-BASELINE-01 · 2026-12-05

两线从 Git 提交 `f57e3a9` 起步。容量改动在活动源码中实施，公开质量基线在 Git 导出的独立副本运行。官方资料包仅作输入，使用本机现有 Python、Windows OCR 与官方离线评分器。

- **公开质量。** 选 12 个公开任务所需版本构建一次，64 个唯一单元正式推理一次，另跑 3 个标注目标。核对外部收据、清单、各条目、版本和源页以后封存，再由独立进程读取公开参考。联合正确 56/64（B001 两版各 7/10，进阶 42/44），微平均 Q 为 0.866346。无缺失、无无效、无执行错误。标注联合通过 1/3。分规则数据与八个错例见[公开成绩单](PUBLIC_QUALITY_BASELINE_2026-12-05.md)。
- **整包复核。** 修复前 22 个规则版本在预提交时已有 177 个文件，超过原 128 文件上限。修复后生成 178 文件的完整产物，22 项显式加载核对真实执行器。新整包根 `f9df7ea5e0596258fd880cf193d1c8af750a12b4f8d1275f216388cf0ae63fb8`。同一套 64 条任务和 3 个标注目标用新包复跑，全部业务字段一致，全部新预测均匹配新包清单版本。[逐条加载](../runtime/build-capacity-a-01/selectors.json) · [公开集前后比较及摘要](../runtime/public-quality-f57e3a9-mx9ulx2e/full-package-check/comparison.json) · [容量专项](work-orders/BUILD-CAPACITY-REVIEW.md)。

## ITERATE-BASE / NOCHANGE / CHANGE 与 B001 材料复核 · 2026-12-05

从容量修复后的工作区启动，本机锁定含两种提取模式的同一份源码、22 个执行组合和固定依赖。修复任务、反馈及边界图片为自造。官方公开参考仅在基线及候选输出封存后用于独立评估。正式命令和收据路径见[本轮实施与验证](work-orders/ITERATE-DESIGN-DRAFT.md)。

- 两个 B001 版本分别采纳同图可核实的建议，从作废状态未知变为确认型号缺失。另各有 1 条建议被拒绝或待澄清。两次独立运行产生 179 份完全相同的文件，新根为 `5440b63f3bbc4f6da7377c083841cd725fb40c36c20cda7b576de002c176b2e8`。[决定与证据](../runtime/iterate-b001-verified-mx9w7qrq/candidate/iteration_report.json) · [确定性复核](../runtime/iterate-b001-verified-mx9w7qrq/determinism.json)。
- 公开审核联合正确由 56/64 提至 58/64，公开微平均 Q 由 0.866346 提至 0.899760。公开样例新增联合错误 0；标注 1/3。10 条自造边界对照业务输出无差异。切回基线收据后，两条修复任务重现原预测、版本和根。[完整成绩及回滚](../runtime/iterate-b001-verified-mx9w7qrq/scores.json)。
- 首次专项发现构建收据内的元组不能进入严格 JSON，以及配置加载早于原产物布局校验。修订后重新锁定生产字节并重建基线。最终 iterate 与容量专项共 12 项通过；干净部署的原 B001 构建、推理、标注及 quality 评估通过。[专项结果](../runtime/iterate-b001-verified-mx9w7qrq/iterate-tests.xml) · [启动验证](../runtime/iterate-b001-verified-mx9w7qrq/bootstrap/evidence/verification.json)。
- 在评估数据被独占锁定时，五类入口中的业务侧 build、load、infer、annotate 以及正式 no_change iterate 均完成，评分输入摘要保持一致。[隔离测试](../runtime/iterate-b001-verified-mx9w7qrq/eval-isolation.xml)。

## B001-CARRIER-RECHECK-01 · 2026-12-05

核对四个公开错例、每例一张包装页和一张配套证明页，以及 B001 3.0/3.1 第 2 项。四项申报最长边都是 150 mm，分别超过 100/80 mm 门槛，均须确认标签印制或粘贴在外包装上。包装页白框内可读型号和材料编号；页标题为“包装资料 / 正面”，同一大框内还有运输记录。各自的证明页使用相似的资料外框与字段框。现有可见内容可以定位字段，标签与包装面的关系仍缺少可单独核实的依据。总则认可模拟实拍角色及可见几何。此处待厘清的是资料页白框是否有约定的载体含义。

| 官方示例 | 版本 | 包装原图（均为源页 1） | 公开讲解 |
|---|---|---|
| 1 | 3.0 | [ua9df5148](../../O2_AI商品审核官_资料包/03_公开开发集/inputs/assets/s150bf7006660a226550fbfe13b9ed6a8/f7aadf5715813b4428ce08d7f36288421.png) | 全部要求满足 |
| 2 | 3.1 | [u30afcc84](../../O2_AI商品审核官_资料包/03_公开开发集/inputs/assets/s1de09620c4950c59be598982b341de7f/f1996ea8c256def5b851ce041cb51064d.png) | 全部要求满足 |
| 13 | 3.0 | [u1e7f62eb](../../O2_AI商品审核官_资料包/03_公开开发集/inputs/assets/s6a46ea1d4548765fd687c27ce8236002/f7181f3a0596a682a1514bdccb85e7969.png) | 审核日等于截止日，闭区间包含端点 |
| 14 | 3.1 | [udd7ef1fe](../../O2_AI商品审核官_资料包/03_公开开发集/inputs/assets/s39f2c6fc3b64836e3dfb0bf4be04377e/f882a11fac3de1753c86d1f9cb1c91e60.png) | 审核日等于截止日，闭区间包含端点 |

同一候选用正式 infer 复跑上述四项及五个既有自造载体对照。九项均产出有效行，执行错误、缺失均为 0。公开四项均为 ambiguous / label_carrier；独立包装面内粘贴和印制两例通过；字段框位于面外、仅有资料页边界、边界遮挡三例保持不确定。[逐项字段、区域及复跑命令](../runtime/b001-carrier-recheck-mx9wnued/verification.json)。

保留原提取策略；公开参考的四个 pass 继续计作错例。本轮未重跑全部 64 项，最近一次完整成绩为 58/64。建议向组织方澄清：在 150 mm 的模拟包装正面，若只给出含两个字段的白框，是否足以视为标签印制或粘贴在外包装上？若足以，哪些可观察条件可区分包装表面与普通资料页？

## 第一轮三窗口集成 · 2026-12-05

- F03 的五个新增执行器逐个构建、显式加载，并用真实图片执行。合并后 27 个版本组成同一构建。173 个 F03 自造样本中 152 个标签符合预期，其余 21 个输出不确定。[F03 集成与逐项收据](work-orders/F03-INTEGRATION-REVIEW.md)
- R005 清晰主视图现输出 pass/applicable。B001 对模拟包装正面同框证据采用限定解释，另修正遮挡区标注。上一轮候选 58/64，本轮基线 61/64，本轮候选 63/64；三项标注联合通过。14 个载体控制通过，10 个自造保护输入两版业务输出相同。[依据、限制及逐项比较](work-orders/QUALITY-ROUND-01.md)
- 浏览器可定位两个坏行并保留 60 个有效成员。API 真实构建 R005 后重启服务，重复请求未新增任务，随后续跑 R010。独立失败样例验证幂等重试、中断待核实及损坏隔离。[浏览器](../runtime/round-one-ui/browser-result.json) · [重启前后](../runtime/round-one-workbench/batch.json) · [工作台专项](../runtime/round-one-workbench/pytest.xml)
- 本机发布演练使用 2 个独立构造且有预期的反馈输入和 64 个有公开标签的回归输入。基线与候选反馈联合正确由 0/2 到 2/2，公开回归由 61/64 到 63/64，无新增联合错误。基线→候选→基线的选择均在独立产品进程中绑定实际运行根，候选和回滚分别复测了 infer 与 annotate。[逐次结果及选择修订号](../runtime/round-one-workbench/version-selection.json)
- 清洁目录验收发现离线安装清单缺少 feedback.schema.json，已按固定摘要补齐，并把真实 no_change 反馈路径加入默认部署检查。全新目录中的五类命令通过。[干净启动](../runtime/round-one-five-commands/evidence/verification.json)
- Chrome 中实际点击激活、刷新、回滚及再次刷新，页面与持久化选择一致。最终为基线、修订号 4。本机前端 279 项测试通过且生产构建成功，工作台 19 项专项通过。[浏览器切换](../runtime/round-one-ui/browser-selection.json) · [工作台最终专项](../runtime/round-one-workbench/verified-pytest.xml)

## 2026-12-05 · F04-MAIN-INTEGRATION-02

两组候选合入本地工作区，整包 32 个条目，五条新增规则显式加载成功。F04 对照 39/39，公开审核 63/64、标注 3/3，与上轮候选的公开业务结果相同。R060 实验造成一项新增误拒，保留原实现。进阶覆盖更新为 30/60。[F04 集成验收](work-orders/F04-MAIN-INTEGRATION-02.md)

## 2026-12-05 · F05-MAIN-INTEGRATION-03

37 条目整包包含 B001 双版和 35 条进阶规则。F05 新增五条逐条单建、加载，整包专项 53/53，另有 9 个声明及缺图边界通过。原 R026 的 10 个专项输出与封存结果一致。公开审核 63/64，标注 3/3。公开结果与上一候选一致，进阶规则覆盖 35/60。[F05 整包验收](work-orders/F05-MAIN-INTEGRATION-03.md)

## 2026-12-05 · F06-MAIN-INTEGRATION-04

F06 新增五条均完成单建、加载和整包推理。本组专项 49/49，主控独立版式 9/9。37 条目扩为 42 条目。R035 既有专项 12 项及公开审核和标注逐项对照，业务输出与先前一致。公开审核联合正确 63/64，公开标注 3/3。 本地恢复点 1022f15 的 96 个固定输入已逐一核验。[F06 验收与交付演练](work-orders/F06-MAIN-INTEGRATION-04.md)

## 2026-12-05 · F07-MAIN-INTEGRATION-05

F07 新增五条逐条单建、加载，47 条目整包专项 53/53，主控独立版式 13/13。既有 R041 的 11 个专项输出与封存结果一致。公开审核 63/64，标注 3/3。[F07 整包验收](work-orders/F07-MAIN-INTEGRATION-05.md)

## 2026-12-05 · F08-MAIN-INTEGRATION-06

F08 新增五条逐条单建、加载，52 条目整包专项 56/56，主控独立版式 15/15。既有 R048 的 17 个专项输出与封存结果一致。公开审核 63/64，标注 3/3。[F08 整包验收](work-orders/F08-MAIN-INTEGRATION-06.md)

## 2026-12-05 · F09-MAIN-INTEGRATION-07

F09 新增五条均经单建、加载和图片推理验证。57 条目整包专项 57/57，主控独立版式 13/13。R050 的 19 个专项和 8 个公开单元均保持原有业务输出。公开审核 63/64，标注 3/3。[F09 整包验收](work-orders/F09-MAIN-INTEGRATION-07.md)

## 2026-12-05 · F10-MAIN-INTEGRATION-08

全部 60 条进阶规则及 B001 两版已同包构建。F10 专项 63/63，独立复测 14/14；公开审核 63/64，标注 3/3。[F10 整包验收](work-orders/F10-MAIN-INTEGRATION-08.md)

## 2026-12-05 · F03-MAIN-QUALITY-09

F03 历史图片联合复测从 152/173 提升至 172/173，20 项过度不确定得到纠正。保留的 1 项为 R018，名称行远端实心点的性质无法确认。[F03 质量复验](work-orders/F03-MAIN-QUALITY-09.md)

## 2026-12-05 · 工作台与本地交付

工作台已在本地提交 5970248 接入进阶规则原文追溯。前端 280 项测试、两项批次测试及生产构建通过。本地交付入口封装该提交和 F03 已验证产物，读回核对 62 个版本、64 项公开审核、3 项标注及完整清单的 609 个文件。[交付说明](../scripts/local-delivery/README.md) · [交付记录](../runtime/release-main-12/delivery.json)

## 2026-12-05 · BUILD-PERF-MAIN-11

锁定文件读取按照句柄实际长度分配缓冲。主控完成 62 条目重建、331 项业务输出对比和本机干净目录抽验。[核验收据](../runtime/build-perf-main-11/verification.json) · [部署收据](../runtime/build-perf-main-11/bootstrap/evidence/verification.json)

## 2026-12-05 · RELEASE-MAIN-15

全量迭代从 499 文件基线生成 500 文件候选，审核 60 行进阶台账及条目摘要，双版配置另行验证无变化候选的活动推理和回滚。对冻结版本运行独立十类整单，联合正确 1/30。两个来源的本机 HTTP 健康检查经独立端口通过；对原整库的 6 个路径红项保留现状，其中一个目录 ACL 断言仍需核实。主控的构建容量、迭代、版本选择专项 18 项通过。[完整产物](../runtime/release-fullroot-15/HANDOFF.md) · [任务单](work-orders/RELEASE-MAIN-15.md) · [整单分析](WHOLE_CASE_BLIND_15.md)

后续复核：从提交 `b4fa389` 导出源码，在本机独立目录重建 62 条目，得到相同产物根。331 项业务输出逐项一致，公开审核联合正确 63/64，标注 3/3；新交付包 610 个受清单约束的文件全部校验通过。离线启动检查及 quality、evidence 两个插件实跑通过，B001 规则矩阵 166 项通过。目录 ACL 原断言在 Windows 本机临时目录、原生编码下复跑通过且无警告。历史路径红项中其余 5 项本轮未复验。[331 项核对](../runtime/release-main-15/full/verification.json) · [干净目录收据](../runtime/release-main-15/clean/evidence/verification.json) · [ACL 复验](../runtime/release-main-15/acl-native-locale.xml)

工作台批量构建、重试、插件、导出以及 F02 和 R007 组合专项 60 项通过。R007 隔离候选冻结后，第二批 15 单中基线与候选均仅正确转人工 4 单，未增加确定案例的命中。主控保留原业务版本，保存独立题包、结果和图册。[60 项收据](../runtime/release-main-15/workbench.xml) · [盲测与收据归档](../runtime/release-main-15/RulePilot-盲测与收据.zip)

## 2026-12-05 · VISION-PILOT-17

完成经授权的 12 次 DeepSeek 视觉请求。首批 8 单与 2 单独立确认分别封存。裁决在本机，离线复算确认组两个结果，除本地耗时外所有字段一致。默认基线在确认组的批次失败保留原记录；R047 的首页限定已在试点适配器纠正。[评估](VISION_PILOT_17.md) · [回放入口](../evaluation/vision_pilot/README.md)

## 2026-12-05 · VISION-LOC-18

独立新题默认 CLI 2/6，视觉试点 6/6。冻结 OCR 在 7 张有参考框的材料中没有新增定位命中；揭晓后局部放大实验新增 2 个。8 次请求已使用，后续复验均离线。两张历史确认材料未新增定位命中。单独的声明值反事实检出了多材料误拒。[评估与收据](VISION_LOC_18.md)

## 2026-12-05 · CARRIER-19

完成 4 次新图视觉请求。已知反例 1/2 → 2/2，独立新题 4/4 → 4/4，显式注入错认后 2/4 → 2/4。55 个试点专项检查通过；默认流程保留。[证据与复验](CARRIER_19.md)
