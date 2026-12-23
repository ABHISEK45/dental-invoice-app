"""Edge cases found in the full-app test before going online."""

import io

import pytest
from PIL import Image

from app.schemas import MAX_FILS
from tests.conftest import headers_for


@pytest.fixture
def setup(client):
    clinic = client.post("/clinics", json={"name": "Edge Dental", "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    patient = client.post(f"{base}/patients", json={"name": "Ali", "phone": "+971 50 123 4567"}).json()
    cleaning = client.post(
        f"{base}/procedures", json={"name": "Cleaning", "default_price": 10000, "vat_category": "standard"}
    ).json()
    plan = client.post(
        f"{base}/treatment-plans", json={"patient_id": patient["id"], "items": [{"procedure_id": cleaning["id"]}]}
    ).json()
    url = f"{base}/treatment-plans/{plan['id']}"
    client.post(f"{url}/status", json={"status": "accepted"})
    return {"base": base, "url": url, "plan_id": plan["id"], "patient": patient, "procedure": cleaning}


def pay(client, setup, amount, **extra):
    return client.post(
        f"{setup['base']}/payments",
        json={"treatment_plan_id": setup["plan_id"], "amount": amount, "method": "cash", **extra},
    )


def test_huge_amounts_are_refused_not_a_server_error(client, setup):
    base = setup["base"]
    too_big = MAX_FILS + 1
    assert client.post(
        f"{base}/procedures", json={"name": "X", "default_price": 10**19, "vat_category": "standard"}
    ).status_code == 422
    assert client.post(
        f"{base}/treatment-plans",
        json={"patient_id": setup["patient"]["id"], "items": [{"procedure_id": setup["procedure"]["id"], "price": too_big}]},
    ).status_code == 422
    assert pay(client, setup, too_big).status_code == 422


def test_blank_text_counts_as_missing(client, setup):
    base = setup["base"]
    assert client.post(f"{base}/patients", json={"name": "   "}).status_code == 422
    assert client.post("/clinics", json={"name": " "}).status_code == 422
    invoice = pay(client, setup, 100).json()["invoice"]
    assert client.post(f"{base}/invoices/{invoice['id']}/credit-notes", json={"reason": "  "}).status_code == 422
    patient = client.post(f"{base}/patients", json={"name": "  Sara  "}).json()
    assert patient["name"] == "Sara"


def test_search_treats_wildcards_as_text_and_matches_local_phone_numbers(client, setup):
    base = setup["base"]
    client.post(f"{base}/patients", json={"name": "100% Smile", "phone": "0559876543"})
    names = lambda q: [p["name"] for p in client.get(f"{base}/patients", params={"q": q}).json()]
    assert names("%") == ["100% Smile"]
    assert names("_") == []
    assert names("050 123 4567") == ["Ali"]  # stored as +971 50 123 4567
    assert names("+971559876543") == ["100% Smile"]  # stored as 055...
    assert names("9876") == ["100% Smile"]
    assert client.get(f"{base}/patients", params={"limit": -1}).status_code == 422


def test_payment_date_cannot_be_in_the_future(client, setup):
    assert pay(client, setup, 100, received_at="2099-01-01T00:00:00Z").status_code == 422
    assert pay(client, setup, 100, received_at="2026-01-01T09:00:00+04:00").status_code == 201


def test_a_paid_plan_is_refunded_before_it_can_be_cancelled(client, setup):
    base, url = setup["base"], setup["url"]
    invoice = pay(client, setup, 5000).json()["invoice"]
    response = client.post(f"{url}/status", json={"status": "cancelled"})
    assert response.status_code == 409 and "Refund" in response.json()["detail"]

    client.post(f"{base}/invoices/{invoice['id']}/credit-notes", json={"reason": "Treatment stopped"})
    assert client.post(f"{url}/status", json={"status": "cancelled"}).json()["status"] == "cancelled"


def test_refund_on_a_completed_plan_does_not_make_the_patient_owe(client, setup):
    base, url = setup["base"], setup["url"]
    invoice = pay(client, setup, 10500).json()["invoice"]
    client.post(f"{url}/status", json={"status": "completed"})
    client.post(f"{base}/invoices/{invoice['id']}/credit-notes", json={"reason": "Goodwill", "amount": 1000})
    balance = client.get(f"{base}/patients/{setup['patient']['id']}/balance").json()
    assert (balance["paid"], balance["balance"]) == (9500, 0)


def image_bytes(fmt: str) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (40, 20), "teal").save(out, fmt)
    return out.getvalue()


def test_logo_must_be_a_whole_image(client, setup):
    base = setup["base"]
    upload = lambda content: client.put(f"{base}/logo", files={"file": ("logo.png", content, "image/png")})
    assert upload(b"\x89PNG\r\n\x1a\nGARBAGE").status_code == 422
    assert upload(image_bytes("PNG")[:-30]).status_code == 422  # cut off
    assert upload(image_bytes("GIF")).status_code == 422
    assert upload(image_bytes("JPEG")).json()["has_logo"] is True


def test_csv_saved_with_semicolons(client, setup):
    csv = "name;phone\nNoor;0501112222\n".encode()
    result = client.post(f"{setup['base']}/patients/import", files={"file": ("p.csv", csv, "text/csv")}).json()
    assert result["created"] == 1 and result["errors"] == []


def test_money_in_error_messages_is_shown_in_aed(client, setup):
    invoice = pay(client, setup, 500).json()["invoice"]
    response = pay(client, setup, 10001)
    assert response.json()["detail"] == "Payment is more than the plan's balance of AED 100.00"
    response = client.post(
        f"{setup['base']}/invoices/{invoice['id']}/credit-notes", json={"reason": "x", "amount": 501}
    )
    assert response.json()["detail"] == "Only AED 5.00 of this invoice is left to refund"


def test_clinic_needs_trn_and_address_before_taking_payments(client, setup):
    client.patch(setup["base"], json={"address": ""})
    response = pay(client, setup, 100)
    assert response.status_code == 409 and "TRN and address" in response.json()["detail"]
    client.patch(setup["base"], json={"address": "Al Wasl Road, Dubai"})
    assert pay(client, setup, 100).status_code == 201


def test_payments_show_who_recorded_them(client, anonymous, setup):
    base = setup["base"]
    client.post(f"{base}/users", json={"email": "desk@example.com", "name": "Mariam", "role": "receptionist"})
    pay(client, setup, 100)
    anonymous.post(
        f"{base}/payments",
        json={"treatment_plan_id": setup["plan_id"], "amount": 200, "method": "card"},
        headers=headers_for("desk@example.com"),
    )
    payments = client.get(f"{base}/payments", params={"patient_id": setup["patient"]["id"]}).json()
    assert [(p["amount"], p["recorded_by"]) for p in payments] == [(100, "owner@example.com"), (200, "Mariam")]
