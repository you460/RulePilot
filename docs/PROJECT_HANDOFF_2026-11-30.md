# RulePilot 项目阶段性交接文档

日期：2026-11-30（Asia/Shanghai）  
项目根目录：C:\Users\lenovo\Desktop\RulePilot  
本文件：C:\Users\lenovo\Desktop\RulePilot\docs\PROJECT_HANDOFF_2026-11-30.md  
用途：跨 Agent 交接；本次仅只读调查并新增本文，不是后续开发授权。

## 0. 当前状态摘要：先读这一节

- **[历史验收／负责人本次确认]** V1.2 已批准；A1 已验收冻结；A2-1 有条件验收冻结；A2-1.1 已验收冻结。冻结不等于全部 Windows 安全性质已经证明。
- **[源码核实]** 已有 FastAPI 健康接口、React + Vite 状态页、A1 协议基础、Windows 路径授权及身份描述接口。业务审核、五命令执行入口和 SnapshotManager 尚未实现。
- **[源码核实＋历史测试]** Snapshot 首批只新增了 snapshot_contracts.py 与 test_snapshot_contracts.py；此前专项结果为 **246 passed，0 failed，0 skipped，退出码 0**。本次没有重跑任何测试。
- **[负责人当前审查结论＋源码核实]** 首批契约有四项待修订：状态/验证状态双向一致性、单文件预算不得超过总预算、RELEASED 租约不得继续接受结果、DEVICE 属性及 NORMAL 组合规则。**四项尚未修复；首批纯数据契约暂缓冻结，等待定向修订和再次审查。**
- **[授权边界]** 当前没有授权开始 B-1、SnapshotManager、Windows 适配层、WorkerRunner 或 HostImportManager。本文也没有授权执行四项修复。
- **[下一步]** 2026-12-01 新 Agent 应先完整阅读本文，再只读核对两个契约文件及冻结文件状态，确认负责人的定向修订指令和文件范围；未获新授权不得动代码。

## 1. 信息性质、来源与阅读顺序

### 1.1 标记规则

本文按段落、表格“依据”列或章节开头标记信息性质：

| 标记 | 含义 |
|---|---|
| **[源码核实]** | 本次实际读取源码、配置、目录或计算文件 SHA256；不代表执行过功能 |
| **[记录核实]** | 本次读取现有验收文档中的历史测试记录；没有重跑 |
| **[历史验收]** | 本次用户提供的已知进度或本对话历史真实执行记录；不称本次验证 |
| **[设计决定]** | 已确认设计或冻结接口约束，可能没有对应实现 |
| **[待验证]** | 需要后续源码审查、官方依据或真实 Windows 实验 |
| **[未实现]** | 当前工程清单和源码中没有相应运行能力 |

**[授权边界]** 如果本文与未来实际源码不一致，以源码描述“实现了什么”，以负责人指令确定“允许做什么”。不能把状态记录、计划目录、DTO 或历史通过结果当作现有能力。设计矛盾先报告，不擅自修正冻结模块。

### 1.2 关键现有文件

以下路径均相对于项目根目录：

| 文件 | 作用／证据 |
|---|---|
| README.md | 启动方式、项目介绍；阶段状态文字已落后于实际进度 |
| docs/RulePilot_O2协议适配与架构设计方案.md | V1.2 总体架构基线，保持原样 |
| docs/A1协议基础建设验收记录.md | A1 初版历史测试、协议来源和暂停项 |
| docs/a1-official-files.json | 官方根目录、协议版本、14 项固定文件摘要 |
| docs/a1-preserved-files.json | A1 时记录的六项保留文件摘要，不是全项目安全基线 |
| docs/A2-1路径安全设计与验收记录.md | A2-1 实现、原生实验、测试与限制 |
| backend/app/security/path_policy.py | A2-1 与 A2-1.1 当前实现 |
| backend/app/security/snapshot_contracts.py | 本轮待审查纯契约代码 |
| tests/test_snapshot_contracts.py | 首批纯契约测试 |

**[源码核实]** 项目中未发现独立落盘的 A2-0、A2-1.1、A2-2A、B-0 全套调查报告。相关历史决定原先主要在对话中；本文保存必要结论，不能虚构不存在的报告文件。

## 2. 项目基本信息、环境和启动

### 2.1 目标及技术路线

**[设计决定／负责人说明]**

- 名称：RulePilot。
- 赛道：SHEIN AI Innovation Challenge O2，AI Product Auditor（AI 商品审核官）。
- 目标：结合商品图片、文本和材料，执行规则适用性判断、合规判断、证据追溯、版本绑定和安全迭代；提供可操作的审核工作台。
- 官方协议基准：1.3.1。审核标签 pass / reject / ambiguous；适用性 applicable / not_applicable / unknown；执行错误与业务标签分开。
- 技术路线：Windows 原生 + PowerShell；Python/FastAPI/Pydantic/Uvicorn；React/Vite/JavaScript；LLM、多模态事实提取与确定性规则引擎分工。
- 第一版不引入 PostgreSQL、Redis、Milvus、微服务或完整 Agent/RAG 平台。先 B001 3.0/3.1 闭环，再扩展 60 条进阶规则。具体规则预期必须重新依据获准阅读的官方原文推导。

### 2.2 当前环境

