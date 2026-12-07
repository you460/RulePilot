"""Official B001 annotation adapter. Only successful targets enter official JSONL."""
import io
import math
import re
from uuid import uuid4

from app.protocol.io import dumps, read_jsonl, write_jsonl
from app.protocol.validation import validate_schema, validate_semantics
from app.security.path_policy import PathPolicy
from .infer import verified_batch, write_result
from .runtime import ARTIFACT_KEYS, BuildError, MAX_BYTES


KEYS = ("annotation_id","audit_unit_id","material_id","page_index")


def targets_from(data):
    targets = read_jsonl(io.BytesIO(data),check=lambda row,line: validate_schema("annotation_task",row,line=line))
    if len({t["annotation_id"] for t in targets}) != len(targets):
        raise BuildError("duplicate_annotation_id")
    return targets


def validate_row(row, task, target, line=None):
    validate_semantics("annotation",row,task=task,target=target,line=line)
    if any(type(row[k]) is not type(target[k]) or row[k]!=target[k] for k in KEYS):
        raise BuildError("annotation_target_mismatch")
    if row["status"]=="unreadable":
        if row["value"] is not None:
            raise BuildError("unreadable_requires_null")
    elif type(row["value"]) is not str or not row["value"].strip():
        raise BuildError("annotation_requires_text")
    box=row["bbox"]
    if (not all(type(n) in (int,float) and math.isfinite(n) and 0<=n<=1 for n in box)
            or not (box[0]<box[2] and box[1]<box[3]) or box==[0,0,1,1]):
        raise BuildError("invalid_annotation_bbox")


def matrix_value(target, record, observed):
    # The protocol gives free text. Only accept instructions with two explicit axis labels.
    label = r"[A-Za-z0-9][A-Za-z0-9_-]*"
    axis = rf"(行|列)(?:标签|标)?(?:为)?[ =:：]*[「“\"]?({label})[」”\"]?"
    syntax = (rf"(?:提取)?(?:指定材料中的?)?矩阵(?:中)?[，,:： ]*"
              rf"{axis}[，,、 ]+{axis}"
              r"(?:所?对应的?)?单元格(?:的)?(?:图例)?状态文字[。.]?")
    match = re.fullmatch(syntax,target["target"].strip())
    if not match or match[1]==match[3]:
        raise BuildError("unsupported_annotation_target")
    axes = {match[1]:match[2],match[3]:match[4]}
    source = (target["material_id"], target["page_index"])
    tables = [t for t in record["facts"] if (t["source"]["material_id"],t["source"]["page_index"])==source]
    if len(tables)==1 and tables[0]["layout"]=="矩阵轴或点标图例未确认":
        raise BuildError("matrix_legend_or_axes_unconfirmed")
    if len(tables)!=1 or not tables[0]["identified"] or "vertical_px" not in observed:
        raise BuildError("matrix_not_located")
    cells = tables[0]["cells"]
    row_label,col_label = axes["行"],axes["列"]
    # An unread axis could duplicate the requested label.
    if any(not c.get("component") or not c.get("model") for c in cells):
        raise BuildError("matrix_axis_unconfirmed")
    matches = [c for c in cells if (c["component"],c["model"])==(row_label,col_label)]
    if len(matches)!=1:
        raise BuildError("matrix_cell_not_unique" if matches else "matrix_cell_not_found")
    cell = matches[0]
    box = cell["cell"]["bbox"]
    legend = observed["matrix_legend"]
    dots = {item["wording"] for item in legend if item["symbol"] in {"黑点","实心点"}}
    blanks = {item["wording"] for item in legend if item["symbol"]=="空白"}
    if dots!={"一条对应记录"} or len(blanks)!=1 or not blanks <= {"无记录","没有对应记录"}:
        raise BuildError("matrix_legend_unconfirmed")
    if cell.get("marked") is None:
        if [cell["row"],cell["column"]] in observed["covered_matrix_cells"]:
            return dict(status="unreadable",value=None,bbox=box)
        raise BuildError("matrix_symbol_unconfirmed")
    return dict(status="value",value=next(iter(dots if cell["marked"] else blanks)),bbox=box)


