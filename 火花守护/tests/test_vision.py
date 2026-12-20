import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.config import Anchor  # noqa: E402
from app.vision import anchor_from_point, diff_ratio, resolve_point  # noqa: E402
from app.winapi import Rect  # noqa: E402


def test_resolve_right_bottom():
    rect = Rect(left=-11, top=-11, right=2571, bottom=1539)
    a = Anchor(180, 94, "right-bottom")
    assert resolve_point(rect, a) == (2571 - 180, 1539 - 94)


def test_resolve_right_top():
    rect = Rect(left=-11, top=-11, right=2571, bottom=1539)
    a = Anchor(448, 40, "right-top")
    assert resolve_point(rect, a) == (2571 - 448, -11 + 40)


def test_unset_anchor_returns_none():
    assert resolve_point(Rect(0, 0, 100, 100), Anchor(None, None)) is None


def test_anchor_roundtrip():
    rect = Rect(left=-11, top=-11, right=2571, bottom=1539)
    for origin in ("right-bottom", "right-top"):
        anchor = Anchor(240, 120, origin)
        pt = resolve_point(rect, anchor)
        back = anchor_from_point(rect, pt[0], pt[1], origin)
        assert back == (240, 120)


def test_diff_ratio_identical_is_zero():
    img = np.zeros((100, 100, 3), dtype=np.uint8)
    assert diff_ratio(img, img.copy(), (10, 10, 90, 90)) == 0.0


def test_diff_ratio_detects_change():
    a = np.zeros((100, 100, 3), dtype=np.uint8)
    b = a.copy()
    b[40:60, 40:60] = 255
    d = diff_ratio(a, b, (10, 10, 90, 90))
    assert d > 0.01


def test_diff_ratio_region_clamped():
    a = np.zeros((50, 50, 3), dtype=np.uint8)
    b = np.full((50, 50, 3), 255, dtype=np.uint8)
    d = diff_ratio(a, b, (-100, -100, 999, 999))
    assert 0.99 < d <= 1.0