| 项目 | 当前信息 | 依据／限制 |
|---|---|---|
| Windows | Windows-11-10.0.26300-SP0 | [源码核实] 本次解释器环境查询；不是安全能力测试 |
| 项目 Python | 3.12.14，64 位 | [源码核实] 本次固定解释器实际输出 |
| 项目解释器 | C:\Users\lenovo\Desktop\RulePilot\.venv\Scripts\python.exe | [源码核实] sys.executable |
| venv 基础解释器 | C:\Users\lenovo\AppData\Roaming\uv\python\cpython-3.12.14-windows-x86_64-none\python.exe | [源码核实] .venv/pyvenv.cfg |
| venv 系统包 | include-system-site-packages = false | [源码核实] pyvenv.cfg |
| 默认 python 命令 | 首先指向 Python314 安装目录；还存在 MSYS2 与 Python310 来源 | [源码核实] Get-Command；没有运行这些解释器核对版本 |
| Node.js | C:\Program Files\nodejs\node.exe；v24.22.3 | [源码核实] 本次绝对路径 --version |
| npm | C:\Program Files\nodejs\npm.cmd；安装元数据 11.19.1 | [源码核实] 安装目录 package.json；本次未执行 npm -v |
| Git | 命令来源包含 C:\Program Files\Git\cmd\git.exe | [源码核实] Get-Command；2.56.1 为历史环境记录，本次未运行 Git |
| FastAPI / Uvicorn | 0.165.0 / 0.55.0 | [源码核实] 依赖清单及 venv 包元数据 |
| Pydantic / jsonschema / pytest | 2.14.4 / 4.26.0 / 9.2.0 | [源码核实] venv 包元数据 |
| React / ReactDOM | 19.3.1 | [源码核实] frontend/package.json 声明，非本次浏览器验证 |
| Vite / React 插件 | 8.4.0 / 6.3.0 | [源码核实] frontend/package.json 声明 |
| venv 包总数 | 31 | [源码核实] 包元数据，不等于本次 pip check |

**[源码核实＋工作纪律]** 裸 python 不等于项目 Python；Node/Git 命令列表还包含 Codex 内置运行时。所有项目 Python 操作使用 .venv 绝对路径，前端优先使用独立 node.exe/npm.cmd。不得为修正 PATH 而擅自改系统环境、删除解释器或安装依赖。

**[待验证]** Git 仓库初始化、远端、分支、用户身份和未提交状态本次未核对，不推断已经配置 GitHub。不能擅自填写姓名邮箱或 commit/push。

### 2.3 启动方式

**[源码核实；仅供以后获准启动，本次未执行]**

后端独立 PowerShell：

~~~powershell
Set-Location 'C:\Users\lenovo\Desktop\RulePilot\backend'
& 'C:\Users\lenovo\Desktop\RulePilot\.venv\Scripts\python.exe' -B -m uvicorn app.main:app --reload --port 8000
~~~

前端另一 PowerShell：

~~~powershell
Set-Location 'C:\Users\lenovo\Desktop\RulePilot\frontend'
& 'C:\Program Files\nodejs\npm.cmd' run dev
~~~

- 前端：http://localhost:5173
- 健康接口：http://127.0.0.1:8000/api/health
- API 文档：http://127.0.0.1:8000/docs

**[源码核实]** 健康 JSON 为 status=ok、service=RulePilot API、version=0.1.0；CORS 允许 localhost:5173 与 127.0.0.1:5173，当前允许方法 GET。前端直接 fetch 8000 端口，区分加载、成功、失败，包含 8 秒请求超时及重新检测按钮；Vite dev 使用 localhost:5173 和 strictPort。

**[待验证]** 本次未启动服务、检查端口、打开浏览器或构建前端。frontend/dist 存在只证明历史构建产物存在，不证明当前运行联通。

**[工作纪律]** README 中安装命令不是本次依赖安装授权。健康测试是实际 HTTP 请求，需先启动后端；README 的 unittest discover 示例也不能视为能覆盖后来新增的全部 pytest 函数。

## 3. 实际目录结构与功能边界

**[源码核实]** 创建本文前核对了 36 个项目文件的存在和 SHA256；以下树省略依赖内部文件及既有缓存。全部相对路径基于 C:\Users\lenovo\Desktop\RulePilot。

~~~text
RulePilot/
├── .gitignore
├── .venv/                         已存在，不扫描依赖文件树
├── README.md
├── backend/
│   ├── requirements.txt
│   ├── requirements.lock.txt
│   └── app/
│       ├── __init__.py
│       ├── main.py
│       ├── api/
│       │   ├── __init__.py
│       │   └── health.py
│       ├── protocol/
│       │   ├── __init__.py
│       │   ├── errors.py
│       │   ├── official.py
│       │   ├── validation.py
│       │   └── io.py
│       └── security/
│           ├── __init__.py
│           ├── path_policy.py
│           └── snapshot_contracts.py
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── package-lock.json
│   ├── vite.config.js
│   ├── src/main.jsx
│   ├── src/style.css
│   ├── dist/                      历史产物：index.html、JS、CSS
│   └── node_modules/              已存在，不扫描内部树
├── tests/
│   ├── test_health.py
│   ├── test_protocol_a1.py
│   ├── test_path_policy.py
│   ├── test_path_policy_identity.py
│   └── test_snapshot_contracts.py
├── docs/
│   ├── official-materials.md
│   ├── RulePilot_O2协议适配与架构设计方案.md
│   ├── A1协议基础建设验收记录.md
│   ├── A2-1路径安全设计与验收记录.md
│   ├── a1-official-files.json
│   ├── a1-preserved-files.json
│   └── PROJECT_HANDOFF_2026-11-30.md   本次唯一新增
├── competition/
├── artifacts/
└── scripts/
~~~

**[源码核实]** competition、artifacts、scripts 本次清单中没有业务实现文件。security/__init__.py 目前只含说明字符串；未为 Snapshot 导出新业务入口。main.py 仅连接健康路由，没有接入 A1、路径授权或 Snapshot 业务。

## 4. 总体架构：已实现与计划分开

| 层 | 当前实际状态 | 已确认方向／依据 |
|---|---|---|
| FastAPI | [源码核实] 健康接口、CORS | [设计决定] 后续 HTTP 与 CLI 共用业务服务的模块化单体 |
| React + Vite | [源码核实] HTTP 状态页 | [设计决定] 后续审核、证据、规则与版本比较视图 |
| 官方协议适配 | [源码核实] A1 Schema/语义包装及严格 JSON/JSONL | [未实现] 五命令业务执行入口 |
| Windows 安全层 | [源码核实] 文件路径授权、受控流、身份描述 | [未实现] 安全目录枚举、ACL 管理、快照生命周期 |
| Snapshot 契约 | [源码核实] 纯 DTO/校验及测试；正在审查 | [未实现] SnapshotManager、Native 适配层 |
| Worker | [未实现] | [设计决定] 普通独立进程，Job 管理资源/进程树，不是文件系统沙箱 |
| 规则与模型 | [未实现] | [设计决定] 模型提取事实；确定性代码判断适用性、日期、单位、阈值、冲突等 |
| 证据与产物 | [未实现] 完整运行链路 | [设计决定] 四层追溯、规则/产物版本分离、官方哈希与 manifest 核验 |

