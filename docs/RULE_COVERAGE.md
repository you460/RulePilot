# RulePilot 规则覆盖台账

## 当前截面 · 2026-12-05 · F03 质量复验

F03 历史图片联合复测从 152/173 提升至 172/173，20 项过度不确定得到纠正。保留的 1 项为 R018，名称行远端实心点的性质无法确认。[F03 质量复验](work-orders/F03-MAIN-QUALITY-09.md)

**60 条进阶规则均已登记并完成正式推理，F01 至 F10 各 6/6。** B001 两个版本另计。

全部 60 条进阶规则及 B001 两版已同包构建。F10 专项 63/63，独立复测 14/14；公开审核 63/64，标注 3/3。[F10 整包验收](work-orders/F10-MAIN-INTEGRATION-08.md)

F09 新增五条均经单建、加载和图片推理验证。57 条目整包专项 57/57，主控独立版式 13/13。R050 的 19 个专项和 8 个公开单元均保持原有业务输出。公开审核 63/64，标注 3/3。[F09 整包验收](work-orders/F09-MAIN-INTEGRATION-07.md)

F08 新增五条逐条单建、加载，52 条目整包专项 56/56，主控独立版式 15/15。既有 R048 的 17 个专项输出与封存结果一致。公开审核 63/64，标注 3/3。[F08 整包验收](work-orders/F08-MAIN-INTEGRATION-06.md)

F07 新增五条逐条单建、加载，47 条目整包专项 53/53，主控独立版式 13/13。既有 R041 的 11 个专项输出与封存结果一致。公开审核 63/64，标注 3/3。[F07 整包验收](work-orders/F07-MAIN-INTEGRATION-05.md)

F06 新增五条均完成单建、加载和整包推理。本组专项 49/49，主控独立版式 9/9。37 条目扩为 42 条目。R035 既有专项 12 项及公开审核和标注逐项对照，业务输出与先前一致。公开审核联合正确 63/64，公开标注 3/3。[F06 验收与交付演练](work-orders/F06-MAIN-INTEGRATION-04.md)

上一轮 37 条目整包包含 B001 双版和 35 条进阶规则。F05 新增五条逐条单建、加载，整包专项 53/53，另有 9 个声明及缺图边界通过。原 R026 的 10 个专项输出与封存结果一致。公开审核 63/64，标注 3/3。[F05 整包验收](work-orders/F05-MAIN-INTEGRATION-03.md)

F04 集成时 32 条目同包构建。F04 新增五条显式加载成功，39 项自造对照全部符合预期。公开审核 63/64、公开标注 3/3，与上一候选逐项比较，结论及证据相同。[F04 集成验收](work-orders/F04-MAIN-INTEGRATION-02.md)

上一轮 F03 的 27 个登记版本同包构建。F03 的 173 个自造图片单元全部执行完成，预测版本、源图摘要、任务及材料页逐条回查。152 个单元标签符合预期，另 21 个应能判断的单元给出 ambiguous，未见错误的确定结论。147 个既有单元的业务输出、字段事实和材料观察均与封存记录相同。R018 的 26 个单元与先前实验逐项比较，结论、适用性及两个字段状态均无差异，[其中 5 个本可判断的单元仍为 ambiguous](../runtime/f03-main-integration-01/quality.json)。[整包收据](../runtime/f03-main-integration-01/full/trust/build.json) · [观察复核](../runtime/f03-main-integration-01/observation-comparison.json)

### 公开集与构建范围

按原始 audit_unit_id 去重，64 个公开单元中 B001 3.0、3.1 各 10 个，进阶 44 个。进阶每族有一个公开代表，其中 R050 有 8 个单元，其余九个代表各 4 个。专项预测、PUBLIC-64 首轮和复跑分别对回同一组 ID；同一 ID 只计一次。[公开输入](../../O2_AI商品审核官_资料包/03_公开开发集/inputs/audit_inputs.jsonl) · [两轮逐组核验](../runtime/public-64-replay-01/863a03cf-37cf-4458-a7d1-eab2bbc0a389/verification.json)

PUBLIC-64 使用同一根摘要 `12f469c7a91f393fbd86b1d5b12f660490fe637ceb07ba1949a3c6b4a72bf469`，12 个条目包括 B001 两版和 10 个进阶代表。两轮各 64 条、93 个材料观察；缺失、多余、重复、无效及执行错误均为 0。两轮间以及与当时历史封存对比，标签、适用性、理由、证据均无业务差异。该次封存时另有 10 个已实现 ID 的图片执行证据来自各自专项。该次 PUBLIC-64 复跑仅核对版本、结构和一致性。后续公开质量另见[成绩单](PUBLIC_QUALITY_BASELINE_2026-12-05.md)。历史 B001 评分只归属下方历史截面注明的构建。

### 逐规则核对

每行对应一个官方 ID，官方版本均为 3.0。“登记”列核对当前执行版本；“图像”计专项主输出中已完成、版本匹配且可用 trace_id 关联到非空材料观察的预测行数，分母为该规则在所列主输出的行数。无材料观察的行保留在分母。各自造任务集规模不同。“公开”给出已完成 / 公开唯一输入；0/0 表示该规则没有公开单元。未知表示缺相应运行证据。

[官方 60 条定义](../../O2_AI商品审核官_资料包/01_规则包/进阶规则60条.jsonl) · [当前登记与核验加载](../backend/app/cli/runtime.py) · [正式 infer 分派](../backend/app/cli/infer.py)

