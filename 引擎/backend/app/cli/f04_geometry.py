"""Translate visible carrier and badge geometry to source-page evidence."""
from app.rules.f04_geometry import CarrierPage, BadgePage
from .b001_extract import (carrier_geometry, compact, encloses, enclosing_frame,
                           lines_by_row, normalize, pixel_rows, pixels, read_fields, recognize)
from .r021 import face_around
from .r008 import clear_panel
from .annotation_lines import page_box


def inspect_carrier(data, material, log):
    source = {k: material[k] for k in ("material_id", "page_index")}
    unknown = CarrierPage(source=source)
    if material["role"] not in {"package_photos", "tag_photos", "product_photos"}:
        return unknown
    page = recognize(data, material)
    log["ocr"] = page
    w, h = page["width"], page["height"]
    seen = [(compact(raw).upper(), box) for raw, box in lines_by_row(page)]
    fields = read_fields(page).get("material_number", [])
    if len(fields) != 1 or not fields[0]["text"]:
        return unknown
    number = fields[0]
    rows = pixel_rows(page)
    frame = enclosing_frame(rows, [pixels(number["bbox"], w, h)])
    if not frame:
        return unknown
    crop = recognize(data, material, frame)
    log["crop_lines"] = crop["lines"]
    local = read_fields(crop).get("material_number", [])
    if len(local) != 1 or compact(local[0]["text"]) != compact(number["text"]):
        return unknown
    headers = [box for name, box in seen if name.startswith(("包装资料", "包装标签", "附签资料"))]
    if len(headers) != 1:
        return unknown
    secondary = [compact(raw).upper() for raw, _ in lines_by_row(crop)]
    proof, _ = carrier_geometry(rows, page, frame, seen, headers[0], secondary)
    log["geometry"] = proof
    kind = {
        "label_inside_package_outline": "package",
        "printed_caption_and_label_within_package_surface": "package",
        "affixation_caption_and_label_within_package_surface": "package",
        "continuous_stroke_touches_both_frames": "attached",
        "two_terminated_free_ends_and_open_gap": "detached",
    }.get(proof["basis"], "unknown")
    if kind == "attached" and not {"附签", "HANGTAG"}.intersection(secondary):
        kind = "unknown"
    regions = {key: dict(source, bbox=proof[key]) for key in
               ("package_bbox", "label_bbox", "relation_bbox") if key in proof}
    return CarrierPage(source=source, number=dict(source, bbox=number["bbox"]),
                       carrier=kind, regions=regions)


def single_flat_face(rows, *, jpeg=False):
    background = rows[0][:1]
    bg_val = background[0]
    if not jpeg:
        if rows[0].strip(background) or rows[-1].strip(background):
            return None
        bands = [(y, len(row)-len(row.lstrip(background)), len(row.rstrip(background)))
                 for y, row in enumerate(rows) if row.strip(background)]
        if not bands:
            return None
        top, left, right = bands[0]
        bottom = bands[-1][0]+1
        if left == 0 or right == len(rows[0]) or len(bands) != bottom-top:
            return None
        if any((start, end) != (left, right) for _, start, end in bands):
            return None
        if any(all(row[x] == bg_val for row in rows[top:bottom]) for x in range(left, right)):
            return None
        return left, top, right, bottom
    tol = 8
    if any(abs(v - bg_val) > tol for v in rows[0]) or any(abs(v - bg_val) > tol for v in rows[-1]):
        return None
    w = len(rows[0])
    bands = []
    for y, row in enumerate(rows):
        xs = [x for x, v in enumerate(row) if abs(v - bg_val) > tol]
        if xs and xs[-1] + 1 - xs[0] >= 40:
            bands.append((y, xs[0], xs[-1] + 1))
    if not bands:
        return None
    top, bottom = bands[0][0], bands[-1][0] + 1
    if len(bands) != bottom - top:
        return None
    ls = sorted(a for _, a, _ in bands)
    rs = sorted(b for _, _, b in bands)
    left, right = ls[len(ls)//2], rs[len(rs)//2]
    if left <= 1 or right >= w - 1 or right - left < 60 or bottom - top < 60:
        return None
    if sum(abs(a - left) > 4 or abs(b - right) > 4 for _, a, b in bands[2:-2]) > max(4, len(bands) // 50):
        return None
    if any(all(abs(row[x] - bg_val) <= tol for row in rows[top+2:bottom-2]) for x in range(left+2, right-2)):
        return None
    return left, top, right, bottom


def _decode_color_bytes(data, w, h):
    """Decode image to tightly packed 3-byte-per-pixel rows (RGB or BGR; channel order invariant)."""
    try:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data)).convert("RGB")
        return im.tobytes() if im.size == (w, h) else None
    except Exception:
        pass
    try:
        import os
        import subprocess
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
        script = (
            "Add-Type -AssemblyName System.Drawing;"
            "$in=[Console]::OpenStandardInput();$ms=New-Object IO.MemoryStream;$in.CopyTo($ms);$ms.Position=0;"
            "$bmp=New-Object Drawing.Bitmap($ms);"
            "if($bmp.Width -ne " + str(w) + " -or $bmp.Height -ne " + str(h) + "){exit 2};"
            "$rect=New-Object Drawing.Rectangle(0,0,$bmp.Width,$bmp.Height);"
            "$bd=$bmp.LockBits($rect,[Drawing.Imaging.ImageLockMode]::ReadOnly,[Drawing.Imaging.PixelFormat]::Format24bppRgb);"
            "$stride=$bd.Stride;$rw=$bmp.Width*3;$h=$bmp.Height;"
            "$buf=New-Object byte[] ($stride*$h);[Runtime.InteropServices.Marshal]::Copy($bd.Scan0,$buf,0,$buf.Length);"
            "$bmp.UnlockBits($bd);$bmp.Dispose();"
            "if($stride -eq $rw){$out=$buf}else{$out=New-Object byte[] ($rw*$h);"
            "for($y=0;$y -lt $h;$y++){[Array]::Copy($buf,$y*$stride,$out,$y*$rw,$rw)}};"
            "[Console]::OpenStandardOutput().Write($out,0,$out.Length)"
        )
        res = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script],
                             input=data, capture_output=True, timeout=20)
        if res.returncode == 0 and len(res.stdout) == w * h * 3:
            return res.stdout
    except Exception:
        pass
    return None