**[设计决定]** 追溯链是：原始材料 → 模型提取事实 → 归一化事实 → 最终规则判断。关联 material_id、源页、原值、变换、规则版本、产物版本及独立 trace；不得把内部字段擅自塞入官方禁止扩展的记录。

**[设计决定]** infer 与 annotate 可以共享底层解析、提取、归一化和坐标转换，但各自满足输出契约。annotate 根据当前任务和 targets 生成标注，不直接复制 infer 结论；失败不能编造 bbox。

## 5. 阶段进度总表

**依据说明：状态以负责人本次给出的阶段表为历史验收结论；“存在文件”另经本次源码核实。未开始不等于被本文授权。**

| 阶段 | 内容 | 当前状态 |
|---|---|---|
| V1.2 | 总体架构 | 已批准 |
| A1 | 官方协议基础 | 已验收、冻结 |
| A2-0 | 官方 artifact hash 调查 | 已完成 |
| A2-1 | Windows 路径安全 | 有条件验收、冻结 |
| A2-1.1 | 身份描述接口 | 已验收、冻结 |
| A2-2A | Snapshot 安全架构设计 | 主体设计有条件通过 |
| A2-2B-0 | SnapshotManager 契约 | 已完成首批编码，正在审查；纯代码暂缓冻结 |
| B-1 | 目录枚举与批准集合 | 尚未开始、未授权 |
| B-2 | 快照复制与回读 | 尚未开始、未授权 |
| B-3 | 封存与租约 | 尚未开始、未授权 |
| B-4 | Worker 运行器 | 尚未开始、未授权 |
| B-5 | 故障恢复与清理 | 尚未开始、未授权 |
| A2-2C | 官方 hash/Manifest 验证 | 尚未开始、未授权 |
| A2-2D | Windows 集成安全测试 | 尚未开始、未授权 |
| B001 | 首条规则实现 | 尚未开始 |

### 5.1 V1.2 与基础工程

- **[记录核实／历史验收]** V1.1 首次落盘，V1.2 更新同一架构文件；README 记录正式位置。V1.2 已批准，不重写架构。
- **[源码核实]** 基础工程文件包括 backend/app/main.py、api/health.py、包初始化、backend 依赖清单，frontend 的 src、Vite 配置、package 与锁文件，以及 tests/test_health.py。
- **[历史验收]** 基础前后端联通、健康检查及前端构建此前通过；本次没有重测，也没有阶段二完整逐条命令日志可重新核对。
- **[限制]** 仅状态页和健康接口，不是商品审核产品完成；A1 后来扩展了依赖清单，不能把当前清单逐字归属于阶段二初始版本。

### 5.2 A1 协议基础

**[源码核实＋记录核实]** 阶段涉及 protocol/{__init__,errors,official,validation,io}.py、tests/test_protocol_a1.py、docs/a1-official-files.json、docs/a1-preserved-files.json、A1 验收记录，并增加 jsonschema 相关依赖记录。

- official.py 只允许五个固定 Schema 和官方 contracts.py，读取项目记录的 official_root 和预期摘要；只读原文件，不复制替代官方代码。
- validation.py 分开 Schema 与语义；output/annotation 必须提供任务上下文；feedback/annotation_task 没有完整官方语义入口时不伪造语义校验。
- io.py 接受 bytes/二进制流，不接受业务路径；严格 UTF-8、重复键/非有限值拒绝、物理行号、空行与资源限制。
- 后续短读修正已在当前源码中：循环读取，先检查 bytes，只有空 bytes 才是 EOF；严格总字节上限，不把短读视为结束。test_protocol_a1.py 中存在 ShortReadTests 七个测试方法。
- 内部异常使用 stage/line/path，不添加官方输出字段。

**[记录核实]** A1 初版记录：47 tests 通过，退出码 0；健康测试先因服务未启动失败，临时启动后重跑通过；pip check 和前端 build 通过。不得抹去首次健康失败。

**[记录核实]** A2-1 后来的验收记录称 A1 为 54 项、健康为 1 项；本次静态发现 A1 新增短读七方法，与 47→54 相符，但没有本次执行证明。早期 A1 文档未随补丁更新，不可把 47 当最新总数。

**[限制／暂停项]** 官方标注工具对 value 类型、target 页码相等的覆盖缺口仍暂停补充；负责人决定仅原样包装官方校验。annotation 原工具通过不等于所有正文要求完整满足。

### 5.3 A2-0 官方哈希调查

- **[历史验收]** 只读调查已经完成；未据此新增哈希包装业务模块。
- **[源码核实]** 项目摘要记录包含 artifact_hash.py 与 hash_fixture_expected.json。
- **[待验证]** 本次没有读取官方工具、运行 fixture 或重新核验官方原始字节；历史 fixture 的逐次命令、输出摘要和退出码未在当前项目独立报告中找到，不填造数值。
- **[设计决定]** 官方算法不可重写；源数据授权后，官方工具重新按路径打开不能自动继承 A2-1 的 HANDLE 保护，所以后续采用受控快照交接。
- **[限制]** V1.2 的计算顺序仍有“待官方工具验证”字样，不能仅因调查完成或历史 smoke 通过而认定包装实现已通过。

### 5.4 A2-1 Windows 路径安全

**[记录核实]** 当时新增四文件：security/__init__.py、path_policy.py、test_path_policy.py、A2-1 验收记录。其后 path_policy.py 又因获批 A2-1.1 增加身份描述接口。

**[源码核实]** 固定本地 NTFS 根、精确输入白名单、句柄相对遍历、普通文件限制、链接拒绝、输入只读、输出独占、资源限额、受控流及 Token 生命周期。

**[记录核实]** A2-1 专项：68 passed、2 skipped、0 failed，退出码 0。该阶段全量：123 passed、2 skipped、44 subtests passed，退出码 0；pip check 无冲突。属于历史记录，不是本次重新执行，更不是当前所有新文件合计测试数。

