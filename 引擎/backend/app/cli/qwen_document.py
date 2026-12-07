"""Transcribe visible certificate fields without supplying a declared page count or model."""
from app.rules.r003 import CertificatePage
from app.rules.f08_fields import Entry, FieldsPage

PROMPTS = {
    "R003": """只读本图，不用文件名、提交顺序或其他元数据猜测。识别这是证明文件的一页吗？只抄印在该页上的文件页码和总页数，批次号、工序号不能作为页码。只输出JSON对象：certificate(布尔), number(印刷页号整数或null), total(印刷总页数整数或null), raw(实际可见页码文字，无法完整读出填null), basis(简短可见依据)。遮挡的页号不要补全。""",
    "R045": """只读取证明文件自身的“覆盖型号”字段，不使用送检型号、设备型号或模板编号补全。只输出JSON对象：certificate(是否证明文件页，布尔), field_name(字段名原文或null), value(逐项完整转录，保留印刷次序、通配符、系列字样及分隔符；无法完整读取填null), complete(是否完整可核对覆盖范围，布尔), basis(简短原图依据)。""",
}

def parse(rule, answer, source):
    identified = answer["certificate"]
    if type(identified) is not bool or not isinstance(answer.get("basis"), str):
        raise ValueError("invalid_certificate_identity")
    if rule == "R003":
        number,total,raw = (answer[k] for k in ("number","total","raw"))
        if any(n is not None and type(n) is not int for n in (number,total)):
            raise ValueError("invalid_printed_number")
        if raw is not None and not isinstance(raw,str):
            raise ValueError("invalid_printed_text")
        return CertificatePage(source=source, identified=identified, number=number if raw else None,
                               total=total if raw else None, raw=raw, basis=answer["basis"])
    name,value,complete = (answer[k] for k in ("field_name","value","complete"))
    if type(complete) is not bool or (value is not None and not isinstance(value,str)):
        raise ValueError("invalid_model_list")
    entries=[]
    if isinstance(name,str) and name.strip(" ：:")=="覆盖型号":
        entries.append(Entry(source=source,name="覆盖型号",value=value))
    return FieldsPage(source=source,identified=identified,first=None,pagination=None,
                      complete=complete,entries=entries,basis=answer["basis"])
