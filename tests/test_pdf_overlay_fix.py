"""Unit checks for the scanned-page overlay repair."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import pdf_overlay_fix  # noqa: E402

FULL_PAGE = (
    b"q n 1 i /RelativeColorimetric ri 1 1 1 rg 0 0 613.3 793 re f n Q "
    b"q 1 i /RelativeColorimetric ri 612.6449 0 0 792.7096 .3275 .1452 cm "
    b"1 1 1 rg /Im7 Do Q "
    b"BT /SourceHanSerifCN 12 Tf <2302> Tj ET"
)


class FakeDoc:
    def __init__(self, data: bytes):
        self.data = data
        self.updated = False

    def xref_stream(self, _xref: int) -> bytes:
        return self.data

    def update_stream(self, _xref: int, data: bytes) -> None:
        self.data = data
        self.updated = True


def test_strip_fullpage() -> None:
    doc = FakeDoc(FULL_PAGE)
    assert pdf_overlay_fix._strip_fullpage_image(doc, 1, 613.3, 793.0)
    assert b"/Im7 Do" not in doc.data
    assert b"BT /SourceHanSerifCN" in doc.data
    print("PASS  full-page image draw removed, translated text kept")


def test_skip_small_image() -> None:
    small = FULL_PAGE.replace(b"612.6449 0 0 792.7096", b"100 0 0 100")
    doc = FakeDoc(small)
    assert not pdf_overlay_fix._strip_fullpage_image(doc, 1, 613.3, 793.0)
    assert b"/Im7 Do" in doc.data
    print("PASS  non-full-page image left alone")


def test_negative_offsets() -> None:
    # Later BabelDOC pages place the scan with small negative offsets.
    data = FULL_PAGE.replace(
        b"612.6449 0 0 792.7096 .3275 .1452",
        b"613.0562 0 0 793.0605 -.0281 -.0303",
    )
    doc = FakeDoc(data)
    assert pdf_overlay_fix._strip_fullpage_image(doc, 1, 612.95, 792.95)
    assert b"/Im7 Do" not in doc.data
    print("PASS  negative placement offsets handled")


def test_cjk_gate() -> None:
    assert pdf_overlay_fix._cjk_count("这是一段中文译文，用来判断是否翻译页") >= 10
    assert pdf_overlay_fix._cjk_count("Human-Robot Interaction") == 0
    print("PASS  CJK gate")


def main() -> None:
    test_strip_fullpage()
    test_skip_small_image()
    test_negative_offsets()
    test_cjk_gate()
    print("ALL OVERLAY FIX TESTS OK")


if __name__ == "__main__":
    main()