**[历史验收]** 有条件通过并冻结；不作无条件安全认证。两项真实链接类别未验证，详见第 8 节。

### 5.5 A2-1.1 身份描述接口

- **[历史验收＋源码核实]** 修改 path_policy.py，新增 tests/test_path_policy_identity.py；状态为已验收冻结。
- **[源码核实]** describe_authorized_input 查询已持有 HANDLE，允许已消费但流未关闭的输入 Token；拒绝已关闭/输出/非法对象；保持原64位授权检查，不重开路径、不复制 HANDLE、不改变读位置和授权大小基线。
- **[源码核实]** FileIdInfo 查询返回原生64位卷序列号、完整16字节 File ID；返回 frozen/slots 的 ImmutableInputIdentity。查询在策略锁内，前后核对原身份及大小，额外元数据观测不是原子快照。
- **[源码核实]** 测试包含真实元数据/生命周期、故障注入、结构布局、完整128位 ID、查询不重开、Event 控制的查询/关闭竞态。
- **[待验证／记录缺失]** 本次没有找到独立落盘的 A2-1.1 完整测试输出或两个 API 卷序列号实测值，不能补写精确通过数或卷值。验收状态依据负责人本次确认。
- **[设计决定]** 不把32位卷号截断/补零当成原生64位卷号的可靠对应；不改原有授权判断。不同查询时刻可能组合元数据，不能作为内容稳定证明。

### 5.6 A2-2A 与 B-0

- **[历史验收]** A2-2A 主体安全设计有条件通过；主要调查报告此前在对话，未落盘独立 Snapshot 设计文件。本阶段不曾实现 SnapshotManager。
- **[设计决定]** A 级应用级安全、受控版本源、串行复制/回读、封存、Worker 租约与退出后验证/清理。
- **[源码核实]** B-0 首批仅新增 snapshot_contracts.py 与 test_snapshot_contracts.py。
- **[历史测试]** 上一轮实际执行 246 passed，0.39s，退出码 0；30 个函数参数化为246项，未运行全量测试。
- **[负责人本次结论]** 初审发现四项缺口，纯契约暂缓冻结。不可沿用上一轮“已完成、建议验收”措辞跳过本轮审查意见。

## 6. Snapshot 契约现状与四项待修订

### 6.1 已存在的纯数据能力

**[源码核实]**

- 七个 SnapshotState，无状态转换引擎。
- SourceVersion、SnapshotJob、SnapshotEntry、ApprovedInputSet、SnapshotInventory、SnapshotLease、SnapshotPolicy、WorkerCompletion、VerificationReceipt、CleanupReceipt。
- SourceRef/FrozenSourceRef/JobRef/EntryRef/LeaseRef 及 WorkerRef/RecordRef；UUID、Manager/启动代次关联。
- ImportReceipt 仅为载荷，关联宿主代次、导入会话、源目录身份、导入版本和排空记录引用。
- EntryIdentity、CopyRecord 分开保存源/副本身份、实际大小及两份内容 SHA256。
- frozen/slots 数据类；list 在构造时转 tuple，嵌套类型严格检查。
- SHA256 格式、相对路径、NFC+casefold 保守冲突、条目重复/父目录、数值范围和预算算术校验。
- SnapshotInventory 是内部复制记录，不是官方 manifest。
- 这些数据均可构造、可复制；结构正确或相等不代表可信签发。没有生产注册表、签发器、校验进程或操作系统权限。

**[历史测试]** 曾执行：

~~~powershell
Set-Location 'C:\Users\lenovo\Desktop\RulePilot'
& 'C:\Users\lenovo\Desktop\RulePilot\.venv\Scripts\python.exe' -B -m pytest -q -p no:cacheprovider tests/test_snapshot_contracts.py
~~~

结果为246 passed，0 failed，0 skipped，退出码0。本次未运行；以上不是立即运行指令。

### 6.2 四项缺口：仅记录，不修复

| 待修订项 | 本次实际源码核对 | 后续注意事项 |
|---|---|---|
| SnapshotJob / VerificationStatus 双向一致性 | [源码核实] 目前只检查 VERIFIED 必须 PASSED、取消不能 PASSED，以及 FAILED 必须有失败记录，缺少完整反向组合约束 | [待验证] 明确允许矩阵；不要机械使用 PASSED iff VERIFIED，误伤验证后 CLEANUP_PENDING/CLEANED 保留结果的合法情形 |
| max_input_bytes ≤ max_total_bytes | [源码核实] SnapshotPolicy 当前逐字段检查整数范围，没有两字段关系检查 | [待修订] 定向修复必须同步调整相关零预算测试，不能只加检查而不复核旧测试语义 |
| RELEASED 仍 accept_results=True | [源码核实] SnapshotLease 只检查类型与 Worker/Job 关联，没有该组合限制 | [待修订] 释放后不得继续接受结果；数据校验不能代替真实退出/释放流程 |
| DEVICE / NORMAL 属性规则 | [源码核实] EntryIdentity 检查 Reparse、目录位与类型及链接数，没有 FILE_ATTRIBUTE_DEVICE 拒绝，也没有 NORMAL 组合检查 | [待验证] 修改前核对微软官方属性语义；本次没有查证所有合法组合，也没有运行反例 |

**[负责人当前结论]** 首批纯数据契约暂缓冻结，等待定向修订及再次审查。上述修复本次完全未执行。现有246项通过说明原测试集合通过，不证明四项缺口不存在。

### 6.3 句柄预算：算术已测，覆盖未证

**[源码核实＋历史测试]** required_handle_budget 的公式：

~~~text
H_required =
    H_existing + P + R + K
    + 2(D+1) + F + 3(L+1) + 4
~~~

**[设计决定]** 符号定义：

