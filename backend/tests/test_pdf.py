import io

import pytest
from pypdf import PdfReader

from app.pdf import aed


def test_aed_format():
    assert aed(165289) == "1,652.89"
    assert aed(5) == "0.05"
    assert aed(100000000) == "1,000,000.00"


@pytest.fixture
def invoice(client):
    clinic = client.post(
        "/clinics", json={"name": "Smile Dental", "trn": "100000000000003", "address": "Jumeirah, Dubai"}
    ).json()
    base = f"/clinics/{clinic['id']}"
    patient = client.post(f"{base}/patients", json={"name": "Aisha <Khan>"}).json()
    implant = client.post(
        f"{base}/procedures", json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    whitening = client.post(
        f"{base}/procedures", json={"name": "Whitening", "default_price": 100000, "vat_category": "standard"}
    ).json()
    plan = client.post(
        f"{base}/treatment-plans",
        json={"patient_id": patient["id"], "items": [{"procedure_id": implant["id"]}, {"procedure_id": whitening["id"]}]},
    ).json()
    client.post(f"{base}/treatment-plans/{plan['id']}/status", json={"status": "accepted"})
    result = client.post(
        f"{base}/payments", json={"treatment_plan_id": plan["id"], "amount": 200000, "method": "card"}
    ).json()
    return base, result["invoice"]


def pdf_text(response) -> str:
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "application/pdf"
    return PdfReader(io.BytesIO(response.content)).pages[0].extract_text()


def test_invoice_pdf(client, invoice):
    base, inv = invoice
    response = client.get(f"{base}/invoices/{inv['id']}/pdf")
    assert 'filename="INV-00001.pdf"' in response.headers["content-disposition"]
    text = pdf_text(response)
    for expected in ("Tax Invoice", "INV-00001", "100000000000003", "Aisha <Khan>", "Card",
                     "1,652.89", "16.53", "2,000.00"):
        assert expected in text


def test_credit_note_pdf(client, invoice):
    base, inv = invoice
    note = client.post(
        f"{base}/invoices/{inv['id']}/credit-notes", json={"reason": "Whitening cancelled", "amount": 50000}
    ).json()
    text = pdf_text(client.get(f"{base}/credit-notes/{note['id']}/pdf"))
    for expected in ("Tax Credit Note", "CN-00001", "INV-00001", "Whitening cancelled", "500.00"):
        assert expected in text
