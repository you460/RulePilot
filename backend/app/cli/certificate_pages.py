"""Printed certificate pagination, independent of source-file page_index."""
import re

PAGE_AND_TOTAL = re.compile(r"第([0-9]{1,4})页[/，,]?共([0-9]{1,4})页")


def certificate_title(text):
    return re.match(r"^证明文件(?:/|档案|$)", text)


def printed_pairs(lines):
    return [(int(m[1]), int(m[2])) for text, _ in lines for m in PAGE_AND_TOTAL.finditer(text)]