| 项 | 含义 | 后续验证义务 |
|---|---|---|
| H_existing | Manager 常驻与待清理占用 | 失败任务不能提前归还预算 |
| P | 两个 PathPolicy 根链；h(S)+2h(payload)+h(aux)，h=卷根1+根路径组件数 | 按实际根深度，重建时不能同时存活两个verify实例 |
| R | Native 根、祖先、任务、控制能力 | 明确创建/移交/释放点，避免漏算 |
| K | 线程、事件、取消、进程、Job、管道等 | Worker 与通知等实际峰值须列账 |
| 2(D+1) | 源和副本目录保护 | D不含根；隐藏/空目录计入 |
| F | 副本文件保护 | 不等于长期持有F个输入Token |
| L+1 | DFS枚举游标预留 | 根深度0；具体遍历实现需满足上界 |
| 2(L+1) | 当前源输入和输出Token路径链 | Token数量不等于HANDLE数量 |
| 4 | 元数据/权限临时2 + 源/副本通知目录2 | 通知事件另计K；原生实现必须验证这些上界 |

**[历史测试]** 候选F=256、D=128、L=16时附加项569；测试显式H_existing/P/R/K=10/30/20/40，得到669。只证明算术，不证明Native生命周期完整。

**[设计决定／待验证]** 候选8192句柄、并发任务1、单文件64MiB、总256MiB、枚举60秒、复制300秒、块64KiB仍非正式生产默认值。构造策略不代表宿主批准；P/R/K不能编造。失败关闭、守卫交接、阻塞I/O、重建与清理重叠都须后续实测。不得为测试变绿临时放宽预算。

## 7. 已确认 Snapshot 设计与接口约束

本节全部为 **[设计决定]**，除第6节纯数据表示外均 **[未实现]**。

### 7.1 安全目标

- 选择 A 级应用级安全：防恶意输入路径、普通并发/替换、链接逃逸、枚举遗漏、意外修改及失败流程。
- 不承诺抵御同一 Windows 用户完整权限恶意进程、管理员、内核、恶意驱动或所有过滤驱动。
- 第一版不引入独立用户、Windows 服务、AppContainer/LPAC。
- 普通独立 Worker + Job Object 管理进程树、超时和资源；工作目录、隐藏窗口或 subprocess 不能称沙箱。
- 不把只读属性、ACL 或两次扫描单独当成强冻结。源冻结依赖可信宿主、写会话排空和访问能力管理。
- 冻结后目录/文件防修改、完整集合、清理可靠性仍须真实 Windows 证据。

### 7.2 生命周期与数据集合

~~~text
宿主导入和排空 → ImportReceipt → 源登记/冻结
→ create_snapshot（无PathPolicy）
→ 句柄枚举与批准集合 → copy_policy
→ 批准目录创建 → 单文件授权、复制、关闭源、回读
→ 全集合复核 → 最终verify_policy → SEALED
→ Worker租约 → Worker实际退出及传输退出确认
→ verify_snapshot → release_snapshot → cleanup_snapshot
~~~

- 源采用不可原地更新的版本目录。HostImportManager 必须跟踪写任务、HANDLE、可写映射，签发凭据后保持写门关闭。
- ImportReceipt 的数据、签发能力、验证能力分离。Manager 向可信issuer注册表核验；UUID、JSON、active_writers=0 都不是证明。重启更换代次，旧凭据和残留目录不能自动信任。
- 完整批准集合包含所有应处理普通/隐藏文件和空目录，不只是 manifest 引用文件。不用 rglob 正常返回证明完整；权限异常、Reparse、默认不允许的硬链接/特殊文件/ADS 必须失败。
- 同时复制文件1；所有policy合计输入Token≤1、输出Token≤1。批准集合只保存不可变描述，不长期持有所有源Token。
- EOF不关闭Token。源Token必须关闭后才能申请回读Token；整个单文件回读与临时策略关闭成功后才处理下一个文件。
- 源和副本身份不同；实际读取与回读字节分别计算内容SHA256。身份稳定、内容稳定、集合完整和历史来源可信是不同命题。
- 没有可信历史摘要，不宣称复制内容等于过去某一原子时点的目录镜像。

### 7.3 Policy 与输出映射

- copy_policy：批准枚举完成后构造，allowed_inputs精确来自批准普通文件；create_snapshot不能提前构造。
- 每文件短期verify_policy：目标已成功创建、写完、flush并关闭后，白名单仅当前文件；回读结束、Token关闭后关闭该policy。
- 最终verify_policy：全部文件回读成功、实际集合核验后构造，白名单仅全部已验证副本；构造失败不可SEALED。
- 白名单不可原地修改；短期与最终verify实例不重叠。空文件集合可为frozenset()，空目录绝不能伪装成文件白名单。
- verify_aux是内部独立辅助输出根，与源/快照/官方/基线隔离；不向业务和Worker提供输出能力。max_output_bytes=0仍能创建空文件，不代表只读权限。
- 输出相对路径仅由Manager根据有效EntryRef一对一取得，业务不能传任意output_path。
- 目录由snapshot_windows使用自身句柄与NtCreateFile的RootDirectory相对单组件操作创建/确认；新目录独占创建、登记身份、检查卷/类型/Reparse、保留保护。未知同名对象失败，不用普通路径重试绕过。
- 正文仍用A2-1公开authorize_output/create_output独占创建。A2-1不提供mkdir，输出也没有逐文件白名单，Manager必须补足批准路径映射。
- 原生创建标志、权限/共享交接和句柄删除组合未验证；不得调用A2-1私有函数/HANDLE来绕过。

### 7.4 状态、租约、超时和清理

~~~text
正常：CREATING → SEALED → HASHING → VERIFIED → CLEANED
失败：FAILED → CLEANED
待清理：FAILED → CLEANUP_PENDING → CLEANED
验证后清理失败：VERIFIED → CLEANUP_PENDING → CLEANED
~~~

- Worker实际退出 → runner确认进程树和结果传输退出 → 可信WorkerCompletion → 验证 → 释放 → 清理。
- 完成记录绑定任务、Manager代次、Worker实例/启动标识和租约；Worker自己输出的JSON不可信。
- 验证期间租约HELD。正常路径验证成功后才能释放；失败路径必须终结失败/取消处理，验证I/O和Token也收拢后才可失败释放。
- 幂等释放仍须核对同一可信租约和实际释放记录；不能用幂等绕过未退出Worker。
- 软截止 + 取消请求 + 实际退出确认；不是硬墙钟上限。超时或取消撤销成功资格，迟到退出0不能恢复成功。
- I/O或Worker未退出时保留资源及预算，进入待清理，不提前close/delete。清理入口必须等待Worker、I/O、Token和租约均已安全收拢。
- 清理采用父目录保护、逐对象身份核验和句柄删除；不能先放开所有保护再按字符串递归删除。
- 删除能力可能与读保护共享限制冲突，交接须实测；失败不盲删新对象。
- VERIFIED后清理失败保留计算结论，但不能报告整个任务成功完成。
- 状态由Manager进程内登记维护，不靠目录marker；重启残留必须重新核验或隔离清理，不能自动恢复SEALED。

