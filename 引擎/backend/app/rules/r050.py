"""Compare the identity/model pairs on a certificate with the declared inventory."""
from collections import Counter
from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_model, normalize_text

QUOTE="证明文件组件表中的 component_id 与型号配对须和申报清单逐项一致。型号集合相同但对应到不同组件 ID 仍不符合。"


class Pair(StrictModel):
    row: int
    column: int
    cell: Source
    component: str | None
    component_source: Source
    model: str | None
    model_source: Source
    marked: bool | None


class ComponentTable(StrictModel):
    source: Source
    identified: bool
    complete: bool
    layout: str
    complete_axes: bool = False
    printed_page: int | None = None
    printed_total: int | None = None
    cells: list[Pair]


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R050","3.0"):
        raise ValueError("unsupported rule")
    metadata=task["metadata"]
    declared=metadata.get("declared_components")
    expected={}
    valid=isinstance(declared,list)
    for entry in declared if valid else []:
        if not isinstance(entry,dict) or not all(isinstance(entry.get(k),str) and entry[k].strip() for k in ("component_id","model")):
            valid=False
            break
        key=normalize_text(entry["component_id"])
        if key in expected:
            valid=False
        expected[key]=normalize_model(entry["model"])
        if not expected[key]:
            valid=False
    members={(m["material_id"],m["page_index"]) for m in task["materials"] if m["role"]=="certificate_pages"}
    evidence=[]
    complete=set()
    records=[]
    known_blank=set()
    row_keys=[]
    docs=set()
    matrix_seen=False
    unknown_cell=None
    for table in facts:
        src=table.source
        key=(src.material_id,src.page_index)
        if key not in members:
            continue
        context=metadata.get("material_context",{}).get(src.material_id,{})
        doc=context.get("document_id")
        docs.add(("document",doc) if doc else ("material",src.material_id))
        def cite(ref,text):
            if (ref.material_id,ref.page_index)!=key:
                raise ValueError("cell outside certificate page")
            item=dict(ref.model_dump(exclude_none=True),fact=text,rule_quote=QUOTE)
            if item not in evidence:
                evidence.append(item)
        cite(src,f"组件表检查范围（{table.layout}），"+("已完整读取。" if table.complete else "存在未确认区域。"))
        if table.complete and table.identified:
            complete.add(key)
        matrix_seen |= table.layout == '行组件、列型号的点标矩阵'
        rows={}
        for cell in table.cells:
            if cell.component is not None:
                cite(cell.component_source,f"第 {cell.row} 行组件 ID 原读数 {cell.component}。")
                rows[cell.row]=normalize_text(cell.component)
            else:
                cite(cell.component_source,f"第 {cell.row} 行组件 ID 不可确认。")
            if cell.model is not None:
                cite(cell.model_source,f"第 {cell.row} 行对应的型号列 {cell.column} 原读数 {cell.model}。")
            else:
                cite(cell.model_source,f"第 {cell.row} 行对应的型号列 {cell.column} 不可确认。")
            if unknown_cell is None and (cell.marked is None or cell.component is None or cell.model is None):
                unknown_cell=f"源页 {src.page_index} 第 {cell.row} 行、第 {cell.column} 列"
            state={True:"有对应记录",False:"空白，无记录",None:"不可确认"}[cell.marked]
            cite(cell.cell,f"第 {cell.row} 行、第 {cell.column} 列：{state}。")
            if len(members)==1 and table.complete_axes and cell.marked is False and cell.component and cell.model:
                known_blank.add((normalize_text(cell.component),normalize_model(cell.model)))
            if cell.marked and cell.component and cell.model:
                records.append((normalize_text(cell.component),normalize_model(cell.model)))
        row_keys.extend(rows.values())
    def result(label,code,reason):
        if matrix_seen:
            reason = "按图例以行为组件、列为型号，逐格核对实心点对应的记录。" + reason
        return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)
    if not valid:
        return result("ambiguous","declaration_unconfirmed","申报清单缺失、键重复或字段不完整，无法建立唯一配对。")
    if len(docs)>1:
        return result("ambiguous","document_unconfirmed","多页材料无法唯一绑定到同一组件表。")
    repeated={k for k,n in Counter(row_keys).items() if n>1}
    for key,model in records:
        if key not in repeated and (key not in expected or expected[key]!=model):
            declaration=f"申报为 {expected[key]}" if key in expected else "申报清单中没有该组件 ID"
            return result("reject","component_pair_mismatch",f"可见配对 {key} → {model}，{declaration}。已确认的错配足以拒绝。")
    if repeated:
        return result("ambiguous","component_key_repeated","可见组件 ID 在不同行重复，无法建立唯一对应。")
    totals={t.printed_total for t in facts if t.printed_total is not None}
    if metadata.get("expected_page_count") is not None:
        totals.add(metadata["expected_page_count"] if type(metadata["expected_page_count"]) is int else 0)
    if totals:
        n=next(iter(totals))
        pages={t.printed_page for t in facts if t.printed_page is not None}
        if len(totals)!=1 or n<1 or (n>1 and (len(pages)!=n or min(pages,default=0)!=1 or max(pages,default=0)!=n)):
            return result("ambiguous","table_incomplete","已知总页数与可核验的印刷页码未建立完整覆盖。")
    if known_blank.intersection(expected.items()):
        return result("reject","declared_cell_blank","完整且轴标题唯一的矩阵中，申报配对所在的单元格可证为空。")
    if complete!=members or not members:
        reason=f"{unknown_cell}的配对信息不可确认，不能用申报值补全。" if unknown_cell else "组件表、表头或单元格未读全。"
        return result("ambiguous","table_incomplete",reason)
    if dict(records)!=expected or len(records)!=len(expected):
        missing=sorted(expected.keys()-dict(records).keys())
        reason=f"完整组件表缺少申报组件 {missing[0]} 的配对记录。" if missing else "完整组件表的配对条数或成员与申报清单不同。"
        return result("reject","component_inventory_differs",reason)
    return result("pass","component_pairs_match","完整组件表中每个组件 ID 与申报型号逐项对应。")

def readiness():
    src=Source(material_id="probe",page_index=1)
    task=dict(rule_id="R050",rule_version="3.0",materials=[dict(material_id="probe",page_index=1,role="certificate_pages")],
              metadata=dict(declared_components=[dict(component_id="x",model="K2"),dict(component_id="y",model="R8")]))
    cells=[Pair(row=i,column=2,cell=src,component=k,component_source=src,model=v,model_source=src,marked=True)
           for i,(k,v) in enumerate((("y","K2"),("x","R8")),1)]
    table=ComponentTable(source=src,identified=True,complete=True,layout="probe",cells=cells)
    if evaluate(task,[table])["reason_code"]!="component_pair_mismatch":
        raise ValueError("R050 readiness failed")
