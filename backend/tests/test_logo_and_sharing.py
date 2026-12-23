import io
import struct
import time
import zlib
from urllib.parse import parse_qs, urlparse

import pytest
from pypdf import PdfReader

from app import sharing
from app.config import settings
from tests.conftest import headers_for


def tiny_png() -> bytes:
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\x00" + b"\x00\x80\x80" * 4 for _ in range(4))  # 4x4 teal-ish pixels
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


@pytest.fixture
def setup(client, monkeypatch):
    monkeypatch.setattr(settings, "share_secret", "test-secret")
    clinic = client.post("/clinics", json={"name": "Smile Dental", "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    patient = client.post(f"{base}/patients", json={"name": "Aisha Khan", "phone": "050 123 4567"}).json()
    proc = client.post(
        f"{base}/procedures", json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    plan = client.post(
        f"{base}/treatment-plans", json={"patient_id": patient["id"], "items": [{"procedure_id": proc["id"]}]}
    ).json()
    client.post(f"{base}/treatment-plans/{plan['id']}/status", json={"status": "accepted"})
    invoice = client.post(
        f"{base}/payments", json={"treatment_plan_id": plan["id"], "amount": 200000, "method": "cash"}
    ).json()["invoice"]
    return {"base": base, "invoice": invoice}


def pdf_images(content: bytes) -> int:
    page = PdfReader(io.BytesIO(content)).pages[0]
    return len(page.images)


def test_logo_upload_shows_on_pdf(client, setup):
    base = setup["base"]
    invoice_pdf = f"{base}/invoices/{setup['invoice']['id']}/pdf"
    assert pdf_images(client.get(invoice_pdf).content) == 0

    response = client.put(f"{base}/logo", files={"file": ("logo.png", tiny_png(), "image/png")})
    assert response.status_code == 200 and response.json()["has_logo"] is True
    assert client.get(f"{base}/logo").headers["content-type"] == "image/png"
    assert pdf_images(client.get(invoice_pdf).content) == 1

    assert client.delete(f"{base}/logo").json()["has_logo"] is False
    assert client.get(f"{base}/logo").status_code == 404


def test_logo_must_be_a_small_png_or_jpeg(client, setup):
    base = setup["base"]
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><image href="file:///etc/passwd"/></svg>'
    assert client.put(f"{base}/logo", files={"file": ("x.svg", svg, "image/svg+xml")}).status_code == 422
    big = b"\x89PNG\r\n\x1a\n" + b"0" * 600_000
    assert client.put(f"{base}/logo", files={"file": ("big.png", big, "image/png")}).status_code == 413


def test_only_owner_changes_logo(client, anonymous, setup):
    base = setup["base"]
    client.post(f"{base}/users", json={"email": "dr@example.com", "role": "doctor"})
    files = {"file": ("logo.png", tiny_png(), "image/png")}
    assert anonymous.put(f"{base}/logo", files=files, headers=headers_for("dr@example.com")).status_code == 403


def test_share_invoice_by_whatsapp(client, anonymous, setup):
    base, invoice = setup["base"], setup["invoice"]
    link = client.post(f"{base}/invoices/{invoice['id']}/share").json()

    wa = urlparse(link["whatsapp_url"])
    assert (wa.netloc, wa.path) == ("wa.me", "/971501234567")
    text = parse_qs(wa.query)["text"][0]
    assert "INV-00001" in text and "AED 2,000.00" in text and link["url"] in text

    # Anyone with the link gets the PDF, without signing in.
    path = urlparse(link["url"]).path
    response = anonymous.get(path)
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf"


def test_share_links_cannot_be_changed_or_reused_after_expiry(anonymous, setup, client):
    invoice_id = setup["invoice"]["id"]
    token, _ = sharing.make_token("invoices", invoice_id)
    doc_id, expires, signature = token.split(".")
    assert anonymous.get(f"/shared/invoices/{token}").status_code == 200
    assert anonymous.get(f"/shared/invoices/{int(doc_id) + 1}.{expires}.{signature}").status_code == 404
    assert anonymous.get(f"/shared/invoices/{doc_id}.{int(expires) + 999}.{signature}").status_code == 404
    assert anonymous.get(f"/shared/credit-notes/{token}").status_code == 404
    assert anonymous.get("/shared/invoices/garbage").status_code == 404
    old, _ = sharing.make_token("invoices", invoice_id, now=int(time.time()) - 31 * 24 * 3600)
    assert anonymous.get(f"/shared/invoices/{old}").status_code == 404


def test_sharing_needs_a_secret_and_membership(client, anonymous, setup, monkeypatch):
    base, invoice = setup["base"], setup["invoice"]
    assert anonymous.post(f"{base}/invoices/{invoice['id']}/share", headers=headers_for("x@y.com")).status_code == 404
    monkeypatch.setattr(settings, "share_secret", "")
    assert client.post(f"{base}/invoices/{invoice['id']}/share").status_code == 503