| ID | 族 | 判定实现 | 登记 | 构建 / 加载 | 自造图像 | 公开 | 专项依据 |
|---|---|---|---|---|---:|---:|---|
| R001 | F01 | [evaluate](../backend/app/rules/r001.py) | 3.0 | 单建 / 已加载 | 11/13 | 0/0 | [清单](../runtime/adv-f01-boundary-tag-01/final/build/artifact_manifest.json) · [命令](../runtime/adv-f01-boundary-tag-01/final/commands.jsonl) · [轨迹](../runtime/adv-f01-boundary-tag-01/final/out/predictions.jsonl.7d2067cd0f0340b5bb1168955aa7c404.trace.json) · [单建](../runtime/single-rule-replay-07/R001/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R001/verification.json) |
| R002 | F01 | [evaluate](../backend/app/rules/r002.py) | 3.0 | 单建 / 已加载 | 12/12 | 0/0 | [清单](../runtime/adv-f01-faces-source-01/verified/build/artifact_manifest.json) · [命令](../runtime/adv-f01-faces-source-01/verified/commands.jsonl) · [轨迹](../runtime/adv-f01-faces-source-01/verified/out/predictions.jsonl.7200d8171a2d44b6b313da9dc87cafc0.trace.json) · [单建](../runtime/single-rule-replay-07/R002/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R002/verification.json) |
| R003 | F01 | [evaluate](../backend/app/rules/r003.py) | 3.0 | 单建 / 已加载 | 12/12 | 0/0 | [清单](../runtime/adv-r003-pages-01/verified/build/artifact_manifest.json) · [命令](../runtime/adv-r003-pages-01/verified/commands.jsonl) · [轨迹](../runtime/adv-r003-pages-01/verified/out/predictions.jsonl.185ea0abbe104b82a31378b5f2a5c0b4.trace.json) |
| R004 | F01 | [evaluate](../backend/app/rules/r004.py) | 3.0 | 单建 / 已加载 | 9/11 | 0/0 | [清单](../runtime/adv-f01-boundary-tag-01/final/build/artifact_manifest.json) · [命令](../runtime/adv-f01-boundary-tag-01/final/commands.jsonl) · [轨迹](../runtime/adv-f01-boundary-tag-01/final/out/predictions.jsonl.7d2067cd0f0340b5bb1168955aa7c404.trace.json) · [单建](../runtime/single-rule-replay-07/R004/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R004/verification.json) |
| R005 | F01 | [evaluate](../backend/app/rules/r005.py) | 3.0 | 单建 / 已加载 | 9/9 | 4/4 | [清单](../runtime/adv-r005-shared-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r005-shared-01/release/commands.jsonl) · [轨迹](../runtime/adv-r005-shared-01/release/synthetic/out/predictions.jsonl.7e318e6d7599451a834a4f940dc1d94e.trace.json) · [公开](../runtime/adv-r005-shared-01/release/public/out/predictions.jsonl) |
| R006 | F01 | [evaluate](../backend/app/rules/r006.py) | 3.0 | 单建 / 已加载 | 14/14 | 0/0 | [清单](../runtime/adv-f01-faces-source-01/verified/build/artifact_manifest.json) · [命令](../runtime/adv-f01-faces-source-01/verified/commands.jsonl) · [轨迹](../runtime/adv-f01-faces-source-01/verified/out/predictions.jsonl.7200d8171a2d44b6b313da9dc87cafc0.trace.json) · [单建](../runtime/single-rule-replay-07/R006/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R006/verification.json) |
| R007 | F02 | [evaluate](../backend/app/rules/advanced_f02.py) | 3.0 | 单建 / 已加载 | 5/5 | 0/0 | [清单](../runtime/adv-r007-first-run/shared-run/r007/artifact_manifest.json) · [命令](../runtime/adv-r007-first-run/shared-run/commands.jsonl) · [轨迹](../runtime/adv-r007-first-run/shared-run/out/predictions.jsonl.ce81deeabef246f3941c597507a13885.trace.json) |
| R008 | F02 | [evaluate](../backend/app/rules/advanced_f02.py) | 3.0 | 单建 / 已加载 | 8/8 | 0/0 | [清单](../runtime/adv-r008-first-run/release/r008/artifact_manifest.json) · [命令](../runtime/adv-r008-first-run/release/commands.jsonl) · [轨迹](../runtime/adv-r008-first-run/release/out/cases.jsonl.fbe0ca0dd50d4bd2b0702d4aa27da4aa.trace.json) |
| R009 | F02 | [evaluate](../backend/app/rules/r009.py) | 3.0 | 单建 / 已加载 | 8/11 | 0/0 | [清单](../runtime/adv-f02-identity-02/verified/build/artifact_manifest.json) · [命令](../runtime/adv-f02-identity-02/verified/commands.jsonl) · [轨迹](../runtime/adv-f02-identity-02/verified/out/predictions.jsonl.9f892f09ed0d40fc863fcb1c71307628.trace.json) · [单建](../runtime/single-rule-replay-07/R009/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R009/verification.json) |
| R010 | F02 | [evaluate](../backend/app/rules/r010.py) | 3.0 | 单建 / 已加载 | 8/8 | 4/4 | [清单](../runtime/adv-r010-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r010-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r010-public-01/release/synthetic/out/predictions.jsonl.d95eac44e4974d5bb4a1f2ffee6ac783.trace.json) · [公开](../runtime/adv-r010-public-01/release/public/out/predictions.jsonl) |
| R011 | F02 | [evaluate](../backend/app/rules/r011.py) | 3.0 | 单建 / 已加载 | 11/11 | 0/0 | [清单](../runtime/adv-f02-identity-02/verified/build/artifact_manifest.json) · [命令](../runtime/adv-f02-identity-02/verified/commands.jsonl) · [轨迹](../runtime/adv-f02-identity-02/verified/out/predictions.jsonl.9f892f09ed0d40fc863fcb1c71307628.trace.json) · [单建](../runtime/single-rule-replay-07/R011/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R011/verification.json) |
| R012 | F02 | [evaluate](../backend/app/rules/r012.py) | 3.0 | 单建 / 已加载 | 10/10 | 0/0 | [清单](../runtime/adv-f02-identity-02/verified/build/artifact_manifest.json) · [命令](../runtime/adv-f02-identity-02/verified/commands.jsonl) · [轨迹](../runtime/adv-f02-identity-02/verified/out/predictions.jsonl.9f892f09ed0d40fc863fcb1c71307628.trace.json) · [单建](../runtime/single-rule-replay-07/R012/build/artifact_manifest.json) · [三分支](../runtime/single-rule-branch-07/R012/verification.json) |
| R013 | F03 | [evaluate](../backend/app/rules/r013.py) | 3.0 | 单建 / 已加载 | 22/22 | 0/0 | [单建收据](../runtime/f03-main-integration-01/R013/trust/build.json) · [加载](../runtime/f03-main-integration-01/R013/load.stdout) · [单建图片推理](../runtime/f03-main-integration-01/R013/infer.stdout) · [整包样本对照](../runtime/f03-main-integration-01/quality.json) |
| R014 | F03 | [evaluate](../backend/app/rules/r014.py) | 3.0 | 单建 / 已加载 | 11/11 | 4/4 | [清单](../runtime/adv-r014-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r014-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r014-public-01/release/synthetic/out/predictions.jsonl.605e9cef60b14b72b0ead276e06ab640.trace.json) · [公开](../runtime/adv-r014-public-01/release/public/out/predictions.jsonl) |
| R015 | F03 | [evaluate](../backend/app/rules/r015.py) | 3.0 | 单建 / 已加载 | 21/21 | 0/0 | [单建收据](../runtime/f03-main-integration-01/R015/trust/build.json) · [加载](../runtime/f03-main-integration-01/R015/load.stdout) · [单建图片推理](../runtime/f03-main-integration-01/R015/infer.stdout) · [整包样本对照](../runtime/f03-main-integration-01/quality.json) |
| R016 | F03 | [evaluate](../backend/app/rules/r016.py) | 3.0 | 单建 / 已加载 | 71/71 | 0/0 | [单建收据](../runtime/f03-main-integration-01/R016/trust/build.json) · [加载](../runtime/f03-main-integration-01/R016/load.stdout) · [单建图片推理](../runtime/f03-main-integration-01/R016/infer.stdout) · [整包样本对照](../runtime/f03-main-integration-01/quality.json) |
| R017 | F03 | [evaluate](../backend/app/rules/r017.py) | 3.0 | 单建 / 已加载 | 32/32 | 0/0 | [单建收据](../runtime/f03-main-integration-01/R017/trust/build.json) · [加载](../runtime/f03-main-integration-01/R017/load.stdout) · [单建图片推理](../runtime/f03-main-integration-01/R017/infer.stdout) · [整包样本对照](../runtime/f03-main-integration-01/quality.json) |
| R018 | F03 | [evaluate](../backend/app/rules/r018.py) | 3.0 | 单建 / 已加载 | 26/26 | 0/0 | [单建收据](../runtime/f03-main-integration-01/R018/trust/build.json) · [加载](../runtime/f03-main-integration-01/R018/load.stdout) · [单建图片推理](../runtime/f03-main-integration-01/R018/infer.stdout) · [整包样本对照](../runtime/f03-main-integration-01/quality.json) |
| R019 | F04 | [evaluate](../backend/app/rules/r019.py) | 3.0 | 单建 / 整包已加载 | 8/8 | 0/0 | [加载](../runtime/f04-main-integration-02/R019.stdout) · [图片核验](../runtime/f04-main-integration-02/verification.json) |
| R020 | F04 | [evaluate](../backend/app/rules/r020.py) | 3.0 | 单建 / 整包已加载 | 9/9 | 0/0 | [加载](../runtime/f04-main-integration-02/R020.stdout) · [图片核验](../runtime/f04-main-integration-02/verification.json) |
| R021 | F04 | [evaluate](../backend/app/rules/r021.py) | 3.0 | 单建 / 已加载 | 8/8 | 4/4 | [清单](../runtime/adv-r021-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r021-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r021-public-01/release/synthetic/out/predictions.jsonl.a9b54e9cf6714dc48f6a8bdc05d9b84c.trace.json) · [公开](../runtime/adv-r021-public-01/release/public/out/predictions.jsonl) |
| R022 | F04 | [evaluate](../backend/app/rules/r022.py) | 3.0 | 单建 / 整包已加载 | 7/7 | 0/0 | [加载](../runtime/f04-main-integration-02/R022.stdout) · [图片核验](../runtime/f04-main-integration-02/verification.json) |
| R023 | F04 | [evaluate](../backend/app/rules/r023.py) | 3.0 | 单建 / 整包已加载 | 9/9 | 0/0 | [加载](../runtime/f04-main-integration-02/R023.stdout) · [图片核验](../runtime/f04-main-integration-02/verification.json) |
| R024 | F04 | [evaluate](../backend/app/rules/r024.py) | 3.0 | 单建 / 整包已加载 | 6/6 | 0/0 | [加载](../runtime/f04-main-integration-02/R024.stdout) · [图片核验](../runtime/f04-main-integration-02/verification.json) |
| R025 | F05 | [evaluate](../backend/app/rules/r025.py) | 3.0 | 单建 / 已加载 | 6/9 | 0/0 | [单建加载](../runtime/f05-main-integration-03/single/R025/load.stdout) · [整包核验](../runtime/f05-main-integration-03/verification.json) |
| R026 | F05 | [evaluate](../backend/app/rules/r026.py) | 3.0 | 单建 / 已加载 | 10/10 | 4/4 | [清单](../runtime/adv-r026-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r026-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r026-public-01/release/synthetic/out/predictions.jsonl.bae0c1809d4942dba4f0e18ea1942f0a.trace.json) · [公开](../runtime/adv-r026-public-01/release/public/out/predictions.jsonl) |
| R027 | F05 | [evaluate](../backend/app/rules/r027.py) | 3.0 | 单建 / 已加载 | 9/9 | 0/0 | [单建加载](../runtime/f05-main-integration-03/single/R027/load.stdout) · [整包核验](../runtime/f05-main-integration-03/verification.json) |
| R028 | F05 | [evaluate](../backend/app/rules/r028.py) | 3.0 | 单建 / 已加载 | 12/16 | 0/0 | [单建加载](../runtime/f05-main-integration-03/single/R028/load.stdout) · [整包核验](../runtime/f05-main-integration-03/verification.json) |
| R029 | F05 | [evaluate](../backend/app/rules/r029.py) | 3.0 | 单建 / 已加载 | 9/9 | 0/0 | [单建加载](../runtime/f05-main-integration-03/single/R029/load.stdout) · [整包核验](../runtime/f05-main-integration-03/verification.json) |
| R030 | F05 | [evaluate](../backend/app/rules/r030.py) | 3.0 | 单建 / 已加载 | 10/10 | 0/0 | [单建加载](../runtime/f05-main-integration-03/single/R030/load.stdout) · [整包核验](../runtime/f05-main-integration-03/verification.json) |
| R031 | F06 | [evaluate](../backend/app/rules/r031.py) | 3.0 | 单建 / 已加载 | 7/7 | 0/0 | [核验](../runtime/f06-main-integration-04/verification.json) |
| R032 | F06 | [evaluate](../backend/app/rules/r032.py) | 3.0 | 单建 / 已加载 | 9/9 | 0/0 | [核验](../runtime/f06-main-integration-04/verification.json) |
| R033 | F06 | [evaluate](../backend/app/rules/r033.py) | 3.0 | 单建 / 已加载 | 13/13 | 0/0 | [核验](../runtime/f06-main-integration-04/verification.json) |
| R034 | F06 | [evaluate](../backend/app/rules/r034.py) | 3.0 | 单建 / 已加载 | 9/13 | 0/0 | [核验](../runtime/f06-main-integration-04/verification.json) |
| R035 | F06 | [evaluate](../backend/app/rules/r035.py) | 3.0 | 单建 / 已加载 | 12/12 | 4/4 | [清单](../runtime/adv-r035-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r035-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r035-public-01/release/synthetic/out/predictions.jsonl.019e5f1351ca494b9b50e886aa2b93ab.trace.json) · [公开](../runtime/adv-r035-public-01/release/public/out/predictions.jsonl) |
| R036 | F06 | [evaluate](../backend/app/rules/r036.py) | 3.0 | 单建 / 已加载 | 7/7 | 0/0 | [核验](../runtime/f06-main-integration-04/verification.json) |
| R037 | F07 | [evaluate](../backend/app/rules/r037.py) | 3.0 | 单建 / 已加载 | 8/8 | 0/0 | [核验](../runtime/f07-main-integration-05/verification.json) |
| R038 | F07 | [evaluate](../backend/app/rules/r038.py) | 3.0 | 单建 / 已加载 | 10/10 | 0/0 | [核验](../runtime/f07-main-integration-05/verification.json) |
| R039 | F07 | [evaluate](../backend/app/rules/r039.py) | 3.0 | 单建 / 已加载 | 9/9 | 0/0 | [核验](../runtime/f07-main-integration-05/verification.json) |
| R040 | F07 | [evaluate](../backend/app/rules/r040.py) | 3.0 | 单建 / 已加载 | 15/15 | 0/0 | [核验](../runtime/f07-main-integration-05/verification.json) |
| R041 | F07 | [evaluate](../backend/app/rules/r041.py) | 3.0 | 单建 / 已加载 | 11/11 | 4/4 | [清单](../runtime/adv-r041-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r041-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r041-public-01/release/synthetic/out/predictions.jsonl.c3dc74f6dd344e9d9446f2401c74b39e.trace.json) · [公开](../runtime/adv-r041-public-01/release/public/out/predictions.jsonl) |
| R042 | F07 | [evaluate](../backend/app/rules/r042.py) | 3.0 | 单建 / 已加载 | 11/11 | 0/0 | [核验](../runtime/f07-main-integration-05/verification.json) |
| R043 | F08 | [evaluate](../backend/app/rules/r043.py) | 3.0 | 单建 / 已加载 | 8/8 | 0/0 | [核验](../runtime/f08-main-integration-06/verification.json) |
| R044 | F08 | [evaluate](../backend/app/rules/r044.py) | 3.0 | 单建 / 已加载 | 12/12 | 0/0 | [核验](../runtime/f08-main-integration-06/verification.json) |
| R045 | F08 | [evaluate](../backend/app/rules/r045.py) | 3.0 | 单建 / 已加载 | 10/10 | 0/0 | [核验](../runtime/f08-main-integration-06/verification.json) |
| R046 | F08 | [evaluate](../backend/app/rules/r046.py) | 3.0 | 单建 / 已加载 | 18/18 | 0/0 | [核验](../runtime/f08-main-integration-06/verification.json) |
| R047 | F08 | [evaluate](../backend/app/rules/r047.py) | 3.0 | 单建 / 已加载 | 8/8 | 0/0 | [核验](../runtime/f08-main-integration-06/verification.json) |
| R048 | F08 | [evaluate](../backend/app/rules/r048.py) | 3.0 | 单建 / 已加载 | 17/17 | 4/4 | [清单](../runtime/adv-r048-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r048-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r048-public-01/release/synthetic/out/predictions.jsonl.a201e63cdfba44bea81d29c8dec75238.trace.json) · [公开](../runtime/adv-r048-public-01/release/public/out/predictions.jsonl) |
| R049 | F09 | [evaluate](../backend/app/rules/r049.py) | 3.0 | 单建 / 已加载 | 11/11 | 0/0 | [核验](../runtime/f09-main-accepted-07/verification.json) |
| R050 | F09 | [evaluate](../backend/app/rules/r050.py) | 3.0 | 单建 / 已加载 | 19/19 | 8/8 | [清单](../runtime/adv-r050-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r050-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r050-public-01/release/synthetic/out/predictions.jsonl.422e647edc2a484fb5d96ecc82f6ec84.trace.json) · [公开](../runtime/adv-r050-public-01/release/public/out/predictions.jsonl) |
| R051 | F09 | [evaluate](../backend/app/rules/r051.py) | 3.0 | 单建 / 已加载 | 13/13 | 0/0 | [核验](../runtime/f09-main-accepted-07/verification.json) |
| R052 | F09 | [evaluate](../backend/app/rules/r052.py) | 3.0 | 单建 / 已加载 | 13/13 | 0/0 | [核验](../runtime/f09-main-accepted-07/verification.json) |
| R053 | F09 | [evaluate](../backend/app/rules/r053.py) | 3.0 | 单建 / 已加载 | 11/11 | 0/0 | [核验](../runtime/f09-main-accepted-07/verification.json) |
| R054 | F09 | [evaluate](../backend/app/rules/r054.py) | 3.0 | 单建 / 已加载 | 9/9 | 0/0 | [核验](../runtime/f09-main-accepted-07/verification.json) |
| R055 | F10 | [evaluate](../backend/app/rules/r055.py) | 3.0 | 单建 / 已加载 | 4/9 | 0/0 | [核验](../runtime/f10-main-integration-08/verification.json) |
| R056 | F10 | [evaluate](../backend/app/rules/r056.py) | 3.0 | 单建 / 已加载 | 6/15 | 0/0 | [核验](../runtime/f10-main-integration-08/verification.json) |
| R057 | F10 | [evaluate](../backend/app/rules/r057.py) | 3.0 | 单建 / 已加载 | 12/13 | 0/0 | [核验](../runtime/f10-main-integration-08/verification.json) |
| R058 | F10 | [evaluate](../backend/app/rules/r058.py) | 3.0 | 单建 / 已加载 | 14/15 | 0/0 | [核验](../runtime/f10-main-integration-08/verification.json) |
| R059 | F10 | [evaluate](../backend/app/rules/r059.py) | 3.0 | 单建 / 已加载 | 6/11 | 0/0 | [核验](../runtime/f10-main-integration-08/verification.json) |
| R060 | F10 | [evaluate](../backend/app/rules/r060.py) | 3.0 | 单建 / 已加载 | 12/14 | 4/4 | [清单](../runtime/adv-r060-public-01/release/build/artifact_manifest.json) · [命令](../runtime/adv-r060-public-01/release/commands.jsonl) · [轨迹](../runtime/adv-r060-public-01/release/synthetic/out/predictions.jsonl.8c50f73afd714eca83df00f8617b8e17.trace.json) · [公开](../runtime/adv-r060-public-01/release/public/out/predictions.jsonl) |

