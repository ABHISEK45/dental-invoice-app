"""Render a sample bilingual PDF and fail if the Arabic font isn't embedded.

Used in CI against the Docker image: `docker run --rm IMAGE python -m scripts.check_pdf_font`
"""

import io
import sys

from pypdf import PdfReader

from app.pdf import render

pdf = render(
    {
        "title_en": "Tax Invoice",
        "title_ar": "فاتورة ضريبية",
        "number_label_en": "Invoice number",
        "number_label_ar": "رقم الفاتورة",
        "number": "INV-00001",
        "issued_at": "01 Jan 2027",
        "clinic": {"name": "Font check", "address": None, "trn": "100000000000003"},
        "patient": {"name": "Test"},
        "payment_method": "Cash",
        "original": None,
        "lines": [],
        "totals": {"zero_rated": "0.00", "standard": "0.00", "vat": "0.00", "total": "0.00"},
        "grand_label_en": "Total paid",
        "grand_label_ar": "الإجمالي المدفوع",
    }
)
fonts = set()
for page in PdfReader(io.BytesIO(pdf)).pages:
    for font in page["/Resources"]["/Font"].values():
        fonts.add(str(font.get_object()["/BaseFont"]))
print("Fonts in PDF:", sorted(fonts))
if not any("NotoSansArabic" in f.replace("-", "") for f in fonts):
    sys.exit("Noto Sans Arabic is missing: Arabic headings would not render")
