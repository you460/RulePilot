"""Cross-platform material preparation (PNG/JPEG/PDF rendering) and portable OCR fallback."""
import base64
import gzip
import io
import math
import shutil
import subprocess


MAX_PIXELS = 8_000_000


def render_pdf_page(data: bytes, page_index: int, *, dpi: int = 144) -> bytes:
    """Render 1-indexed PDF page to lossless PNG bytes within the pixel budget."""
    if type(page_index) is not int or page_index < 1:
        raise ValueError("invalid_pdf_page_index")
    try:
        import pymupdf as fitz  # type: ignore
    except ImportError:
        try:
            import fitz  # type: ignore
        except ImportError:
            fitz = None
    if fitz is not None:
        doc = fitz.open(stream=data, filetype="pdf")
        try:
            if page_index > len(doc):
                raise ValueError("pdf_page_out_of_range")
            page = doc[page_index - 1]
            rect = page.rect
            scale = dpi / 72.0
            est_pixels = (rect.width * scale) * (rect.height * scale)
            if est_pixels > MAX_PIXELS and est_pixels > 0:
                scale *= math.sqrt((MAX_PIXELS * 0.92) / est_pixels)
            pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
            return pix.tobytes("png")
        finally:
            doc.close()
    try:
        import pypdfium2 as pdfium  # type: ignore
    except ImportError:
        pdfium = None
    if pdfium is not None:
        doc = pdfium.PdfDocument(data)
        try:
            if page_index > len(doc):
                raise ValueError("pdf_page_out_of_range")
            page = doc[page_index - 1]
            w_pt, h_pt = page.get_size()
            scale = dpi / 72.0
            est_pixels = (w_pt * scale) * (h_pt * scale)
            if est_pixels > MAX_PIXELS and est_pixels > 0:
                scale *= math.sqrt((MAX_PIXELS * 0.92) / est_pixels)
            pil_image = page.render(scale=scale).to_pil()
            buf = io.BytesIO()
            pil_image.save(buf, format="PNG")
            return buf.getvalue()
        finally:
            doc.close()
    raise ValueError("pdf_renderer_unavailable")


def prepare_material_image(data: bytes, material: dict) -> tuple[bytes, str]:
    """Normalize PNG/JPEG/PDF material bytes into (image_bytes, image_media_type)."""
    media_type = material.get("media_type")
    if media_type in ("image/png", "image/jpeg"):
        return data, media_type
    if media_type == "application/pdf":
        png = render_pdf_page(data, material.get("page_index"))
        return png, "image/png"
    raise ValueError("unsupported_material_format")


def _encode_bmp_raster(pil_image) -> str:
    """Encode PIL RGB image as gzipped 24-bit BMP matching windows_ocr.ps1 raster contract."""
    rgb = pil_image.convert("RGB")
    raw = io.BytesIO()
    rgb.save(raw, format="BMP")
    packed = io.BytesIO()
    with gzip.GzipFile(fileobj=packed, mode="wb") as gz:
        gz.write(raw.getvalue())
    return base64.b64encode(packed.getvalue()).decode("ascii")


def _rapidocr_lines(pil_image):
    from rapidocr_onnxruntime import RapidOCR  # type: ignore
    import numpy as np  # type: ignore

    engine = RapidOCR()
    result, _ = engine(np.array(pil_image.convert("RGB")))
    lines = []
    for item in result or []:
        box, text, _score = item
        xs = [pt[0] for pt in box]
        ys = [pt[1] for pt in box]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        w, h = max(1.0, x1 - x0), max(1.0, y1 - y0)
        tokens = text.split() or [text]
        total_chars = max(1, sum(len(t) for t in tokens))
        words = []
        cursor = x0
        for tok in tokens:
            tw = w * (len(tok) / total_chars)
            words.append({"text": tok, "rect": [float(cursor), float(y0), float(max(1.0, tw)), float(h)]})
            cursor += tw
        lines.append({"text": text, "words": words})
    return lines, "zh-Hans-CN"


def _tesseract_lines(pil_image):
    exe = shutil.which("tesseract")
    if not exe:
        raise RuntimeError("tesseract_unavailable")
    buf = io.BytesIO()
    pil_image.save(buf, format="PNG")
    proc = subprocess.run(
        [exe, "stdin", "stdout", "-l", "chi_sim+eng", "--psm", "6", "tsv"],
        input=buf.getvalue(),
        capture_output=True,
        check=True,
        timeout=30,
    )
    groups = {}
    for row in proc.stdout.decode("utf-8", errors="replace").splitlines()[1:]:
        cols = row.split("\t")
        if len(cols) < 12 or not cols[11].strip():
            continue
        key = (cols[1], cols[2], cols[3], cols[4])
        groups.setdefault(key, []).append(
            {"text": cols[11].strip(), "rect": [int(cols[6]), int(cols[7]), int(cols[8]), int(cols[9])]}
        )
    lines = [{"text": " ".join(w["text"] for w in words), "words": words} for words in groups.values()]
    return lines, "zh-Hans-CN"


def portable_ocr(data: bytes, region=None, *, scale: int = 2) -> dict:
    """Cross-platform OCR producing the same JSON contract as windows_ocr.ps1."""
    from PIL import Image

    image = Image.open(io.BytesIO(data)).convert("RGB")
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("image_pixel_limit")
    if region:
        x, y, right, bottom = region
        crop = image.crop((x, y, right, bottom))
        target = crop.resize((max(1, crop.width * scale), max(1, crop.height * scale)), Image.Resampling.BICUBIC)
    else:
        target = image
    lines, language = None, "zh-Hans-CN"
    for runner in (_rapidocr_lines, _tesseract_lines):
        try:
            lines, language = runner(target)
            break
        except Exception:
            continue
    if lines is None:
        raise RuntimeError("no_portable_ocr_backend_available")
    output = {"language": language, "width": target.width, "height": target.height, "lines": lines}
    if not region:
        output["raster"] = _encode_bmp_raster(image)
    return output
