# RulePilot

RulePilot 为 SHEIN AI 创新挑战赛 O2 审核商品材料。系统从材料中提取带页码和区域的事实，用指定版本的规则生成审核结论，并提供标注、评估和人工复核工作台。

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

自行取得官方 O2 资料包，下面假设它和仓库位于同一父目录。[启动检查](scripts/offline-bootstrap/check.py) 按[文件清单](scripts/offline-bootstrap/inventory.json) 验证源码和官方协议文件，只在新建的本地运行目录配置官方路径。它使用自造图片和自造评估真值，依次验证 B001 3.0 的构建、推理、标注和 quality 插件。控制台会打印证据目录。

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
