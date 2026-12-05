# R007 / R047 视觉证据试点

视觉模型从图片提取载体、字段状态、原文和区域；本机裁决使用 RulePilot 的规则函数。下面的离线入口读取封存的证据，验证材料身份和 SHA-256，重算 R047 第二批确认集的结论。网络试验与发布版的默认审核入口分开运行。证据包内保存了两次冻结的代码、真实响应、图片、预期和分项收据。

在项目根目录解压 `vision-pilot-17-evidence.zip` 到一个新目录（例如 `runtime/vision-17-review`），执行：

~~~powershell
$review = 'runtime/vision-17-review'
.venv/Scripts/python.exe -B -X utf8 evaluation/vision_pilot/replay.py --inputs "$review/vision-confirm-17/inputs/tasks.jsonl" --trace "$review/vision-pilot-17/v2/trace.json" --lock "$review/vision-pilot-17/v2/lock.json" --out "$review/replayed.jsonl"
~~~

两条输出分别对应证件版本冲突和仅提交外包装。重放使用原 trace_id；latency_ms 记录此次本地裁决耗时。只重放可信来源的本机实验数据。原始模型计量、各版本边界及失败案例见[试点评估](../../docs/VISION_PILOT_17.md)。

## 用冻结视觉证据重跑字段定位

从本轮研究包解压得到 vision-blind-18 与 vision-loc-18 两个目录。Windows 上需可用的简体中文 OCR。以下命令在本地重新读图，不调用网关；输出目录须已存在。

~~~powershell
$review = 'runtime/vision-18-review'
.venv/Scripts/python.exe -B -X utf8 evaluation/vision_pilot/locate.py --inputs "$review/vision-blind-18/inputs/tasks.jsonl" --trace "$review/vision-loc-18/trace.json" --out "$review/located.json"
~~~

加上 `--crop-retry` 可复跑揭晓后验证的局部裁区方案。比较时查看每份材料的 original、refined 和 reason。两种定位方法的适用范围与已知误拒见[字段定位评估](../../docs/VISION_LOC_18.md)。