### 7.5 计划接口与模块

**[未实现]** 计划接口为 register_source_version、freeze_source_version、create_snapshot、enumerate_approved_inputs、copy_authorized_input、seal_snapshot、acquire_hash_lease、verify_snapshot、release_snapshot、cleanup_snapshot。

**[设计决定]** 责任分工：

| 模块/组件 | 职责 | 现状 |
|---|---|---|
| snapshot_contracts.py | 纯值/类型/参数校验 | 已有首批，待四项修订 |
| snapshot_manager.py | 注册表、能力核验、预算、状态、资源收拢协调 | 未实现 |
| snapshot_windows.py | 原生目录枚举、创建、身份、ACL、保护、删除 | 未实现 |
| worker_runner.py | 进程、Job、管道、取消、真实退出凭据 | 未实现 |
| HostImportManager | 导入写入跟踪、排空、签发和验证登记 | 未实现；文件范围尚须授权 |

Manager依赖契约、A2公开接口和适配端口；Windows/Runner拥有自己的原生资源，不借用A2私有HANDLE，不把Win32调用散落在Manager里。

## 8. 冻结模块保护与已知限制

### 8.1 不得擅改

**[负责人授权边界]** A1、A2-1、A2-1.1源码、测试及原验收记录保持冻结。不得为了Snapshot实现而重构、弱化校验、改变共享模式、读取私有_state/_handles或修改原测试让其通过。确需变更，先提交独立审查报告并取得单独授权。

**[源码核实]** A2公开接口是 PathPolicy、authorize_input、authorize_output、open_input、create_output、describe_authorized_input。不存在open_output。

### 8.2 A2-1 限制

**[记录核实＋源码核实]**

- 不是进程沙箱；对同用户恶意进程和恶意同进程内省没有完整隔离。
- 不证明授权前内容的历史真实性。
- 没有完整目录枚举、快照生命周期、生产ACL安全边界、目录总容量或进程预算。
- 权限测试修改临时夹具ACL，不等于模块自身实现ACL管理。
- 只选定固定本地NTFS，拒绝网络/其他文件系统/部分驱动器别名。
- 输入Token读共享限制和祖先保护不等于能阻止所有属性变更。
- 历史实验显示只有READ_ATTRIBUTES的目录HANDLE不足以阻止改名；加入FILE_LIST_DIRECTORY后本机拒绝改名。
- 历史实验允许通过FILE_WRITE_ATTRIBUTES改变已持有目录的Reparse属性。特定Junction竞态被本机1921拒绝且无根外创建副作用，不推广为所有Reparse/驱动/系统完整证明。
- 符号链接测试因1314缺权限而跳过；其他Reparse标签缺真实夹具而跳过。**均未验证，不是通过。**
- I/O失败可能留下部分输出，模块不发布/回滚/自动删除。
- 原底层CloseHandle返回值未完整检查的既有限制仍应保留；本次不修改。
- A2能力没有接入所有FastAPI/CLI业务入口，不声称全项目文件访问都已受控。

## 9. 官方 O2 协议注意事项

本节依据 **[现有V1.2设计记录、A1记录和历史决定]** 整理，本次未读取官方资料原文、执行官方命令或接触任何参考数据；实现细节应在以后获准任务中核对指定官方文件。

### 9.1 官方资料与五命令

官方只读资料包：
C:\Users\lenovo\Desktop\O2_AI商品审核官_资料包

| 命令 | 用途 | 记录的参数 |
|---|---|---|
| build | 从规则/配置生成新产物 | --rules --config --out |
| infer | 对任务和材料生成审核预测 | --input --artifacts --out |
| annotate | 按当前targets生成标注 | --input --targets --artifacts --out |
| iterate | 校验baseline及反馈，生成独立candidate | --base --feedback --input --out |
| evaluate | 独立评估插件及获准参考向量，生成报告 | --plugin --inputs --outputs --references --out |

**[未实现]** 项目尚无五命令完整CLI，不能把官方样例命令当RulePilot已实现。CLI未来不依赖前端/FastAPI在线。

### 9.2 隔离、标签和证据

- **[设计决定／协议历史记录]** build/infer/annotate/iterate不得读取参考答案、参考预测、参考标注、带答案索引、评估报告或相关缓存用于推理/调优。数据角色决定隔离，不只是目录名。
- reference仅能进入将来明确获准的独立评估流程；本文和当前任务禁止访问。hidden/正式真值不能用于开发调优，禁止递归扫描全官方包。
- pass/reject/ambiguous是业务标签；applicable/not_applicable/unknown是适用性。不能把运行错误伪装成ambiguous。
- 当前设计记录的infer错误形态是execution_status=error、label=null及非空error_code，并满足其余官方绑定；不向不允许扩展的annotation行添加错误字段。
- annotation失败单独记录，不伪造unreadable、bbox或infer结论。
- evidence必须属于当前审核单元的material_id及源page_index，关联事实与规则依据。PDF源页按记录为一基页码；页面印刷页码和裁剪后编号不能替代源页。
- bbox须保持源图/源页映射；不能用缩略图坐标、任意全图框或静默裁剪掩盖失败。PDF/OCR/坐标模块尚未实现。
- API Key、密码不写源码、产物、日志或Git；模型调用需单独授权，当前未接入。

### 9.3 官方Schema、哈希和manifest

**[源码核实]** docs/a1-official-files.json记录协议1.3.1及14项文件摘要；official.py运行时只加载其中五Schema和contracts.py，摘要一致后执行原字节；不提供任意官方文件路径或远程Schema加载。