### 七条单建产物的完整自造分支复跑

核验时间 2026-12-05T05:30:52+08:00。按规则筛选原专项主任务清单中的全部自造输入，使用上一单封存的七套单建产物、各自外部收据和同一源码快照，各执行一次正式 infer。七组均含三种标签，合计 82 个单元。下表按任务行计数，包括材料为空或没有材料观察的任务；上表“自造图像”的分子仅计有材料观察的行。

| 规则 / 3.0 | 输入与输出 | pass | reject | ambiguous |
|---|---:|---:|---:|---:|
| R001 | 13 | 4 | 4 | 5 |
| R002 | 12 | 3 | 4 | 5 |
| R004 | 11 | 5 | 3 | 3 |
| R006 | 14 | 4 | 5 | 5 |
| R009 | 11 | 4 | 2 | 5 |
| R011 | 11 | 2 | 4 | 5 |
| R012 | 10 | 3 | 3 | 4 |
| 合计 | 82 | 25 | 25 | 32 |

逐 ID 核对规则版本、执行状态、适用性、标签、理由码、理由全文和证据，合建对照差异 0。每行按各自单建清单校验 artifact_version；逐任务 A1 合同无效、遗漏、多余、重复、执行错误和轨迹核对错误均为 0。该结果仅覆盖既有自造样本，公开集统计及整包回归结论沿用原截面。[分组报告及摘要](../runtime/single-rule-branch-07/summary.json) · [独立校验程序](../runtime/single-rule-branch-07/verify.py) · [七份单建收据及核验](../runtime/single-rule-replay-07/summary.json)

