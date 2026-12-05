"""Rebuild original F03 PNG tasks and separate test expectations in a fresh directory."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from uuid import NAMESPACE_URL, uuid5

HERE = Path(__file__).resolve().parent
SIZE = (1020, 480)
# Each row is (visible value, ...). None omits the field and its caption entirely.
# A covered index renders the printed value first and then an opaque paper strip.
FIELDS = {
    "R013": ["材料编号"], "R015": ["件数"], "R016": ["支持地址"],
    "R017": ["启用日", "截止日"], "R018": ["产品名称", "Product Name"],
}
# First two entries of each rule form a controlled pair.
CASES = {
    "R013": [
        (["QLAB-000042"], "pass", "六位数字保留前导零"),
        (["qlab-000042"], "reject", "前缀小写"),
        (["QLAB-00042"], "reject", "数字只有五位"),
        (["QLAB-0000042"], "reject", "数字有七位"),
        (["QLAB.000042"], "reject", "分隔符为点号"),
        ([""], "reject", "完整可见的栏内无编号"),
        (["QLAB-000042"], "ambiguous", "编号被遮挡", 0),
    ],
    "R015": [
        (["3件"], "pass", "正整数附单位"),
        (["0件"], "reject", "件数为零"),
        (["-3件"], "reject", "负数"),
        (["3.0件"], "reject", "虽数值为整数，印有小数点"),
        (["一套"], "reject", "仅印一套"),
        (["3"], "reject", "无件字单位"),
        ([""], "reject", "件数栏清晰空白"),
        (["3件"], "ambiguous", "数量及单位被遮挡", 0),
    ],
    "R016": [
        (["https://desk.example/a"], "pass", "可见 HTTPS 地址且主机非空"),
        (["http://desk.example/a"], "reject", "可见文字使用 HTTP"),
        (["https:///a"], "reject", "主机名为空"),
        ([""], "reject", "只有二维码，完整地址栏无文字"),
        (["https://desk.example/a"], "ambiguous", "可见二维码，地址文字区被遮挡", 0),
    ],
    "R017": [
        (["2028-02-29","2028-02-29"], "pass", "合法闰日且两端相等"),
        (["2028-02-29","2028-02-28"], "reject", "截止早于启用"),
        (["2028-02-29","2028-03-01"], "pass", "启用早于截止"),
        (["2027-02-29","2028-03-01"], "reject", "启用日不是合法公历日期"),
        (["2028-02-29",None], "reject", "标签完整可见，仅印启用端"),
        ([None,"2028-03-01"], "reject", "标签完整可见，仅印截止端"),
        (["2028-02-29","2028-03-01"], "ambiguous", "截止栏标题可见，日期被遮挡", 1),
    ],
    "R018": [
        (["桌面收纳盒","Studio Caddy"], "pass", "双语版两栏均非空，不要求逐字互译"),
        (["桌面收纳盒",""], "reject", "英文栏清晰空白"),
        (["","Studio Caddy"], "reject", "中文栏清晰空白"),
        (["桌面收纳盒",None], "reject", "完整标签没有英文字段"),
        (["桌面收纳盒","Studio Caddy"], "ambiguous", "英文栏标题可见，值被遮挡", 1),
    ],
}


def opaque(kind, serial):
    return uuid5(NAMESPACE_URL, f"rulepilot:original:f03:v1:{kind}:{serial}").hex


def dump_lines(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows),
                    encoding="utf8", newline="\n")


def generate(out):
    if out.exists():
        raise SystemExit(f"Choose a new output directory: {out}")
    production = out / "inputs"
    images = production / "pages"
    images.mkdir(parents=True)
    oracle = out / "test-only"
    oracle.mkdir()
    tasks, pages, expected = [], [], []
    for rule, cases in CASES.items():
        for index, (values, label, basis, *covered) in enumerate(cases):
            serial = len(tasks)
            material = opaque("material", serial)
            filename = opaque("image", serial) + ".png"
            task_id = opaque("task", serial)
            heading = "双语版" if rule == "R018" else "包装标签"
            fields, drawing = [], []
            for i, (name, value) in enumerate(zip(FIELDS[rule], values, strict=True)):
                y = 190 + 92*i
                is_covered = i in covered
                state = ("occluded" if is_covered else "absent" if value is None
                         else "empty" if not value else "visible")
                drawing.append(dict(name=name if value is not None else None, text=value,
                                    cover=is_covered, y=y))
                fields.append(dict(field=name, visible_caption=name if value is not None else None,
                                   printed_value=value, visible_value=None if is_covered else value,
                                   state=state, line_region=[90,y,776,y+52],
                                   value_region=[346,y,775,y+52],
                                   occluder_region=[346,y,773,y+51] if is_covered else None))
            spec = dict(material_id=material, page_index=1, role="package_photos",
                        relative_path="pages/"+filename, media_type="image/png")
            meta = {"material_context": {material: {"source_type": "photo"}}}
            if rule == "R018":
                meta["edition"] = heading
            tasks.append(dict(audit_unit_id=task_id, sample_id=opaque("sample",serial),
                              rule_id=rule, rule_version="3.0", review_date="2028-04-10",
                              materials=[spec], metadata=meta))
            pages.append(dict(file=filename, width=SIZE[0], height=SIZE[1],
                              heading=heading, qr=rule=="R016", rows=drawing))
            expected.append(dict(audit_unit_id=task_id, rule_id=rule, rule_version="3.0",
                                 material_id=material, page_index=1, path=spec["relative_path"],
                                 size=SIZE, package_region=[32,26,989,455],
                                 label_region=[62,102,961,423], fields=fields,
                                 edition_region=[84,114,250,161] if rule=="R018" else None,
                                 qr_region=[768,237,933,402] if rule=="R016" else None,
                                 controlled_pair_position=index+1 if index<2 else None,
                                 applicability="applicable", expected_label=label, rationale=basis))
    subprocess.run(["pwsh","-NoProfile","-NonInteractive","-File",str(HERE/"render.ps1"),
                    "-Directory",str(images)],input=json.dumps(pages,ensure_ascii=False).encode(),check=True)
    for row in expected:
        row["sha256"] = hashlib.sha256((production/row["path"]).read_bytes()).hexdigest()
    dump_lines(production/"tasks.jsonl", tasks)
    dump_lines(oracle/"expectations.jsonl", expected)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out",type=Path,required=True)
    generate(ap.parse_args().out.resolve())
