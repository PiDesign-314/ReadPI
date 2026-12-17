"""Remove a scanned page's full-page background from translated content.

Some IEEE-style PDFs store the whole page as one image plus an OCR text layer.
BabelDOC translates the OCR text and draws it over that image, but it also
keeps the image, so the original English stays visible under the Chinese text.
Nulling the image resource makes strict viewers report a missing XObject, so
we remove the actual ``q ... cm /ImN Do Q`` drawing block instead.  In a
side-by-side bilingual PDF only the translated half is touched; the original
half keeps its scan.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# BabelDOC 0.6.x emits a white page rectangle immediately before this block.
# The matrix is a-to-d coverage of the page/form; offsets are ignored here.
_IMAGE_BLOCK = re.compile(
    rb"q\s+1 i /RelativeColorimetric ri\s+"
    rb"([-+]?[0-9.]+)\s+0\s+0\s+([-+]?[0-9.]+)\s+([-+]?[0-9.]+)\s+([-+]?[0-9.]+)\s+cm\s+"
    rb"1 1 1 rg\s+/Im\d+\s+Do\s+Q\s*"
)
_CJK = re.compile(r"[\u3400-\u9fff]")
_MIN_CJK = 80
_CJK_LANGS = {"zh", "zh-cn", "zh-tw", "zh-hans", "zh-hant", "ja", "ko"}


def _cjk_count(text: str) -> int:
    return len(_CJK.findall(text or ""))


def _strip_fullpage_image(doc, xref: int, width: float, height: float) -> bool:
    if not width or not height:
        return False
    try:
        data = doc.xref_stream(xref)
    except Exception:
        return False
    match = _IMAGE_BLOCK.search(data)
    if not match:
        return False
    try:
        drawn_width = float(match.group(1))
        drawn_height = float(match.group(2))
    except ValueError:
        return False
    if drawn_width < width * 0.8 or drawn_height < height * 0.8:
        return False
    doc.update_stream(xref, data[: match.start()] + data[match.end() :])
    return True


def _child_forms(doc, xref: int) -> list[int]:
    """Return only child Form XObjects, not image resources."""
    try:
        kind, value = doc.xref_get_key(xref, "Resources/XObject")
    except Exception:
        return []
    if kind != "dict" or not value:
        return []
    children: list[int] = []
    for _name, raw in re.findall(r"/([^\s/<>]+)\s+(\d+)\s+0\s+R", value):
        child = int(raw)
        try:
            subtype = doc.xref_get_key(child, "Subtype")
        except Exception:
            continue
        if subtype == ("name", "/Form"):
            children.append(child)
    return children


def _strip_form_tree(doc, xref: int, width: float, height: float, seen: set[int]) -> int:
    if xref in seen:
        return 0
    seen.add(xref)
    changed = 0
    if _strip_fullpage_image(doc, xref, width, height):
        changed += 1
    for child in _child_forms(doc, xref):
        changed += _strip_form_tree(doc, child, width, height, seen)
    return changed


def fix_overlay(path: str | Path, lang_out: str = "zh") -> int:
    """Strip full-page scan backgrounds from translated pages.

    Full-width pages are only touched when the target language is CJK, so a
    Chinese-to-English mono/alternate output cannot lose its original scan.
    Side-by-side outputs are safe for every target because only the right
    (translated) half is processed.  Returns the number of streams changed.
    """
    import fitz  # PyMuPDF; imported lazily so app startup stays light

    target = Path(path)
    if not target.is_file():
        return 0
    allow_fullwidth = (lang_out or "").strip().lower() in _CJK_LANGS
    try:
        doc = fitz.open(target)
    except Exception:
        return 0
    changed = 0
    try:
        for page in doc:
            page_text = page.get_text()
            if allow_fullwidth and _cjk_count(page_text) >= _MIN_CJK:
                for xref in page.get_contents():
                    if _strip_fullpage_image(doc, xref, page.rect.width, page.rect.height):
                        changed += 1
            for xobj in page.get_xobjects():
                try:
                    xref, _name, _invoker, bbox = xobj
                except Exception:
                    continue
                if not bbox:
                    continue
                clip = fitz.Rect(bbox)
                # In BabelDOC's side-by-side output the translated page is the
                # right half.  A form narrower than the page is a half-page
                # panel: only the right one is translated.  Full-width forms
                # fall back to the CJK gate.
                side_by_side = clip.width < page.rect.width * 0.8
                is_right_half = clip.x0 >= page.rect.width * 0.5
                if side_by_side:
                    if not is_right_half:
                        continue
                elif not allow_fullwidth or _cjk_count(page.get_text("text", clip=clip)) < _MIN_CJK:
                    continue
                changed += _strip_form_tree(doc, xref, clip.width, clip.height, set())
        if not changed:
            return 0
        temp = target.with_name(target.name + ".overlayfix")
        mode = target.stat().st_mode
        doc.save(temp, garbage=4, deflate=True)
        doc.close()
        os.chmod(temp, mode)
        os.replace(temp, target)
        return changed
    finally:
        try:
            doc.close()
        except Exception:
            pass
