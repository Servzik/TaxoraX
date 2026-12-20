"""Text recognition for scanned PDFs (no text layer), fully offline.

Uses RapidOCR (ONNX models shipped inside the package). Pages are rendered at
3× so small print and thin lines are kept; recognised pieces are grouped into
lines by their vertical position, so the Form 16 / AIS readers see the same
kind of lines as from a digital PDF. Everything stays in memory.
"""
from functools import lru_cache

MAX_PAGES = 20
SCALE = 3.0


class OcrUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _engine():
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError:
        raise OcrUnavailable('Text recognition for scanned PDFs is not installed. Run Start TaxoraX again to install it, or type the amounts.') from None
    return RapidOCR()


def ocr_lines(body: bytes, password: str = '', max_pages: int = MAX_PAGES):
    import numpy as np
    import pypdfium2 as pdfium
    engine = _engine()
    doc = pdfium.PdfDocument(body, password=password or None)
    lines = []
    try:
        for index, page in enumerate(doc):
            if index >= max_pages:
                break
            image = np.array(page.render(scale=SCALE).to_pil().convert('RGB'))
            result, _ = engine(image)
            items = sorted((min(p[1] for p in box), min(p[0] for p in box), max(p[1] for p in box) - min(p[1] for p in box), text)
                           for box, text, _score in (result or []))
            rows = []
            for y, x, h, text in items:
                if rows and abs(rows[-1]['y'] - y) <= max(8, h * 0.5):
                    rows[-1]['parts'].append((x, text))
                else:
                    rows.append({'y': y, 'parts': [(x, text)]})
            lines += [' '.join(' '.join(t for _, t in sorted(r['parts'])).split()) for r in rows]
    finally:
        doc.close()
    return [line for line in lines if line]