def resolve_target(target, task, record, prediction, *, data_root=None):
    from .universal_annotate import resolve_matrix_flexible, resolve_universal_field
    source=(target["material_id"],target["page_index"])
    if task is None:
        raise BuildError("target_task_not_found")
    if source not in {(m["material_id"],m["page_index"]) for m in task["materials"]}:
        raise BuildError("target_material_page_not_found")
    if not prediction or prediction["execution_status"]!="completed" or prediction["label"] is None:
        raise BuildError(record.get("failure","audit_not_completed"))
    observed=[obs for obs in record["observations"]
              if (obs["material"]["material_id"],obs["material"]["page_index"])==source]
    if len(observed)!=1:
        raise BuildError("target_observation_not_unique")
    if task["rule_id"]=="R050":
        try:
            return {**{k:target[k] for k in KEYS}, "label":prediction["label"],
                    **matrix_value(target,record,observed[0])}
        except BuildError:
            flex = resolve_matrix_flexible(target, record, observed[0])
            if flex is not None:
                return {**{k:target[k] for k in KEYS}, "label":prediction["label"], **flex}
    if task["rule_id"]=="B001":
        fields = re.findall(r"(材料编号|型号)(?:的)?完整(?:文本)?行", re.sub(r"\s+","",target["target"]))
        if len(fields)==1 and "不含字段名" not in target["target"] and "不包含字段名" not in target["target"]:
            field = "model" if fields[0]=="型号" else "material_number"
            observed_line = observed[0].get("annotation_lines",{}).get(field)
            if observed_line and "failure" not in observed_line and "status" in observed_line:
                row = {k:target[k] for k in KEYS}
                row.update(label=prediction["label"],**{k:observed_line[k] for k in ("status","value","bbox")})
                return row
    universal = resolve_universal_field(target, task, observed[0], data_root=data_root)
    if universal is not None:
        row = {k:target[k] for k in KEYS}
        row.update(label=prediction["label"], **{k:universal[k] for k in ("status","value","bbox")})
        return row
    raise BuildError("target_line_not_located")


def annotate(input_file, targets_file, artifacts, out):
    source, directory, output, tasks, targets, predictions, trace = verified_batch(
        input_file, artifacts, out, targets_file)
    by_unit = {t["audit_unit_id"]:t for t in tasks}
    by_id = {t["annotation_id"]:t for t in targets}
    records = {r["audit_unit_id"]:r for r in trace["records"]}
    audits = {p["audit_unit_id"]:p for p in predictions}
    for unit,prediction in audits.items():
        validate_semantics("output",prediction,task=by_unit[unit],
                           expected_artifact_version=trace["artifact_versions"][ARTIFACT_KEYS[by_unit[unit]["rule_id"],by_unit[unit]["rule_version"]]])
        records[unit]["prediction"] = prediction
    failures = []
    rows = []
    for target in targets:
        unit = target["audit_unit_id"]
        try:
            row = resolve_target(target,by_unit.get(unit),records.get(unit,{}),audits.get(unit), data_root=source.parent)
        except BuildError as exc:
            failures.append({**{k:target[k] for k in KEYS},"error":exc.code})
        else:
            rows.append(row)

    def check(row,line):
        validate_row(row,by_unit[row["audit_unit_id"]],by_id[row["annotation_id"]],line)

    stream = io.BytesIO()
    write_jsonl(stream,rows,check=check)
    trace["target_failures"] = failures
    trace_name = output.name+"."+uuid4().hex+".trace.json"
    with PathPolicy(source.parent,directory,(),MAX_BYTES,MAX_BYTES) as policy:
        write_result(policy,trace_name,dumps(trace))
        write_result(policy,output.name,stream.getvalue())
    return dict(annotations=len(rows),errors=len(failures),trace=str(directory/trace_name))
