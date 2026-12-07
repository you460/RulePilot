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
                if not m or m["media_type"] not in ("image/png", "image/jpeg", "application/pdf") or not reader.bbox_ok(ref.get("bbox")):
                    continue
                name = m["relative_path"]
                page_key = f"{name}#p{m['page_index']}" if m["media_type"] == "application/pdf" else name
                if page_key in pages:
                    continue
                if (root/name).absolute() in protected:
                    pages[page_key] = {"error":"not_an_allowed_material"}
                    continue
                if not remaining:
                    pages[page_key] = {"error":"material_budget_exhausted"}
                    continue
                try:
                    with PathPolicy(root, Path(scratch), [name], remaining, 0) as policy:
                        with authorize_input(policy,name) as token, open_input(token) as stream:
                            data = stream.read()
                    if m["media_type"] == "image/png":
                        if not data.startswith(b"\x89PNG\r\n\x1a\n") or data[12:16] != b"IHDR":
                            pages[page_key] = {"error":"invalid_png"}
                        else:
                            pages[page_key] = {"png":base64.b64encode(data).decode("ascii")}
                            remaining -= len(data)
                    elif m["media_type"] == "image/jpeg":
                        import io
                        from PIL import Image
                        img = Image.open(io.BytesIO(data)).convert("RGB")
                        buf = io.BytesIO()
                        img.save(buf, format="PNG")
                        png_bytes = buf.getvalue()
                        pages[page_key] = {"png":base64.b64encode(png_bytes).decode("ascii")}
                        remaining = max(0, remaining - len(png_bytes))
                    else:
                        from app.cli.media_loader import render_pdf_page
                        png_bytes = render_pdf_page(data, m["page_index"])
                        pages[page_key] = {"png":base64.b64encode(png_bytes).decode("ascii")}
                        remaining = max(0, remaining - len(png_bytes))
                except (PathPolicyError,OSError,ValueError) as exc:
                    pages[page_key] = {"error":"material_read_failed","detail":type(exc).__name__}
    return pages
