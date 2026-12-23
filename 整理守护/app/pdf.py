"""极简 PDF 生成（纯标准库 + Pillow 解图片）：每张图一页 A4，用于复习资料合并。"""

from __future__ import annotations

import io
import os
from typing import Dict, List


def _pdf_text(s: str) -> str:
    """PDF 文本串写成 UTF-16BE + BOM 的十六进制形式，中文标题在阅读器里才不会乱码。"""
    return "<FEFF%s>" % (s or "").encode("utf-16-be").hex().upper()


def make_pdf(image_paths: List[str], out_pdf: str, title: str = "") -> int:
    """把图片按顺序合成一个 PDF，返回页数；逐张编码逐张写盘，不在内存里攒整份文件。"""
    from PIL import Image

    n = len(image_paths)
    if n <= 0:
        return 0
    pw, ph, margin = 595, 842, 24
    kids = " ".join("%d 0 R" % (3 + 3 * i) for i in range(n))
    os.makedirs(os.path.dirname(os.path.abspath(out_pdf)), exist_ok=True)
    offsets: Dict[int, int] = {}
    with open(out_pdf, "wb") as f:
        f.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")

        def emit(obj_id: int, body: bytes) -> None:
            offsets[obj_id] = f.tell()
            f.write(("%d 0 obj\n" % obj_id).encode())
            f.write(body)
            f.write(b"\nendobj\n")

        emit(1, b"<< /Type /Catalog /Pages 2 0 R >>")
        emit(2, ("<< /Type /Pages /Kids [%s] /Count %d >>" % (kids, n)).encode())
        for i, path in enumerate(image_paths):
            with Image.open(path) as im:
                rgb = im.convert("RGB")
                w, h = rgb.width, rgb.height
                buf = io.BytesIO()
                rgb.save(buf, "JPEG", quality=82)
                jpg = buf.getvalue()
            scale = min((pw - 2 * margin) / float(w or 1), (ph - 2 * margin) / float(h or 1))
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
            emit(3 + 3 * i, page_obj)
            emit(4 + 3 * i, content_obj)
            emit(5 + 3 * i, image_obj)

        max_id = 2 + 3 * n
        if title:
            max_id += 1
            emit(max_id, ("<< /Title %s /Producer (TidyGuard) >>" % _pdf_text(title)).encode("ascii"))

        xref = f.tell()
        f.write(("xref\n0 %d\n" % (max_id + 1)).encode())
        f.write(b"0000000000 65535 f \n")
        for obj_id in range(1, max_id + 1):
            f.write(("%010d 00000 n \n" % offsets.get(obj_id, 0)).encode())
        trailer = "<< /Size %d /Root 1 0 R%s >>" % (
            max_id + 1, (" /Info %d 0 R" % max_id) if title else "")
        f.write(("trailer\n%s\nstartxref\n%d\n%%%%EOF\n" % (trailer, xref)).encode())
    return n
