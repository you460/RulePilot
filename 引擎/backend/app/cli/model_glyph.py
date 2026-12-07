"""Compare the native pixels of a localized model value to three competing printed strings."""
import gzip
import io
import os
from pathlib import Path
import re
import subprocess

from .r007_print import value_crop

LEVELS = bytes(49 if i < 140 else 48 for i in range(256))
FORMS = "Il1"


def mask(lines):
    used = [i for i, line in enumerate(lines) if b"1" in line]
    if not used:
        return []
    ink = lines[used[0]:used[-1]+1]
    left = min(line.index(b"1") for line in ink if b"1" in line)
    return [int(line[left:][::-1], 2) for line in ink]


def score(a, b):
    overlap = sum((x & y).bit_count() for x, y in zip(a, b))
    area = sum(x.bit_count() for x in a) + sum(y.bit_count() for y in b) - overlap
    return overlap / area if area else 0


def inspect(line, rows):
    if line.get("status") != "value":
        return
    match = re.fullmatch(r"(型号[:：．])([A-Za-z0-9]+(?:-[A-Za-z0-9]+)*)", line["value"])
    if not match:
        return
    prefix, word = match.groups()
    # Exclude ordinary numeric suffixes. Only resolve a single ambiguous position.
    indices = [i for i, c in enumerate(word) if c in FORMS and
               ((i and word[i-1].isalpha()) or (i+1<len(word) and word[i+1].isalpha()))]
    if len(indices) != 1 or len(word)>22:
        return
    index = indices[0]
    box = line.get("text_ink_px") or line["line_px"]
    # Set failure before trying the shape check so an unbound field never
    # silently falls back to the same ambiguous OCR character.
    line["failure"]="model_glyph_not_distinguishable"
    rect=value_crop(None,rows,box,{})
    if not rect:
        return
    left,top,width,height=rect
    right,bottom=left+width,top+height
    observed=mask([row[left:right].translate(LEVELS) for row in rows[top:bottom]])
    height=len(observed)
    if not 12<=height<=40:
        return
    low, high = max(14,height), min(52,2*height)
    shell=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    p=subprocess.run([str(shell),"-NoProfile","-NonInteractive","-File",str(Path(__file__).with_suffix(".ps1")),
                      word,str(index),str(low),str(high)],capture_output=True,timeout=40)
    if p.returncode:
        return
    best = {c:0.0 for c in FORMS}
    with gzip.GzipFile(fileobj=io.BytesIO(p.stdout)) as stream:
        for _family in range(7):
            for _size in range(low,high+1):
                for form in FORMS:
                    raw=stream.read(620*70*3)
                    if len(raw)!=620*70*3:
                        return
                    image=raw[::3].translate(LEVELS)
                    candidate=mask([image[y:y+620] for y in range(0,len(image),620)])
                    best[form]=max(best[form],score(observed,candidate))
    ranked=sorted(best,key=best.get,reverse=True)
    line["glyph_alternatives"]=best
    if best[ranked[0]]>=.72 and best[ranked[0]]-best[ranked[1]]>=.15:
        line["value"]=prefix+word[:index]+ranked[0]+word[index+1:]
        line["glyph_basis"]="native_word_ink"
        del line["failure"]
    else:
        line["failure"]="model_glyph_not_distinguishable"

