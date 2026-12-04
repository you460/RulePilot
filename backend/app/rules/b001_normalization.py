"""B001 normalization from general policy 3.0; never fuzzy-match identifiers."""
from datetime import date
import re
import unicodedata


def normalize_text(value: str) -> str:
    return unicodedata.normalize("NFKC", value).strip()


def normalize_model(value: str) -> str:
    text = normalize_text(value).replace(" ", "").replace("-", "")
    return "".join(c.casefold() if "LATIN" in unicodedata.name(c, "") else c for c in text)


def normalize_material_number(value: str) -> str:
    # Official policy preserves case: lowercase qlab is invalid, not repaired.
    return normalize_text(value)


def valid_material_number(value: str) -> bool:
    return re.fullmatch(r"QLAB-[0-9]{6}", normalize_material_number(value)) is not None


def parse_date(value: str) -> date:
    text = normalize_text(value)
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text) is None:
        raise ValueError("date must be YYYY-MM-DD")
    return date.fromisoformat(text)
