"""极简 PDF 生成（纯标准库 + Pillow 解图片）：每张图一页 A4，用于复习资料合并。"""

from __future__ import annotations

import io
import os
from typing import List, Tuple


def _esc(s: str) -> str:
    return str(s or "").replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def make_pdf(image_paths: List[str], out_pdf: str, title: str = "") -> int:
    """把图片按顺序合成一个 PDF，返回页数。依赖 Pillow 解码/转 JPEG。"""
    from PIL import Image

    pages: List[Tuple[bytes, int, int]] = []
    for path in image_paths:
        with Image.open(path) as im:
            rgb = im.convert("RGB")
            buf = io.BytesIO()
            rgb.save(buf, "JPEG", quality=82)
            pages.append((buf.getvalue(), rgb.width, rgb.height))
    if not pages:
        return 0

    objs: List[bytes] = []
    n = len(pages)
    pw, ph, margin = 595, 842, 24
    kids = " ".join("%d 0 R" % (3 + 3 * i) for i in range(n))
    objs.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objs.append(("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, n)).encode())
    for i, (jpg, w, h) in enumerate(pages):
        scale = min((pw - 2 * margin) / float(w), (ph - 2 * margin) / float(h))
        dw, dh = w * scale, h * scale
        x, y = (pw - dw) / 2.0, (ph - dh) / 2.0
        content = ("q %.2f 0 0 %.2f %.2f %.2f cm /Im%d Do Q" % (dw, dh, x, y, i)).encode()
        page_obj = ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] "
                    "/Resources << /XObject << /Im%d %d 0 R >> >> /Contents %d 0 R >>"
                    % (pw, ph, i, 5 + 3 * i, 4 + 3 * i)).encode()
        content_obj = ("<< /Length %d >>\nstream\n" % len(content)).encode() + content + b"\nendstream"
        image_obj = ("<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceRGB "
                     "/BitsPerComponent 8 /Filter /DCTDecode /Length %d >>\nstream\n" % (w, h, len(jpg))
                     ).encode() + jpg + b"\nendstream"
        objs.extend([page_obj, content_obj, image_obj])

    info_index = 0
    if title:
        objs.append(("<< /Title (%s) /Producer (TidyGuard) >>" % _esc(title)).encode())
        info_index = len(objs)

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for idx, body in enumerate(objs, start=1):
        offsets.append(out.tell())
        out.write(("%d 0 obj\n" % idx).encode())
        out.write(body)
        out.write(b"\nendobj\n")
    xref = out.tell()
    out.write(("xref\n0 %d\n" % (len(objs) + 1)).encode())
    out.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        out.write(("%010d 00000 n \n" % off).encode())
    trailer = "<< /Size %d /Root 1 0 R%s >>" % (len(objs) + 1, (" /Info %d 0 R" % info_index) if info_index else "")
    out.write(("trailer\n%s\nstartxref\n%d\n%%%%EOF\n" % (trailer, xref)).encode())
    os.makedirs(os.path.dirname(os.path.abspath(out_pdf)), exist_ok=True)
    with open(out_pdf, "wb") as f:
        f.write(out.getvalue())
    return n
