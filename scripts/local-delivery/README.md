# 本地构建与收据交付

`deliver.py` 从指定 Git 提交导出源码，使用调用者提供的 O2 资料和新输出目录。选择封存根时核验原始字节；选择重新构建时运行正式 `build` 和 `load`。两种方式都生成可迁移的文件清单。此工具只在本机读写，不执行安装、激活或上传。

## 封存根

在仓库根使用 PowerShell。以下相对路径均由调用者指定，`--repo` 可指向没有 `runtime/` 的纯 Git 克隆；`--sealed`、`--public-outputs` 与 `--evidence-index` 可位于其他磁盘。请把占位符换成从发布方独立取得的摘要。

~~~powershell
$repo = (Get-Location).Path
$official = (Resolve-Path ../official).Path
$record = (Resolve-Path ../sealed-release).Path
$commit = 'cdb5f58'
$root = '<原始收据对应的外部根摘要>'
$receiptHash = '<原始评估核验文件的外部 SHA-256>'
$tool = Join-Path $repo scripts/local-delivery/deliver.py
python -B -X utf8 $tool --repo $repo --commit $commit --official $official --sealed $record --expected-root $root --public-outputs "$record/outputs" --evidence-index "$record/verification.json" --evidence-sha256 $receiptHash --out ../delivery-recorded
~~~

封存根输入包含 `artifacts/`、`trust/build.json`、`trust/config.json`、`rules.jsonl`。若归档来自本工具重新构建，同时带上 `trust/deployment-lock.json`。校验使用 Git 中的离线指纹、官方 62 条规则/版本、各条目树摘要以及外部根摘要。收据中记录的历史绝对路径按原字节保留，读回使用交付目录内的相对位置。

可省略整组公开回放参数，仅交付构建和收据。启用公开回放时，显式提供 `public.jsonl`、`annotations.jsonl` 及各自唯一的 `*.trace.json` 所在目录和原始核验文件。工具对照原核验文件中的输出/轨迹摘要，绑定正式根、审核 ID、规则版本、材料页和实际图像摘要，复制官方任务直接引用的图片。可选的 `--evidence-sha256` 可进一步核对原核验文件的外部摘要。保留审核输出、标注输出和原始核验文件原文。该入口未将公开样例当作所有规则的准确率验收。

## 从纯克隆重建

封存核验及整包读回需要 Python 3.12。实际构建需项目支持的 Windows Python、既定依赖及平台资源。可指定现成环境的解释器，或用已验证的离线 wheel 目录和克隆中的锁文件准备一个新环境。下例中 `$wheelhouse` 是明确提供的安装介质，工具不会搜索磁盘缓存。

~~~powershell
$wheelhouse = (Resolve-Path ../offline-media/wheels).Path
python -m venv ../build-env
$py = (Resolve-Path ../build-env/Scripts/python.exe).Path
& $py -m pip --isolated install --no-index --no-cache-dir --find-links $wheelhouse -r "$repo/backend/requirements.lock.txt"
& $py -m pip check
python -B -X utf8 $tool --repo $repo --commit $commit --official $official --rebuild --python $py --out ../delivery-built
~~~

新输出目录包含由本次 Git 导出和核过摘要的官方文件形成的私有部署副本。仅修改该副本中的官方根路径。随后从官方原文生成有序规则输入，调用正式 CLI，保存原始 stdout/stderr、独立构建收据，再用新进程加载 R055 3.0。对全部 62 条目另外逐项核验。新收据仅指向这次构建。依赖安装记录及部署锁参与指纹，同一提交可能产生新的根。新根下的业务回放需要重新执行。

`scripts/offline-bootstrap/check.py --official ... --out ...` 仍用于 B001 合成图的五命令演练。此处复用其 `inventory.json` 的项目和官方字节锁，62 条目交付入口无需读取此前的演练运行目录。前端依赖与完整工作台、全部规则读图回归、评分台账与评估插件仍各有独立工单。

## 读回

含进阶规则的新构建使用 `rulepilot-cli1-v2` 布局。完整交付的 `delivery.json` 给出 `ledger` 相对路径；CSV 中的 `trace_path` 相对产物根，按规则 ID 在 `build_info.json` 的 `construction_records` 找到对应建设记录。条目摘要只覆盖各自的 `engine/<规则>/<版本>` 子目录。记录证明构建和执行器绑定；样本预测的轨迹另由 infer 产生。

封存完整候选时，输入的 `trust/build.json` 须为 iterate 签发的外部收据，并带同次 `config.json`。工具核对报告内容、父根和各条目实际使用的配置，在交付索引中另列 `iteration_report` 与 `parent_root_sha256`。历史 v1 完整封存根用原提交和原收据读回，运行时仍须使用匹配版本的源码和环境。单独构建 B001 的布局保持 v1。

交付 `source.zip`、`artifacts/`、`trust/`、规则输入和 `delivery.json` 指向的文件；为使逐文件清单可核对，应移动或复制整个输出目录。将 `delivery.json` 的 SHA-256 从独立渠道交给接收者。接收端可由克隆中的同一工具离线验证，不依赖产生时的目录位置。

~~~powershell
python -B -X utf8 $tool check --bundle ../delivery-recorded --expected-manifest '<独立取得的 delivery.json 摘要>'
~~~

`delivery.json` 是完成标记，最后写入。失败时保留已产生的诊断及中间文件，下次使用新的 `--out`。旧目录、官方包、原始证据与 Git 工作区均保留。原根收据可证明所给字节与外部根相符；能否在另一解释器环境执行，需在目标环境另行加载或重建。
