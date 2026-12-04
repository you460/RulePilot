# RulePilot

面向 SHEIN AI 创新挑战赛 O2 的商品合规审核系统。当前仅实现开发工作台与健康接口，尚未接入模型或实现商品审核。

## 技术栈与环境

Windows 11 / PowerShell；Python 3.12.14 + FastAPI + Uvicorn；React + Vite（JavaScript）；Node.js 24.22.3、npm 11.19.1。

项目根目录：`C:\Users\lenovo\Desktop\RulePilot`。后端所有 Python 命令使用项目 `.venv`。

## 安装依赖

在项目根目录执行：
```powershell
& .\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
Set-Location frontend
& 'C:\Program Files\nodejs\npm.cmd' ci
```

## 启动后端（独立 PowerShell）

```powershell
Set-Location C:\Users\lenovo\Desktop\RulePilot\backend
& ..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

## 启动前端（另一 PowerShell）

```powershell
Set-Location C:\Users\lenovo\Desktop\RulePilot\frontend
& 'C:\Program Files\nodejs\npm.cmd' run dev
```

访问前端：http://localhost:5173 。健康接口：http://127.0.0.1:8000/api/health 。API 文档：http://127.0.0.1:8000/docs 。前端直接请求 8000 端口；后端 CORS 允许 localhost:5173 和 127.0.0.1:5173。

## 验证

后端运行后，在根目录执行 `.\.venv\Scripts\python.exe -m unittest discover -s tests -v`。在 frontend 目录执行 `npm run build` 检查生产构建。停止服务使用对应终端的 Ctrl+C。

官方资料位置见 docs/official-materials.md；不复制到源码目录，不修改原始资料。未配置模型 API 或密钥。

## 架构基线

正式架构基线：**V1.2**，负责人已审查通过。
文档位置：[RulePilot_O2协议适配与架构设计方案](docs/RulePilot_O2协议适配与架构设计方案.md)。
状态：**架构审查通过，阶段 A 待单独授权**。下一阶段范围见基线文档第 9.1 节；当前不自动启动实施。
