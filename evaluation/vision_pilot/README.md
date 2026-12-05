# R007 / R047 视觉证据试点

视觉模型从图片提取载体、字段状态、原文和区域；本机裁决使用 RulePilot 的规则函数。下面的离线入口读取封存的证据，验证材料身份和 SHA-256，重算 R047 第二批确认集的结论。网络试验与发布版的默认审核入口分开运行。证据包内保存了两次冻结的代码、真实响应、图片、预期和分项收据。

在项目根目录解压 `vision-pilot-17-evidence.zip` 到一个新目录（例如 `runtime/vision-17-review`），执行：

~~~powershell
$review = 'runtime/vision-17-review'
.venv/Scripts/python.exe -B -X utf8 evaluation/vision_pilot/replay.py --inputs "$review/vision-confirm-17/inputs/tasks.jsonl" --trace "$review/vision-pilot-17/v2/trace.json" --lock "$review/vision-pilot-17/v2/lock.json" --out "$review/replayed.jsonl"
~~~

两条输出分别对应证件版本冲突和仅提交外包装。重放使用原 trace_id；latency_ms 记录此次本地裁决耗时。只重放可信来源的本机实验数据。原始模型计量、各版本边界及失败案例见[试点评估](../../docs/VISION_PILOT_17.md)。
