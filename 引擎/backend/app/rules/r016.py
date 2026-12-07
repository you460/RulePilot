"""Apply the literal R016 prefix and host requirements to visible address evidence."""
from typing import Literal
from urllib.parse import urlsplit
from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_text

QUOTE = "包装“支持地址”须以 https:// 开头并具有非空主机名。只印二维码而无可见地址文字不满足本条；不要求联网访问。"


class AddressField(StrictModel):
    source: Source
    state: Literal["text","blank","occluded","unknown"]
    text: str | None = None
    basis: str
    code_visible: bool = False


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R016","3.0"):
        raise ValueError("unsupported rule")
    evidence = []
    failures = []
    uncertain = []
    for material, field in zip(task["materials"], facts, strict=True):
        if (field.source.material_id,field.source.page_index)!=(material["material_id"],material["page_index"]):
            raise ValueError("address observation outside source page")
        if material["role"] != "package_photos":
            continue
        detail = field.basis
        if field.state == "text":
            if field.text is None:
                raise ValueError("missing transcribed value")
            detail += f"。图上原值 {field.text}"
            value = normalize_text(field.text)
            if not value.startswith("https://"):
                failures.append(("address_prefix_invalid","可读地址缺少规定的 https:// 前缀。"))
            else:
                try:
                    host = urlsplit(value).hostname
                except ValueError:
                    uncertain.append(("address_host_unconfirmed","地址语法使主机部分无法可靠分离。"))
                else:
                    if not host:
                        failures.append(("address_host_missing","规定前缀之后没有主机名。"))
        elif field.state == "blank":
            code = "code_without_address" if field.code_visible else "address_blank"
            failures.append((code,"完整取值区域没有可见地址文字。"))
        elif field.state == "occluded":
            uncertain.append(("address_occluded","物理遮挡覆盖地址，无法核对前缀和主机名。"))
        else:
            uncertain.append(("address_unconfirmed",field.basis))
        evidence.append(dict(field.source.model_dump(exclude_none=True),fact=detail,rule_quote=QUOTE))
    if failures:
        label,(code,reason)="reject",failures[0]
    elif uncertain or not evidence:
        label,(code,reason)="ambiguous",(uncertain or [("address_unconfirmed","未能确认包装地址区域。")])[0]
    else:
        label,code,reason="pass","address_format_valid","可见地址以 https:// 开头且主机名非空。"
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)


def readiness():
    material=dict(material_id="readiness",page_index=1,role="package_photos")
    task=dict(rule_id="R016",rule_version="3.0",materials=[material])
    ref=Source(material_id="readiness",page_index=1)
    for value,code in [("https://example.test","address_format_valid"),("https:///a","address_host_missing"),
                       ("example.test","address_prefix_invalid")]:
        if evaluate(task,[AddressField(source=ref,state="text",text=value,basis="readiness")])["reason_code"]!=code:
            raise ValueError("R016 readiness")