### 分族复算与下一族缺口

| 族 | 官方规则数 | 已实现并有图片记录 | 公开代表 | 公开唯一单元 |
|---|---:|---:|---|---:|
| F01 实拍证据完整性 | 6 | 6 | R005 | 4 |
| F02 商品身份与型号 | 6 | 6 | R010 | 4 |
| F03 字段完整性与格式 | 6 | 6 | R014 | 4 |
| F04 标签位置与载体 | 6 | 6 | R021 | 4 |
| F05 图形与视觉关系 | 6 | 6 | R026 | 4 |
| F06 警示与说明内容 | 6 | 6 | R035 | 4 |
| F07 参数与数值关系 | 6 | 6 | R041 | 4 |
| F08 证明文件结构与时效 | 6 | 6 | R048 | 4 |
| F09 跨材料关系核验 | 6 | 6 | R050 | 8 |
| F10 适用条件与规则边界 | 6 | 6 | R060 | 4 |
| 合计 | 60 | 60 | 10 个 ID | 44 |

F03 至 F10 各自新增的五条都没有对应公开开发单元，其专项运行记录来自自造材料。

### 全登记构建与发布回归

发布回归截面一次尝试 16 个已登记的 3.0 条目（B001 加 15 条进阶），两次均在 verify_precommit 失败。扣除事后写入的失败标记，每次 129 个文件、2,213,049 字节，触发 128 个文件的上限。后来 F02 专项收齐 21 个 3.0 条目时再次触发相同错误，现场有 169 个待核验文件。两次截面的全登记尝试均未包含 B001 3.1，也没有可作为成功全包的收据。PUBLIC-64 的 12 条目成功记录仍可复查。这些现场属于容量修复前的版本。方案 A 已完成 22 组合验证，F03、F04、F05 集成依次构建了 27、32 和 37 个条目。[16 条目两次计数](../runtime/release-regression-01/r007-diagnosis.json) · [21 条目构建输入](../runtime/adv-f02-identity-02/reg-tmp/test_r007_verified_first_run0/release/trust/mixed.jsonl) · [失败标记](../runtime/adv-f02-identity-02/reg-tmp/test_r007_verified_first_run0/release/mixed/BUILD_FAILED.json)

