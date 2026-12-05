# F03 格式规则的原创包装页图

32 个任务各引用一张 1020 × 480 的原创 PNG，源页均为 1。输入使用官方任务结构、规则版本 3.0。下一步验证提取器时，只需给业务进程 [inputs/tasks.jsonl](generated/inputs/tasks.jsonl) 与其同级的 [pages](generated/inputs/pages/)；路径以 tasks.jsonl 的父目录为基准。每行 materials 即该任务的材料清单。

## 重建与检查

从项目根目录运行。生成使用本机 PowerShell 7、System.Drawing 和 Microsoft YaHei 字体；核验另需既有 Python 环境及 A1 所指的官方协议目录。

~~~powershell
$dir = 'tests/fixtures/f03_format'
$out = Join-Path $dir ('replay-' + [guid]::NewGuid().ToString('N'))
& ./.venv/Scripts/python.exe -B -X utf8 "$dir/generate.py" --out "$out"
if ($LASTEXITCODE -ne 0) { throw '生成失败' }
& ./.venv/Scripts/python.exe -B -X utf8 "$dir/verify.py" "$out"
~~~

本次实际以 `tests/fixtures/f03_format/generated` 作首次成功输出，在另一空目录从头重建；逐文件比较 32 张图及两份 JSONL，34 个 SHA-256 全部相同。一份已验批次随夹具保存。首次开发试跑曾因 System.Drawing 构造器参数类型不明确而在保存首图前中止，修正为显式整型后完成上述两次生成。要只核对已保存批次，使用 `verify.py tests/fixtures/f03_format/generated`。

## 条文与用例

依据官方《进阶规则60条》3.0 中的相应条文、《规则总则》第 1–4、6 节及《规则口径补充说明》的材料范围、不可读与缺失、斜纹纸贴约定。所有页面都显示完整包装主面与完整标签，R018 在图中标明“双语版”，并在自造 metadata.edition 中申报。edition 是本夹具的补充数据；图片上亦可定位该标记。

|规则|任务数|第一组受控对照|其它边界|
|---|---:|---|---|
|R013|7|QLAB-000042 与 qlab-000042|五位、七位、点号、空栏、遮挡|
|R015|8|3件与 0件|负数、3.0件、一套、无单位、空栏、遮挡|
|R016|5|同一二维码旁的 https://desk.example/a 与 http://desk.example/a|空主机、仅二维码、地址文字区遮挡|
|R017|7|闰日两端相等与截止早一天|合法递增、非法闰日、仅有起端或止端、截止值遮挡|
|R018|5|双语版两栏均非空与英文栏空白|中文栏空白、英文字段整体缺失、英文值遮挡|

## 测试预期与实测边界

独立的 [expectations.jsonl](generated/test-only/expectations.jsonl) 按 audit_unit_id 关联到 rule_id、material_id、page_index、图像尺寸及 SHA-256。所有区域均为源图像素 xyxy，左、上包含，右、下排除。line_region 和 value_region 是字段检查范围；字形外可有空白。整栏缺失时，须连同 label_region 检视完整标签。printed_value 保存出图底稿，visible_value 只记录图上可见值；空字符串、无此字段、物理遮挡分别用 empty、absent、occluded 标记。遮挡时 visible_value 为 null。R016 的 25×25 QR 模块由本机已有编码器离线生成，载荷是示例地址，渲染器自带模块图。审核只看可见文字，未访问地址或测试扫码行为。

`verify.py` 对 32 个任务执行既有 A1 输入校验，核对一对一材料关联、图片摘要与所有框的范围和正面积。`check_pixels.ps1` 重新打开每张 PNG，核对尺寸、格式及取值区有墨迹或空白；对五组清晰对照，覆盖决定性字段后两图像素完全相同，覆盖前图像不同。已目视抽查五组清晰对照，并另看 10 张边界页，核实小数点、斜纹遮挡、二维码旁空白、只印起端、英文字段整体缺失等可见差异。墨迹检查不识读文字。

按条文编写的测试预期为 6 pass、21 reject、5 ambiguous。五张遮挡页均有可定位的字段名，纸贴挡住决定性值；每例的理由在 rationale 中。本次验收范围是合成夹具的内容、关联和重建，尚未测量 OCR 读数、正式 infer 判定或真实摄影版面的泛化能力。
