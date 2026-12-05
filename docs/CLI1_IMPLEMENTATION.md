# CLI-1：B001 双版本 Build 与加载验证

本阶段只新增 CLI-1 文件，不修改 B001、A1、A2、人工审核 API、前端或依赖。
正式 infer / annotate / iterate / evaluate 均未实现。项目另提供本地 load 验证入口。
本实现是应用级构建与加载校验，不是 OS 沙箱、签名系统或 SnapshotManager。

## 入口与配置

在项目 backend 目录，用项目 Python 3.12.14：

    & '..\.venv\Scripts\python.exe' -B -m app.cli build --rules RULES_JSONL --config CONFIG_JSON --out BUILD_DIR

参数由调用方明确提供；没有 HTTP 或数据库中转。
输出父目录必须已经存在，最终输出目录由程序独占创建。不要指定官方资料目录。
测试只在 pytest 的项目外临时目录构建。

规则输入从当前配置的官方公开资料包校验：
- 基础规则版本.jsonl 的固定 SHA256 为 7a443749514be3cf71db5469249a587d25bcc4ff4097dd4b0310968c25ab4289。
- 只接受其中 B001 3.0 / 3.1 的完整对应记录。
- 输入字段 version 显式转换为执行描述和 manifest 的 rule_version。
- 支持一个版本或两个版本；空输入拒绝。
- 完全相同的重复记录去重；同版本不同正文拒绝；R001 等尚不支持。
- JSON 损坏、重复 JSON 键、非有限数等由冻结 A1 公共解析入口拒绝。

CONFIG_JSON 是公开构建配置，不是密钥配置。当前允许：
- general：可省略；出现时必须等于固定官方总则正文。
- supplement：可省略；出现时必须等于固定官方补充说明正文。
- build_label：可省略，默认空字符串；最多64字符的发布标记，仅参与产物身份。
其他字段拒绝；不接受 model、任意执行器路径或自定义阈值。
空对象 {} 使用已核验官方正文，是明确的确定性默认配置，不补造商品事实。
配置使用官方 canonical 生成有效配置摘要；仅 JSON 空白或键顺序变化不代表语义配置变化。

退出码：0 成功（含已核验的幂等复用），1 构建/输入/IO失败，2 参数错误或未实现命令。
这些数字是项目约定，不冒称官方指定。
stdout 成功收据包含 path、root_sha256、artifact_versions、reused。
stderr 为结构化错误；不输出任意底层堆栈。JSON 解析错误保留阶段和行号。

## 产物布局

    BUILD_DIR/
      artifact_manifest.json
      build_info.json
      engine/B001/3.0/ （选择该版本时）
        rules/record.json
        rules/general.md
        rules/supplement.md
        sop/sop.json
        policy/policy.json
        policy/config.json
        engine/executor.json
        shared/runtime.json
      engine/B001/3.1/ （选择该版本时，结构相同）

record.json 是官方完整记录的规范化 JSON，不是伪造规则正文。
SOP 保留原文、来源文件、记录摘要、正文摘要及实际执行顺序。
policy 独立说明事实契约、依赖核验、失败行为和未实现的发布功能。
执行描述包含固定执行器 ID、版本、阈值、规则/配置/运行时摘要、artifact_version。
两个执行器 ID 分别为 rulepilot.b001.3.0 和 rulepilot.b001.3.1；
共享冻结函数的实现字节，但以显式 task.rule_version 独立选择，不能混为无版本入口。
当前 B001 代码中的阈值仍为 100 / 80，程序只核对，不改写或配置覆盖。

artifact_version 是官方 digest_obj 对执行器描述（ID、入口、版本和阈值）、协议版本、规则、有效配置、完整运行时描述、
官方来源固定摘要和绑定格式的摘要，加上版本前缀。
build_info 不放时间、机器绝对路径或随机 ID，重复输入不会因这些因素变更版本。
本阶段没有活动版本指针、增量依赖图、规则修复、激活或回滚。

## 官方哈希和清单

通过固定摘要核验后，compile/exec 官方 artifact_hash.py 的原始字节。
不写 pyc，不复制或修改官方文件，不开放 exclude 参数。
官方工具固定摘要：
cd2d7b1a3671582a2cc48b2e1e6eeaa2b3977349ecaf36c92433775b52330b18