**[记录核实]** 五Schema为input、output、annotation_task、annotation、feedback；input标题仍为Audit input v1.0，不能自行改成1.3.1。14项与随包文件SHA256.json匹配是历史核验结果，本次未重新核验官方原件。

**[源码核实：项目记录值]** artifact_hash.py预期SHA256：
cd2d7b1a3671582a2cc48b2e1e6eeaa2b3977349ecaf36c92433775b52330b18

**[设计决定／待验证]**

- artifact_hash.py与官方fixture为唯一产物哈希基准，不写“等价”替代算法，不开放exclude，不自行改变遍历、路径拼写、序列化、换行或目录内容。
- 内容复制SHA256、内部SnapshotInventory、官方artifact manifest和根摘要是不同概念。
- entry对象摘要与整个产物根摘要分开；拟定entry摘要→写manifest→包含manifest计算根摘要，baseline反馈绑定根摘要。实际顺序与fixture、manifest自引用及正式约束由后续A2-2C验证，不能只凭本段实施。
- 工具本身不是路径沙箱；隐藏文件、权限漏枚举、Junction、容量、TOCTOU必须由已批准的快照设计处理，不能仅凭工具返回摘要证明完整。
- 同项目配置同时控制官方位置和预期摘要，不能抵御配置与源码共同被篡改；官方清单本身的独立信任根/签名本次未证实。不得自动重算摘要接受新基线。

### 9.4 baseline / candidate

**[设计决定]** baseline保持只读；候选写新目录。先核验基线绑定，再处理合法反馈；失败不覆盖/激活候选，保留诊断与baseline。正式激活门槛以官方协议为准，不读取隐藏标签反复择优。日志、缓存、活动指针放在冻结产物外。

**[历史验收]** 负责人早期说明官方168文件哈希通过、官方离线smoke退出0、五接口通过。当前项目未保存足够材料供本次重现全部结果；不重新宣称核验通过，更不能把smoke的Q=1或样例分数当项目成绩。

## 10. 文档滞后、冲突与无法核实信息

| 项目 | 发现 | 如何处理 |
|---|---|---|
| README / V1.2 状态 | [源码核实] 仍写“阶段A待单独授权” | 这是当时状态；当前阶段以本任务负责人进度及本文为准，不改原文件 |
| V1.2权限方案 | [记录核实] 提到后续最小权限账户/ACL等选项 | 后续负责人已选A级、第一版不引入独立账户/AppContainer；保留原架构文件，注明后续决定 |
| A1测试数 | 初版47；后来记录54，源码增加短读七方法 | 记录阶段差异，不把47或54冒充本次跑出的结果 |
| A1/A2-1文档“后续未开始” | 老文档是阶段性快照 | 不用于否认后续已存在的path_policy/identity/contract代码 |
| A2-1验收文档标题状态 | 仍写待审查，且有两项未验证 | 用户本次确认已“有条件验收、冻结”；未验证项不消失 |
| B-0首批246通过 | 实际历史通过，但初审有四缺口 | 不矛盾：测试覆盖不足；最新结论为暂缓冻结 |
| A2-1.1精确测试总数、API卷值 | 没有独立落盘记录可核查 | 不推导或补写，保留待补证据 |
| A2-0/快照调查详细fixture输出 | 当前项目无独立完整报告 | 仅记录历史完成状态及已知限制，不虚构预期/实际摘要 |
| 服务当前运行、端口占用 | 本次未探测 | 启动说明不是服务健康证明 |
| Git远端、身份和分支 | 本次未运行Git | 不猜测，不设置 |
| 官方哈希清单独立认证来源 | 本次未验证 | 不宣称供应链真实性已认证 |

**[源码核实]** 四项Snapshot缺口与本次审查意见一致，本次没有新修复。本文不会把历史设计变成已实现安全能力。

## 11. 后续路线图与验收门槛

全部为 **[设计决定／待单独授权]**，不得一次性实施：

1. 首批契约四项定向修订：负责人明确两文件范围、合法状态矩阵和属性规则依据后实施；只改获批文件，专项测试如实记录。
2. 负责人复审这两个文件，决定是否冻结；246历史通过不能替代修订后结果。
3. B-1目录枚举与批准集合独立设计审查：原生句柄枚举、结束条件、权限错误、空/隐藏项、变化检测、资源预算及Host导入凭据衔接。
4. 单独授权B-1实现；合成数据和真实Windows证据分开，未能创建的夹具标未验证。
5. B-2复制与回读：单文件串行、Token互斥、动态短期策略与最终策略、目录映射、部分输出失败清理；基础清理不能全部留到B-5。
6. B-3封存与租约：DACL/保护交接、集合复核、唯一租约、正式SEALED提交。
7. B-4 WorkerRunner：固定启动边界、Job、管道、超时/崩溃、实际退出及可信完成记录；不把普通进程说成沙箱。
8. B-5故障恢复与清理：待清理、有界重试、崩溃残留、身份安全删除、旧epoch处理。
9. A2-2C：官方工具固定摘要/fixture、哈希包装、manifest验证，保持官方算法。
10. A2-2D：组合Windows安全验收；关键Native行为应随B阶段测试，不能都推迟到最终阶段。
11. 后续B001：重新获得业务阶段授权，先两个版本最小闭环与四层证据，再考虑模型、标注、插件、迭代和60条规则扩展。

## 12. 新 Agent 工作规范

以下均为 **[负责人工作纪律]**：

1. 先完整阅读本文，再查看实际文件。
2. 对报告里的功能逐项区分实现、设计、历史测试、未验证。
3. 不修改冻结模块；发现问题先独立审查、取得单独授权。
4. 不擅自扩大任务范围，不把建议当实现授权。
5. 只读调查不得创建代码/测试/临时产物；文档也须有明确写入授权。
6. 实现任务先明确目标、文件范围、步骤、验收、测试命令和限制。
7. Python固定项目.venv；Node/npm优先独立安装绝对路径。不改PATH或依赖。
8. 各阶段报告真实命令、退出码、通过/失败/跳过、模拟与原生证据；未执行不得写通过。
9. 不访问reference/hidden，不递归扫描官方包，不把评估结果或缓存回流推理/迭代。
10. 不提交API Key，不擅自调用模型/付费API，不执行未授权Git写操作。
11. 设计矛盾或安全能力无法可靠完成时停止并报告，不降低标准换测试通过。
12. 重要设计决定需在明确获准文件中记录，便于交接；不能据此随意改写冻结V1.2。
13. 报告不得抹去失败历史和未验证项；同用户恶意进程防护不在A级承诺内。
14. 本文没有授权全量pytest。未来测试范围以新任务为准；-B和禁pytest cache不能保证第三方工具绝不产生其他文件，仍须核验。
15. 阶段结束即停，不自动开始下一阶段。

