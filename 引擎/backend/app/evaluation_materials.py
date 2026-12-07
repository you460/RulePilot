"""Prepare bounded, referenced PNG snapshots for trusted evaluation plugins."""
import base64
import os
from pathlib import Path
import tempfile

from app.security.path_policy import PathPolicy, PathPolicyError, authorize_input, open_input

LIMIT = 32 * 1024 * 1024


def referenced_pages(tasks, outputs, input_file, protected, reader):
    root = Path(os.path.abspath(input_file.parent))
    by_id = {}
    for task in tasks:
        if reader.input_errors(task):
            raise ValueError("invalid input task")
        uid = task["audit_unit_id"]
        if uid in by_id:
            raise ValueError("duplicate input task")
        by_id[uid] = task
    pages = {}
    remaining = LIMIT
    runtime = Path(__file__).resolve().parents[2] / "runtime"
    runtime.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=runtime) as scratch:
        for output in outputs:
            if not isinstance(output, dict) or not isinstance(output.get("audit_unit_id"), str):
                continue
            task = by_id.get(output["audit_unit_id"])
            if not task or any(output.get(k) != task[k] for k in ("rule_id","rule_version")):
                continue
            materials = {(m["material_id"],m["page_index"]):m for m in task["materials"]}
            refs = output.get("evidence")
            if not isinstance(refs, list):
                continue
            for ref in refs:
                if (not isinstance(ref, dict) or not isinstance(ref.get("material_id"), str)
                        or type(ref.get("page_index")) is not int):
                    continue
                m = materials.get((ref["material_id"],ref["page_index"]))
                if not m or m["media_type"] != "image/png" or not reader.bbox_ok(ref.get("bbox")):
                    continue
                name = m["relative_path"]
                if name in pages:
                    continue
                if (root/name).absolute() in protected or not name.lower().endswith(".png"):
                    pages[name] = {"error":"not_an_allowed_png"}
                    continue
                if not remaining:
                    pages[name] = {"error":"material_budget_exhausted"}
                    continue
                try:
                    with PathPolicy(root, Path(scratch), [name], remaining, 0) as policy:
                        with authorize_input(policy,name) as token, open_input(token) as stream:
                            data = stream.read()
                    if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
                        pages[name] = {"error":"invalid_png"}
                    else:
                        pages[name] = {"png":base64.b64encode(data).decode("ascii")}
                        remaining -= len(data)
                except (PathPolicyError,OSError) as exc:
                    pages[name] = {"error":"material_read_failed","detail":type(exc).__name__}
    return pages
