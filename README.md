# RulePilot

RulePilot 为 SHEIN AI 创新挑战赛 O2 审核商品材料。系统从材料中提取带页码和区域的事实，用指定版本的规则生成审核结论，并提供标注、评估和人工复核工作台。

完整构建含 B001 两个版本及 60 条进阶规则。评审可从产物目录的 `ledger.csv` 定位进阶条目，从 `artifact_manifest.json` 查找双版 B001 的 SOP、规则及执行入口。[本机封存与复验](scripts/local-delivery/README.md) · [新材料整单盲测及限制](docs/WHOLE_CASE_BLIND_15.md)

## 两人协作从这里开始

- [核心架构方案 V1.2](docs/RulePilot_O2协议适配与架构设计方案.md) 说明系统要交付什么，以及审核、证据和规则版本如何关联。
- [项目状态](docs/PROJECT_STATE.md) 汇总当前实现、验证范围和阻塞项。[规则覆盖台账](docs/RULE_COVERAGE.md) 按规则列出依据。
- [会话执行约束](AGENTS.md) 说明怎样接手任务。[执行日志](docs/EXECUTION_LOG.md) 保留每次验证的范围。历史日志中的 `runtime/` 链接指向执行者本机留存的产物。

## 本机环境

已使用 Windows 11、Python 3.12.14、Node.js 24、PowerShell 7 和 Windows PowerShell。图片识读依赖 Windows 简体中文 OCR（zh-Hans-CN）。从项目根目录执行以下命令可建立 Python 环境并安装锁定依赖。npm.cmd 需要在 PATH 中。

```powershell
py -3.12 -m venv .venv
& ./.venv/Scripts/python.exe -m pip install -r backend/requirements.lock.txt
npm.cmd --prefix frontend ci
```

## 第一次离线验证

自行取得官方 O2 资料包，下面假设它和仓库位于同一父目录。[启动检查](scripts/offline-bootstrap/check.py) 按[文件清单](scripts/offline-bootstrap/inventory.json) 验证源码和官方协议文件，只在新建的本地运行目录配置官方路径。它使用自造图片、反馈和评估真值，依次验证 B001 3.0 的构建、推理、标注、反馈迭代和 quality 插件。控制台会打印证据目录。

```powershell
$official = (Resolve-Path '../O2_AI商品审核官_资料包').Path
& ./.venv/Scripts/python.exe -B -X utf8 ./scripts/offline-bootstrap/check.py --official $official
if ($LASTEXITCODE -ne 0) { throw '离线检查失败，请查看控制台诊断。' }
```

直接从源码启动的协议模块使用 [A1 官方文件清单](docs/a1-official-files.json) 中的本机路径。上述启动检查支持为部署副本指定资料位置。整包构建限制及尚待批准的设计见项目状态。

## 启动工作台

从仓库根目录打开两个 PowerShell 窗口。第一个窗口启动后端。

```powershell
Set-Location backend
& ../.venv/Scripts/python.exe -m uvicorn app.main:app --reload --port 8000
```

第二个窗口启动前端。

```powershell
npm.cmd --prefix frontend run dev
```

打开 [工作台](http://localhost:5173)。后端提供[健康检查](http://127.0.0.1:8000/api/health)和 [API 文档](http://127.0.0.1:8000/docs)。可从仓库根目录执行 `npm.cmd --prefix frontend run build` 检查前端构建。

## 按反馈生成候选并切回基线

工作台侧栏的「进阶构建批次」可按固定官方源创建 60 个成员。打开已有批次，选择「续跑待办成员」可继续尚未启动的构建。失败成员可展开查看原任务和退出码后单独重试。若服务中断且缺少终态证据，成员显示「待核实」。每次成功构建均保留任务 ID 和产物根摘要。

「版本发布」管理本机开发验证过的基线与候选。独立评估端在两份冻结收据上分别准备反馈和保护两组输入、真值、两版输出及轨迹，用下列命令登记。JSON 包含 `baseline_receipt`、`candidate_receipt`、`repair`、`protection`。每组含 `inputs`、`references` 及 `baseline`、`candidate` 两个对象，各有 `outputs` 和 `trace` 文件路径，支持相对清单文件的位置。登记只将两份发布收据的位置、摘要及聚合验证结果保存到本机发布索引。正式赛的保护集与激活选择由组织方核验。

```powershell
& ./.venv/Scripts/python.exe -B -X utf8 evaluation/register_release.py C:/work/eval/gate-inputs.json
```

登记后默认使用基线。在「版本发布」选择候选或回滚。下列产品命令读取该发布 ID 当前持久化的选择。每次调用均核验产物并返回实际执行根摘要和选择修订号。先创建独立的输出目录，再从 backend 目录执行。

```powershell
& ../.venv/Scripts/python.exe -B -X utf8 -m app.product_releases infer --release $releaseId --input $tasks --out $predictions
& ../.venv/Scripts/python.exe -B -X utf8 -m app.product_releases annotate --release $releaseId --input $tasks --targets $targets --out $annotations
```

正式 `iterate` 读取原构建、对应的外部收据、1.3.1 反馈包和修复任务。先用同一版源码建基线，保留 CLI 输出的成功收据及当时的 config.json。以下命令在 backend 目录运行，路径指向操作者自己的构建、修复输入和全新候选目录。

```powershell
$python = '../.venv/Scripts/python.exe'
$baseReceipt = (Resolve-Path '../release/trust/build.json').Path
$env:RULEPILOT_BUILD_RECEIPT = $baseReceipt
$raw = & $python -B -X utf8 -m app.cli iterate --base ../release/base --feedback ../release/feedback.json --input ../release/repair/tasks.jsonl --out ../release/candidate
if ($LASTEXITCODE -ne 0) { throw '候选生成失败，请查看命令诊断。' }
$candidate = $raw | ConvertFrom-Json
$env:RULEPILOT_BUILD_RECEIPT = $candidate.receipt
& $python -B -X utf8 -m app.cli infer --input ../release/repair/tasks.jsonl --artifacts $candidate.candidate --out ../release/candidate-output/predictions.jsonl
$env:RULEPILOT_BUILD_RECEIPT = $baseReceipt
& $python -B -X utf8 -m app.cli infer --input ../release/repair/tasks.jsonl --artifacts ../release/base --out ../release/rollback-output/predictions.jsonl
```

预先建立两个独立输出目录。反馈包的 `base_artifact_sha256` 必须等于外部基线收据的根摘要。每次成功迭代在候选根写 iteration_report.json，并在原收据目录下另发候选收据及 config.json。推理和标注使用同一对产物目录与收据。先在独立评估中比较修复集和保护集，再由发布方选择活动版本。

当前可执行的反馈之一是“复核包装标签的型号缺失与作废状态”。系统先用当前版本复跑，再在同图上验证受限的包装标签复读方式。只有证据支持、候选确实改变相应结论且本修复批次内没有未归因的结论变化时，报告才记为采纳。跳过附签尺寸限制的建议会被拒绝。尚无对应策略的建议记录为待澄清。