manifest 仅包含 entries，各项仅包含：
rule_id、rule_version、artifact_version、path、sha256。
条目分别指向 engine/B001/3.0 和 engine/B001/3.1，包含该版本所有执行元数据。
先写条目内容，调用官方 path_digest，最后写 manifest；entry 不包含 manifest 本身。
根摘要在 manifest 写完后使用官方 path_digest 计算，包含 build_info 和 manifest。
根摘要仅返回给调用方，不写回目录形成自引用。

运行示例（backend 目录，ROOT_HASH 取自构建者保存在产物目录之外的可信收据）：

    & '..\.venv\Scripts\python.exe' -B -m app.cli load --artifacts BUILD_DIR --config CONFIG_JSON --root-sha256 ROOT_HASH --rule-id B001 --rule-version 3.1

CLI-1 不接收审核图片或审核材料清单，因此没有输入材料 SHA；未来审核材料的字节摘要与规则正文、运行时依赖、manifest entry 子树和完整产物根的 SHA 分属不同对象。项目级 load 接口为 load_build(directory, *, config, expected_root_sha256, version=None, rule_id="B001")。
必须接收外部保存的可信根摘要；无根摘要拒绝。
不要将“对眼前可能已经被改动的目录重新计算摘要”当作可信原始收据。
加载验证同时执行：
1. 外部根摘要匹配。
2. 严格 manifest 字段、唯一版本和固定条目路径。
3. 官方条目摘要和完整根摘要。
4. 按官方规则、有效配置及绑定记录重建期望元数据，逐字节比较。
5. 完整文件/目录集合匹配；包括隐藏文件，额外空目录也被本项目拒绝。
6. 独立运行时验证进程。
7. 再次核对产物内容。

哈希不是签名。如果攻击者可改产物、收据和可信运行代码，以上校验不证明真实性。

## 执行代码与依赖覆盖

精确文件表在 runtime.PROJECT_FILES：
- app、rules、protocol 的初始化文件；
- b001.py、b001_facts.py、b001_normalization.py；
- A1 errors.py、io.py、official.py、validation.py；
- docs/a1-official-files.json；
- backend/requirements.txt、backend/requirements.lock.txt；
- CLI-1 自身 __init__、__main__、runtime、official、build。

不包括 FastAPI 路由、AuditService、SQLite、前端、测试和实施文档，
因为本执行路径不导入或使用它们。新增模块进入执行路径时必须更新固定闭包。
修改 CLI 本身也会使旧产物失效，这是有意的严格绑定。

第三方依赖覆盖实际安装文件字节和分发版本：
pydantic、pydantic_core、annotated_types、typing_extensions、typing_inspection、
jsonschema、attrs、jsonschema_specifications、referencing、rpds_py、idna。
idna 是当前 jsonschema 可选格式检查模块实际导入的依赖，不能漏掉。
按安装元数据列出的有效负载计算每文件 SHA256，不仅比较包名或版本字符串。
同时检查包目录实际文件集合与分发清单一致，拒绝未列出的新增资源（不读取其内容）；
加载探测结束后再次核对集合，避免资源枚举引入未绑定 Schema。
新导入不在核验映射中的文件会被拒绝，不静默降级到普通 import。

同时记录 Python 完整版本、当前解释器摘要、base Python DLL、
Lib 下的 .py 和 DLLs 下的 .pyd/.dll 等 Python 安装代码摘要。
不把操作系统 DLL、内核、硬件和文件系统驱动视为已经认证。
解释器及验证器的启动链是可信计算基；不是自证程序或对抗管理员的机制。

排除：
- __pycache__、.pyc、.pyo：派生缓存，不参与源代码加载；
- 分发清单中的 ../ 控制台启动器：库执行路径不用这些入口；
- site-packages 不作为整个目录扫描：仅按固定分发名单核验；
- 日志、数据库、临时文件、前端构建产物：不属于执行依赖。
不读取环境中的 API Key 或其他凭据。

## 如何核对实际加载代码