整库回归去重 1171 项，1162 通过、7 失败、2 跳过。7 个失败中，1 项是上述 16 条目混建，5 项因 junction 或硬链接夹具创建失败而无法核验对应保护，1 项为目录拒读 ACL 未产生预期异常，单独复跑仍失败。2 个跳过项分别缺符号链接权限和另一类重解析点夹具。不能据此判定 7 条业务规则失败，亦不能将这次回归计作后来新增规则的验收。[首次回归与复跑](../runtime/release-regression-01/交接.md) · [去重统计](../runtime/release-regression-01/summary.json)

## 历史截面 · 2026-12-04 · R014 封存

以下为原台账；其中“当前”“仍缺”和后续建议均按 R014 时点理解。


截至 R014 公开输出封存，工作台可导入 60 条进阶规则。**4 条有判定、执行器、真实 build/load 和带材料观察的合法输出；其中 2 条用公开输入验证，覆盖 8/44 个进阶公开单元。** R007、R008 的正式 infer 使用自造图片。十族公开代表已跑通 F02、F03 两族。

截止依据为本机 2026-12-04 23:54:52（北京时间）的 R014 公开封存文件，SHA-256 为 `c5c5667a5c5d54ad0346fb3a7c0e7d4fa3bf4f73c2f25e411f33bce5c94bd04b`。共享工作区 HEAD 为 `cdef581`，含未提交改动。重算发现当前 build.py、infer.py、official.py、r007.py、runtime.py 的字节已与 R014 构建指纹不同。下表按各规则截止前的清单、命令和轨迹计数，后续源码变化不增加覆盖。尚无同一构建重跑整表的证明。[截止封存](../runtime/adv-r014-public-01/release/public/out/seal.json) · [构建指纹](../runtime/adv-r014-public-01/release/build/engine/R014/3.0/shared/runtime.json)