def graphic_package_face(data, rows):
    """Locate one clean uncropped rectangular packaging card on a uniform solid backdrop."""
    h, w = len(rows), len(rows[0])
    face = single_flat_face(rows, jpeg=True)
    if face is not None:
        l, t, r, b = face
        if min(l, t, w - r, h - b) >= 16 and (r - l) * (b - t) >= 0.35 * w * h:
            return face
    if not data:
        return None
    px = _decode_color_bytes(data, w, h)
    if px is None:
        return None
    bg = (px[0], px[1], px[2])
    tol = 12
    # All four outer margins must be uniform backdrop (rules out cropped photos).
    for x in range(0, w, 4):
        for y in (0, 4, h - 5, h - 1):
            off = (y * w + x) * 3
            if max(abs(px[off] - bg[0]), abs(px[off + 1] - bg[1]), abs(px[off + 2] - bg[2])) > tol:
                return None
    for y in range(0, h, 4):
        for x in (0, 4, w - 5, w - 1):
            off = (y * w + x) * 3
            if max(abs(px[off] - bg[0]), abs(px[off + 1] - bg[1]), abs(px[off + 2] - bg[2])) > tol:
                return None
    bands = []
    for y in range(h):
        row_off = y * w * 3
        first = last = -1
        for x in range(w):
            off = row_off + x * 3
            if max(abs(px[off] - bg[0]), abs(px[off + 1] - bg[1]), abs(px[off + 2] - bg[2])) > tol:
                first = x
                break
        if first < 0:
            continue
        for x in range(w - 1, first - 1, -1):
            off = row_off + x * 3
            if max(abs(px[off] - bg[0]), abs(px[off + 1] - bg[1]), abs(px[off + 2] - bg[2])) > tol:
                last = x + 1
                break
        if last - first >= 40:
            bands.append((y, first, last))
    if not bands:
        return None
    top, bottom = bands[0][0], bands[-1][0] + 1
    if len(bands) != bottom - top:
        return None
    ls = sorted(a for _, a, _ in bands)
    rs = sorted(b for _, _, b in bands)
    left, right = ls[len(ls) // 2], rs[len(rs) // 2]
    if min(left, top, w - right, h - bottom) < 16 or (right - left) * (bottom - top) < 0.35 * w * h:
        return None
    if sum(abs(a - left) > 5 or abs(b - right) > 5 for _, a, b in bands[2:-2]) > max(4, len(bands) // 50):
        return None
    return left, top, right, bottom


def badge_component(rows, face, seed, *, jpeg=False):
    """Follow the connected fill surrounding the title, within the face."""
    left, top, right, bottom = face
    limit = min(200_000, (right-left)*(bottom-top)//3)
    shade = rows[seed[1]][seed[0]]
    tol = 8 if jpeg else 0
    seen, pending = {seed}, [seed]
    while pending:
        x, y = pending.pop()
        for xx, yy in ((x-1, y), (x+1, y), (x, y-1), (x, y+1)):
            if (left <= xx < right and top <= yy < bottom and
                    abs(rows[yy][xx] - shade) <= tol and (xx, yy) not in seen):
                seen.add((xx, yy))
                pending.append((xx, yy))
        if len(seen) > limit:
            return None
    return seen


def inset_carrier(rows, face, badge, *, jpeg=False):
    left, top, right, bottom = face
    x0, y0, x1, y1 = badge
    mid = (x0+x1)//2
    tol = 8 if jpeg else 0
    for y in (y0-2 if jpeg else y0-1, y1+1 if jpeg else y1):
        if not (top <= y < bottom):
            continue
        row = rows[y]
        shade_val = row[mid]
        start = mid
        while start > left and abs(row[start-1] - shade_val) <= tol:
            start -= 1
        end = mid + 1
        while end < right and abs(row[end] - shade_val) <= tol:
            end += 1
        if left < start <= x0 and x1 <= end < right and all(abs(rows[i][mid] - shade_val) > tol for i in (top+2, bottom-3)):
            return True
    return False


def flat_badge(material, rows, lines, crop_lines):
    if material.get("role") not in {"package_photos", "product_photos"} or len(rows)*len(rows[0]) > 2_400_000:
        return None
    titles = [box for name, box in lines if name == "练习标志"]
    excluded = ("说明卡", "说明书", "附件", "背面", "反面", "侧面")
    if len(titles) != 1 or any(word in name for name, _ in lines for word in excluded):
        return None
    jpeg = material.get("media_type") == "image/jpeg"
    face = single_flat_face(rows) or (jpeg and single_flat_face(rows, jpeg=True))
    if not face:
        return None
    left, top, right, bottom = face
    x0, y0, x1, y1 = titles[0]
    if not (left < x0 < x1 < right and top < y0 < y1 < bottom):
        return None
    mid = (x0+x1)//2
    for offset in range(1, max(2, (y1-y0)//3)):
        above, below = y0-offset, y1+offset
        if above <= top or below >= bottom:
            break
        band_vals = rows[above][x0:x1] + rows[below][x0:x1]
        if jpeg:
            if max(band_vals) - min(band_vals) > 10:
                continue
        elif len(set(band_vals)) != 1:
            continue
        fill = badge_component(rows, face, (mid, above), jpeg=jpeg)
        if fill is None:
            return None
        if (mid, below) not in fill:
            continue
        a, b = min(x for x, _ in fill), min(y for _, y in fill)
        c, d = max(x for x, _ in fill)+1, max(y for _, y in fill)+1
        badge = (a, b, c, d)
        if not (left < a < x0 < x1 < c < right and top < b < y0 < y1 < d < bottom) or inset_carrier(rows, face, badge, jpeg=jpeg):
            continue
        if [compact(s) for s, _ in crop_lines(badge)] == ["练习标志"]:
            return face, badge
    return None


def framed_badge(data, material, rows, lines, crop_lines):
    h = len(rows)
    jpeg = material.get("media_type") == "image/jpeg"
    titles = [box for name, box in lines if name.startswith("练习")]
    if len(titles) == 1:
        frame = enclosing_frame(rows, titles)
        if frame:
            from .r021 import jpeg_face
            from .r008 import jpeg_panel_clear
            surface = jpeg_face(rows, frame) if jpeg else face_around(rows, frame)
        else:
            surface = None
        if surface:
            local = crop_lines(frame)
            if len(local) != 1 or compact(local[0][0]) != "练习标志":
                return None
            text_box = page_box(local[0][1], frame)
            if not jpeg_panel_clear(data, rows, frame, [text_box]):
                return None
            face, shade = surface
            # Verify both horizontal transitions across the whole face.
            l, t, r, b = face
            if jpeg:
                if (2 < t < b < h - 2
                        and all(sum(abs(v - shade) <= 8 for v in rows[y][l+4:r-4]) > .92*(r-l-8) for y in (t+2, b-3))
                        and all(sum(abs(v - shade) >= 12 for v in rows[y][l+4:r-4]) > .92*(r-l-8) for y in (t-2, b+1))
                        and sum(encloses(frame, box) for _, box in lines) == 1):
                    return face, frame
            elif (0 < t < b < h and all(shade not in rows[y][l:r] for y in (t-1, b))
                    and all(rows[y][l:r].count(shade) == r-l for y in (t, b-1))
                    and sum(encloses(frame, box) for _, box in lines) == 1):
                return face, frame
    return None


def inspect_badge(data, material, log):
    source = {key: material[key] for key in ("material_id", "page_index")}
    page = recognize(data, material)
    log["ocr"] = page
    w, h = page["width"], page["height"]
    rows = pixel_rows(page)
    lines = [(compact(text), pixels(box, w, h)) for text, box in lines_by_row(page)]
    crops = {}

    def crop_lines(box):
        key = tuple(box)
        if key not in crops:
            page_crop = recognize(data, material, box)
            crops[key] = page_crop["lines"], list(lines_by_row(page_crop))
        log["badge_crop_lines"], local_lines = crops[key]
        return local_lines

    geometry = framed_badge(data, material, rows, lines, crop_lines) or flat_badge(material, rows, lines, crop_lines)
    if not geometry:
        return BadgePage(source=source)
    face, badge = geometry
    log.update(face_px=face, badge_px=badge)
    return BadgePage(source=source, face=dict(source, bbox=normalize(face, w, h)),
                     badge=dict(source, bbox=normalize(badge, w, h)),
                     face_y_sum=face[1]+face[3], badge_y_sum=badge[1]+badge[3])