verify_runtime 启动当前解释器的 -I -B 独立子进程。
验证器源码字节自身与绑定摘要一致后，通过 stdin 传入并 compile；
不复用父进程中的 B001 / Pydantic 模块或已有 pyc。
子进程重新建立固定依赖清单并逐项匹配。
启动时已经预加载项目模块或第三方 site-packages 模块的进程被拒绝。

Python 模块由 VerifiedLoader 直接 compile 已读取且摘要匹配的同一字节缓冲。
不是“先 hash 文件，再让普通 loader 从磁盘任选源代码或缓存”。
原生扩展的路径必须在核验映射内；其文件在加载和探测期间保留只读共享句柄，
阻止普通写入/删除。目录祖先在核验期间禁止删除/重命名。
这只在当前 Windows 应用级威胁模型下提供有界保护。

验证进程对每个选择版本调用冻结 evaluate_b001 公共接口，
使用适用场景的固定附签事实；在3.0上验证99毫米通过、100毫米拒绝，在3.1上验证79毫米通过、80毫米拒绝。每次确认规则、版本、产物版本、适用性、结论及拒绝原因。无需读取图片。
这只是执行器就绪探测，不接受业务任务，不读取图片，不是正式 infer。
版本阈值还会与冻结 THRESHOLDS 整体核对。

LoadedBuild 是验证结果，不是未来无限有效的执行租约；
验证进程结束后不返回可绕开校验的 Python 函数或 HANDLE。
未来 CLI-2 必须把真实执行放进同样受保护的加载生命周期，不能
拿 runtime_verified=True 作为之后任意进程或任意时刻代码仍未变化的证明。

## 文件生命周期与失败

只创建不存在的输出目录和文件；文件使用 xb。
未知已有目录、损坏目录、其他配置的构建均拒绝覆盖。
同一有效请求命中已有完整目录时，重新验证后返回 reused=True，不改文件时间。
普通路径扫描使用严格 scandir/lstat，不把 rglob 正常返回当作完整性证明；
然后和官方 inventory 对照，访问失败不能忽略。
拒绝 Reparse Point、硬链接、特殊文件、异常布局；
扫描仅允许本地已登记规则版本的引擎文件和根文件。最多 62 个组合、498 个普通文件、434 个子目录，产物总量上限 32 MiB，扫描深度上限 12。每个组合包含 8 个文件，另有 build_info 和最后写入的 manifest；加载时以该 manifest 选择的组合精确核对文件及目录集合。

失败保留临时/目标目录，不递归删除可能已被替换的目录。
若目录身份仍匹配且可写，新增 BUILD_FAILED.json，标明失败阶段和错误类型，
使该目录不能被当成正常完整布局加载；标记失败也会明确报告。
缺少 manifest 必定不可加载。没有完成全流程不会发出成功根摘要收据。
失败目录不自动恢复或复用，应由负责人检查后单独授权处置。

这不是完整 Snapshot 封存、ADS 内容审核或同用户恶意进程隔离能力。
路径/句柄保护只覆盖本次受控读取与构建验证生命周期。

## 测试与边界

专项测试位于 tests/test_cli_build.py，使用项目外 pytest 临时目录。
真实冻结文件不修改。执行器变化测试修改隔离副本；
依赖变化测试明确使用临时负载替换的故障注入，不改安装依赖。
真实官方哈希 fixture 仅用于哈希一致性，不读取参考答案。

执行命令：
    & '.\.venv\Scripts\python.exe' -B -m pytest -p no:cacheprovider tests/test_cli_build.py -q

本轮执行结果以交付终端报告为准，不把历史结果当成此次结果。

真实局限：
- 仅 B001 两版本；无正式 infer、图像提取、60条规则、标注、迭代、插件。
- 官方 A1 的绝对 official_root 配置保持原状，不能宣称跨机器部署已经解决。
- 依赖完整指纹校验有启动成本；不为速度缓存或跳过校验。
- 不支持任意替换解释器或 Python 版本，要求 3.12.14 / Windows。
- 不更改既有 RuleClarificationRequired 语义。
- SOP/policy 描述固定执行能力，不声称已完成全部官方建设和产品验收。