## 13. 本次文件核验、历史摘要与执行边界

### 13.1 核验范围

**[源码核实]** 创建本文前：36个项目文件存在并计算SHA256；排除.venv、node_modules、.git及既有__pycache__/.pytest_cache，不跟随链接，不读取reference/hidden。该数字是存在与字节摘要核验数，不声称逐行审查所有前端构建产物。

**[源码核实]** 对源码、测试、README、依赖清单、V1.2、A1/A2-1记录和固定清单作针对性阅读；另外读取pyvenv.cfg、Node版本和npm安装元数据。项目包元数据31项。

**[本次授权]** 唯一写入是本文件；本次不修改源码、测试、旧文档、依赖或环境，不执行四项修复，不运行任何测试/构建/官方命令，不调用模型/付费API，不运行Git，不开启服务或ACL实验。

### 13.2 交接时关键文件 SHA256

**[源码核实]** 下表是修改前字节标识，不是自动批准新基线；摘要变化需解释来源。Snapshot两项并未冻结。

| 文件（项目根相对路径） | SHA256 |
|---|---|
| docs/RulePilot_O2协议适配与架构设计方案.md | 8cee44afdb84617058e0903a8ec163537a0058d4b512d4e5876f5483c57b6256 |
| docs/a1-official-files.json | 6b28ca636a2de66f41b62a2147db3e73058df9c3a02e52978b56f7759aad7986 |
| backend/app/protocol/official.py | bd30ead1a4242f96e05555ca00c31447f1126da2e3b747b8c2053d72fdd11d1b |
| backend/app/protocol/validation.py | 80c4317d8a66a99d6b0e74911dadaac7baac2b2fb7d78c0709ab6fd20f057a3f |
| backend/app/protocol/io.py | 4aeb8b607f75028507922f1cec5d184a67f39fc72eb6ce0d406855d789db8d20 |
| tests/test_protocol_a1.py | 9b9c5fef9a9e3f54beeacc31df8199c57d6031768123bb979bd5125b3de9f737 |
| backend/app/security/path_policy.py | 15633f78a139ceb3dd7ca1cc1416cde13d68e409e16b20a78cd35d25c40efcc8 |
| tests/test_path_policy.py | 0666392f590b2e2e26cb1419890043fc35e67dd4c6889ad72362b795e34035e0 |
| tests/test_path_policy_identity.py | 1838922a934157522df393bab14c6f068f910b6442bb71fbcb6d0a1cb027f423 |
| backend/app/security/snapshot_contracts.py | bec089636d4720fd39bf3d8ffe6e2233bd6b39858f3d32e2e847a553e3da681b |
| tests/test_snapshot_contracts.py | 02d7e1f53547658485c356df36abfc0049b0246647518ef07d66273854e7dc3c |
| backend/requirements.txt | ee2b4ea8bce472ca55d4da8345db8f4409a01b9afd03c4af7d7e991ab159c63f |
| backend/requirements.lock.txt | 465ef7c94412d964f8a5165b89b567c2943eb11972ac4183ee32cab7f0d682f3 |
| frontend/package-lock.json | d2c3ccf0000d256cb27964a9dc52595b787f35062c416b3aecc5108b208e0d69 |

**[记录核实]** A1原保留清单中六项包括V1.2、健康入口/路由、前端两源文件及健康测试，其当前摘要可与docs/a1-preserved-files.json核对。本次不运行官方来源加载器，避免把读取项目清单误说成重新验证官方文件。

### 13.3 测试证据索引

| 历史阶段 | 可核实记录 | 本次是否执行 |
|---|---|---|
| A1初版 | docs/A1协议基础建设验收记录.md：47 tests，健康失败后重跑通过，pip/build通过 | 否 |
| A1短读修正之后 | 当前源码有7个短读方法；后续A2-1文档记A1共54项 | 否，静态核对不等于测试 |
| A2-1 | docs/A2-1路径安全设计与验收记录.md：专项68通过2跳过；当时全量123通过2跳过、44子测试 | 否 |
| A2-1.1 | 负责人确认已验收；源码与专项测试存在 | 否；精确历史总数未在项目找到 |
| Snapshot首批 | 本对话上一轮终端：246 passed in 0.39s，退出码0；当前两个文件摘要与当时一致 | 否；四缺口仍未修复 |
| 官方smoke/168文件 | 负责人早期历史说明 | 否；不作为RulePilot性能成绩或本次核验 |

## 14. 明日接手指令与停止点

**[负责人当前状态]**

项目停在 **A2-2B-0 首批纯契约代码审查**。V1.2总体架构、A1、A2-1、A2-1.1保持批准/冻结；A2-1保留条件和未验证项。Snapshot设计约束不得擅改，但首批纯契约代码因四项问题 **暂缓冻结**。

**[新Agent第一件事]**

1. 完整读本文，定位snapshot_contracts.py和test_snapshot_contracts.py。
2. 只读核对四项缺口、已有测试和关键SHA256，确认有无其他人后续变更。
3. 请求或接收负责人明确的四项定向修订授权，确认状态允许矩阵、属性规则依据及只允许修改的两个文件。
4. 只有获得该新授权后，才实施修订和指定专项测试；结果再送负责人审查决定是否冻结。

**当前没有授权开始B-1、SnapshotManager、Windows适配层、WorkerRunner或HostImportManager实现，也没有授权本次修复四项问题。不要从交接文档中的计划、命令或示例推导新的实施权限。**

本文完成后，当前Agent停止；后续重要决定须在明确授权下补充可交接记录。