## 进阶规则

“输入”按公开审核任务唯一 ID 计数。“轨迹”要求已完成的正式 infer 输出、对应清单版本、能关联审核单元的材料观察和协议校验依据。自造及公开运行列是已复核主用例行数，混批、错误注入与重复执行不叠加。“未见”限于截止时可追溯的实现和执行器；“？”表示未找到充分证据；“无输入”表示本公开集无法验证。评分仅计已有独立评估。

| 规则 | 族 | 版本 | 输入 | 判定代码 | 注册执行器 | build | load | 轨迹 | 自造 | 公开运行 | 公开评分 | 依据 |
|---|---|---|---:|---|---|---|---|---|---:|---|---|---|
| R001 | F01 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R002 | F01 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R003 | F01 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R004 | F01 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R005 | F01 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R006 | F01 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R007 | F02 | 3.0 | 0 | 有 | 有 | 有 | 有 | 有 | 5 | 无输入 | 无输入 | [记录](#e007) |
| R008 | F02 | 3.0 | 0 | 有 | 有 | 有 | 有 | 有 | 8 | 无输入 | 无输入 | [记录](#e008) |
| R009 | F02 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R010 | F02 | 3.0 | 4 | 有 | 有 | 有 | 有 | 有 | 8 | 4 | ？ | [记录](#e010) |
| R011 | F02 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R012 | F02 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R013 | F03 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R014 | F03 | 3.0 | 4 | 有 | 有 | 有 | 有 | 有 | 11 | 4 | ？ | [记录](#e014) |
| R015 | F03 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R016 | F03 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R017 | F03 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R018 | F03 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R019 | F04 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R020 | F04 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R021 | F04 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R022 | F04 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R023 | F04 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R024 | F04 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R025 | F05 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R026 | F05 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R027 | F05 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R028 | F05 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R029 | F05 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R030 | F05 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R031 | F06 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R032 | F06 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R033 | F06 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R034 | F06 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R035 | F06 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R036 | F06 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R037 | F07 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R038 | F07 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R039 | F07 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R040 | F07 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R041 | F07 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R042 | F07 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R043 | F08 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R044 | F08 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R045 | F08 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R046 | F08 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R047 | F08 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R048 | F08 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R049 | F09 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R050 | F09 | 3.0 | 8 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |
| R051 | F09 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R052 | F09 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R053 | F09 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R054 | F09 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R055 | F10 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R056 | F10 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R057 | F10 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R058 | F10 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R059 | F10 | 3.0 | 0 | 未见 | 未见 | ？ | ？ | ？ | ？ | 无输入 | 无输入 | [范围](#sources) |
| R060 | F10 | 3.0 | 4 | 未见 | 未见 | ？ | ？ | ？ | ？ | ？ | ？ | [范围](#sources) |

**列合计**　60 个唯一 ID，版本均为 3.0。44 个输入分布于 10 条规则，另 50 条无公开输入。判定和注册各 4 有、56 未见；build、load 和轨迹各 4 有、56 未知。自造 4 条共 32 行，余 56 条未知。公开运行 2 条共 8 行，另 8 条有输入但无运行证据（共 36 行），50 条无输入。公开独立评分记录 0 条，10 条评分未知、50 条无输入。正式赛事成绩未知。

每族均为 6 条。按 F01 至 F10 顺序，公开单元数为 F01 实拍证据完整性 4；F02 商品身份与型号 4；F03 字段完整性与格式 4；F04 标签位置与载体 4；F05 图形与视觉关系 4；F06 警示与说明内容 4；F07 参数与数值关系 4；F08 证明文件结构与时效 4；F09 跨材料关系核验 8；F10 适用条件与规则边界 4。

<a id="sources"></a>

## 复核依据

从项目根目录读取相邻官方包中的 [进阶规则元数据](../../O2_AI商品审核官_资料包/01_规则包/进阶规则60条.jsonl)、[规则目录](../../O2_AI商品审核官_资料包/01_规则包/规则目录.json) 和 [公开输入](../../O2_AI商品审核官_资料包/03_公开开发集/inputs/audit_inputs.jsonl)。以规则目录的 60 个唯一 ID 为左表，按 ID、版本与任务计数关联，无任务填 0。64 个公开审核单元 ID 均唯一；扣除 B001 的 20 个，余 44 个。文件只记录元数据统计，未收录规则正文或商品材料。

从项目根目录可用 PowerShell 复算两侧分母：

```powershell
$pkg = '../O2_AI商品审核官_资料包'
$rules = Get-Content "$pkg/01_规则包/进阶规则60条.jsonl" -Encoding utf8 | ForEach-Object { $_ | ConvertFrom-Json }
$units = Get-Content "$pkg/03_公开开发集/inputs/audit_inputs.jsonl" -Encoding utf8 | ForEach-Object { $_ | ConvertFrom-Json }
$rules | Group-Object rule_family_id,version | Select-Object Name,Count
$units | Group-Object rule_id,rule_version | Sort-Object Name | Select-Object Name,Count
($units.audit_unit_id | Sort-Object -Unique).Count
```

<a id="e007"></a>

- **R007**　F02 判定入口为 [advanced_f02.evaluate](../backend/app/rules/advanced_f02.py)。单规则和混合构建均有命令记录；显式 load 的选中版本与执行器见 selection.json。主输出 5 行均已完成，逐行能对上版本、trace_id 与有观察记录的审核单元。专项测试按原任务和预期版本调用 A1，另有错误注入。历史回归 49 通过。[构建与推理命令](../runtime/adv-r007-first-run/shared-run/commands.jsonl) · [load 结果](../runtime/adv-r007-first-run/shared-run/selection.json) · [预测及同目录轨迹](../runtime/adv-r007-first-run/shared-run/out/predictions.jsonl) · [专项断言](../tests/test_cli_r007.py) · [回归记录](../runtime/adv-r007-first-run/regression.txt)

<a id="e008"></a>

- **R008**　同一 F02 判定模块，独立的材料提取和执行器。单规则构建收据、load 调用、专项中对 load 返回值和 A1 输出的断言，以及 8 行已完成预测和同批轨迹可交叉复核。历史回归 34 通过。[构建收据](../runtime/adv-r008-first-run/release/trust/r008.json) · [命令](../runtime/adv-r008-first-run/release/commands.jsonl) · [预测及同目录轨迹](../runtime/adv-r008-first-run/release/out/cases.jsonl) · [专项断言](../tests/test_cli_r008.py) · [回归记录](../runtime/adv-r008-first-run/regression.txt)

<a id="e010"></a>

- **R010**　独立判定及版本 load 收据。两份 seal 各自记录 A1 校验数和输入、输出、材料轨迹等文件摘要。本次回读核对摘要，公开任务 ID 与该规则官方输入一致。自造 8 行、公开 4 行，历史回归 35 通过。[判定代码](../backend/app/rules/r010.py) · [load](../runtime/adv-r010-public-01/release/trust/load.json) · [自造封存](../runtime/adv-r010-public-01/release/synthetic/out/seal.json) · [公开封存](../runtime/adv-r010-public-01/release/public/out/seal.json) · [回归](../runtime/adv-r010-public-01/regression.txt)

<a id="e014"></a>

- **R014**　同法核对，自造 11 行、公开 4 行通过原运行的 A1 校验。两份 seal 的全部登记文件摘要匹配。专项回归日志记录 3 通过，落盘晚于公开封存，列作事后佐证。[判定代码](../backend/app/rules/r014.py) · [load](../runtime/adv-r014-public-01/release/trust/load.json) · [自造封存](../runtime/adv-r014-public-01/release/synthetic/out/seal.json) · [公开封存](../runtime/adv-r014-public-01/release/public/out/seal.json) · [回归](../runtime/adv-r014-public-01/regression.txt)

上述四条均核对了预测的规则 ID、规则版本及产物版本与对应 artifact_manifest 条目一致，并按 trace_id 关联同审核单元的非空 observations。R010、R014 的公开主批另核对输出 ID 集合与该版本所辖公开任务完全相等。全表没有重新运行构建、测试、OCR 或评分；输出合法性依据原运行的校验记录。项目路径均相对本文件；只分享源码时，复核运行证据还需对应 runtime 目录。

## B001 单列

| 版本 | 公开输入 | 判定 / 注册 | 实际构建与加载 | 自造 / 同图换版 | 带材料轨迹的公开输出 | 已有本机公开评分 |
|---|---:|---|---|---|---|---|
| 3.0 | 10 | 有 / 有 | 有，另有显式 load 选择记录 | 有；90 mm 固定附签通过 | 10/10 | 联合正确 7/10，A 0.70，U 6/9，Q 0.69 |
| 3.1 | 10 | 有 / 有 | 有，正式 infer 轨迹记录已核验加载 | 有；同图 90 mm 因阈值拒绝 | 10/10 | 联合正确 7/10，A 0.70，U 6/9，Q 0.69 |

两版共 20 个单元，已核对 C04 清单与公开输出，20 条轨迹均有材料观察；单项结论可以没有区域引用。两版的 error、invalid、missing 均为 0。上述分数来自 ANNOTATE-B001-01 构建的既有公开开发评估；C04 候选复评两版 Q 未变，三目标标注联合通过数均为 1/3。不同构建分别保留，正式赛成绩未知。[B001 判定](../backend/app/rules/b001.py) · [C04 清单](../runtime/b001-carrier-04/release/build/artifact_manifest.json) · [公开预测及轨迹](../runtime/b001-carrier-04/runs/public/predictions.jsonl) · [同图及两版证据](../runtime/ui-rule-trace-01/browser-result.json) · [自造对照](../runtime/b001-evidence-03/accepted/verification.json) · [原成绩单](../runtime/b001-public-eval-01/公开成绩单.md) · [C04 对比](../runtime/b001-carrier-04/comparison.json)

## 产品专项与状态差异

| 专项 | 已有本机证据 | 状态差异或边界 |
|---|---|---|
| 人工审核 | 列表、详情、手动执行、可刷新结果页，HTTP 与 Chrome 均有记录。[浏览器验收](../runtime/ui-manual-run-01/acceptance.json) · [HTTP](../runtime/ui-manual-run-01/http.json) | PROJECT_STATE 第 48 行仍写“缺列表、详情加载、页面执行和结果展示”；人工路径使用人工 facts 和开发版本。 |
| 正式证据及规则追溯 | 预测可定位源页与 bbox；B001 可按版本和产物核对原文。[证据页](../runtime/ui-evidence-01/browser-result.json) · [规则追溯](../runtime/ui-rule-trace-01/browser-result.json) | 已覆盖本机样例，仍依赖操作者选择匹配文件。 |
| 规则导入 | 60 个唯一进阶 ID 可浏览，含错误恢复。[浏览器验收](../runtime/ui-rule-import-01/browser-result.json) | PROJECT_STATE 的“R001—R060、双插件 / 尚未实现”将规则与插件合并；进阶已有 4 条执行证据，其余 56 条未见，双插件执行仍待核实。 |
| 单条构建 | B001 3.0 从工作台启动真实 CLI，成功及失败均有任务 ID、进程和落盘记录。[独立核查](../runtime/ui-build-one-01/c55bbc2b-5096-4376-ab4c-4ddeda5b9618-verification.json) | 当前产品入口仅覆盖一个版本。 |
| 正式标注 | 已封存 3 行，公开集完成独立评分。[成绩单](../runtime/b001-public-eval-01/公开成绩单.md) | PROJECT_STATE 审核标注行仍写“公开目标未对参考框计分”；公开通过 1/3，正式目标未知。 |
| 截止后交接：构建重试 | 同键并发、丢回执、刷新后重放，1 个后继构建进程。[核查](../runtime/ui-build-retry-01/5af3eb5e-a680-4637-9171-1517e41b510d/verification.json) | 该项晚于 R014 封存；已单独交付，无需重复派工，未纳入截止统计。 |

**仍缺的关键入口**　未见候选激活、回滚及双插件评估/失败诊断的正式产品验收；iterate、evaluate 的完整执行链与五命令整包彩排仍待验证。这些是待补证或实施项，表中浏览器记录仅支持具体本机场景。[项目状态](PROJECT_STATE.md) · [路线图](ROADMAP.md)

## 两项后续建议

1. 若并行窗口尚未认领，且能先约定该族的最小事实与材料观察接口，优先从尚无执行代表的 F01 选 R005。它有 4 个公开输入，可先定自造正反例，再跑正式 build/load/infer 并封存公开输出。若同事已认领，先共享这条台账记录。
2. 若已有独立评估授权、锁定的两份进阶公开预测和对应版本映射，优先复核 R010、R014 合计 8 行的公开质量基线；预测继续封存，评分进程独立。具备可比基线后再安排候选激活与回滚验收。
