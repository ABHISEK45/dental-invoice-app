from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.db import SessionLocal, get_db
from app.main import app


@pytest.fixture
def plan(client):
    """The README example plan, accepted, with a deposit and 3 instalments."""
    clinic = client.post("/clinics", json={"name": "Smile Dental", "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    patient = client.post(f"{base}/patients", json={"name": "Aisha Khan"}).json()
    implant = client.post(
        f"{base}/procedures", json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    whitening = client.post(
        f"{base}/procedures", json={"name": "Whitening", "default_price": 100000, "vat_category": "standard"}
    ).json()
    plan = client.post(
        f"{base}/treatment-plans",
        json={
            "patient_id": patient["id"],
            "items": [
                {"procedure_id": implant["id"], "tooth_number": "36"},
                {"procedure_id": whitening["id"]},
            ],
        },
    ).json()
    url = f"{base}/treatment-plans/{plan['id']}"
    client.put(
        f"{url}/schedule",
        json={"deposit": 200000, "deposit_date": "2027-01-05", "instalments": 3, "first_due_date": "2027-02-05"},
    )
    client.post(f"{url}/status", json={"status": "accepted"})
    return {"base": base, "url": url, "id": plan["id"], "patient_id": patient["id"]}


def pay(client, plan, amount, method="cash"):
    return client.post(
        f"{plan['base']}/payments",
        json={"treatment_plan_id": plan["id"], "amount": amount, "method": method},
    )


def test_deposit_creates_readme_invoice(client, plan):
    response = pay(client, plan, 200000)
    assert response.status_code == 201, response.text
    invoice = response.json()["invoice"]
    assert invoice["invoice_number"] == "INV-00001"
    assert (invoice["type"], invoice["status"]) == ("simplified", "issued")
    assert (invoice["total_zero_rated"], invoice["total_standard"], invoice["vat_amount"]) == (165289, 33058, 1653)
    assert invoice["total"] == 200000
    zero_line, standard_line = invoice["lines"]
    assert zero_line["vat_rate"] == 0 and "Implant (36)" in zero_line["description"]
    assert (standard_line["vat_rate"], standard_line["vat_amount"]) == (5, 1653)

    plan_now = client.get(plan["url"]).json()
    assert plan_now["status"] == "in_progress"
    assert (plan_now["paid"], plan_now["balance"]) == (200000, 405000)
    assert [i["status"] for i in plan_now["instalments"]] == ["paid", "due", "due", "due"]


def test_numbers_are_sequential_and_vat_matches_plan(client, plan):
    numbers, vat, zero = [], 0, 0
    for amount in (200000, 135000, 100000, 35000, 135000):  # includes a partial payment
        invoice = pay(client, plan, amount).json()["invoice"]
        numbers.append(invoice["invoice_number"])
        vat += invoice["vat_amount"]
        zero += invoice["total_zero_rated"]
    assert numbers == [f"INV-0000{n}" for n in range(1, 6)]
    assert (vat, zero) == (5000, 500000)
    plan_now = client.get(plan["url"]).json()
    assert plan_now["balance"] == 0
    assert all(i["status"] == "paid" for i in plan_now["instalments"])


def test_overpayment_and_draft_plans_are_refused(client, plan):
    assert pay(client, plan, 605001).status_code == 422
    assert pay(client, plan, 0).status_code == 422
    client.post(f"{plan['url']}/status", json={"status": "cancelled"})
    assert pay(client, plan, 1000).status_code == 409


def test_invoices_cannot_be_edited_or_deleted(client, plan):
    invoice = pay(client, plan, 200000).json()["invoice"]
    url = f"{plan['base']}/invoices/{invoice['id']}"
    assert client.get(url).json()["invoice_number"] == "INV-00001"
    assert client.patch(url, json={"total": 1}).status_code == 405
    assert client.delete(url).status_code == 405


def test_partial_and_full_credit_notes(client, plan):
    invoice = pay(client, plan, 200000).json()["invoice"]
    url = f"{plan['base']}/invoices/{invoice['id']}/credit-notes"

    first = client.post(url, json={"reason": "Whitening cancelled", "amount": 50000})
    assert first.status_code == 201, first.text
    first = first.json()
    assert (first["credit_note_number"], first["invoice_number"], first["total"]) == ("CN-00001", "INV-00001", 50000)
    assert client.get(plan["url"]).json()["paid"] == 150000
    assert client.get(plan["url"]).json()["instalments"][0]["status"] == "due"

    assert client.post(url, json={"reason": "Too much", "amount": 150001}).status_code == 422
    rest = client.post(url, json={"reason": "Treatment cancelled"}).json()
    assert rest["total"] == 150000
    assert first["vat_amount"] + rest["vat_amount"] == invoice["vat_amount"]
    assert client.get(f"{plan['base']}/invoices/{invoice['id']}").json()["status"] == "credited"
    assert client.post(url, json={"reason": "Again"}).status_code == 409
    assert client.get(plan["url"]).json()["paid"] == 0

    notes = client.get(f"{plan['base']}/credit-notes", params={"patient_id": plan["patient_id"]}).json()
    assert [n["credit_note_number"] for n in notes] == ["CN-00001", "CN-00002"]


def test_pay_again_after_refund_keeps_vat_exact(client, plan):
    invoice = pay(client, plan, 200000).json()["invoice"]
    client.post(f"{plan['base']}/invoices/{invoice['id']}/credit-notes", json={"reason": "Card error", "amount": 70000})
    pay(client, plan, 300000)
    pay(client, plan, 175000)  # clears the plan
    invoices = client.get(f"{plan['base']}/invoices").json()
    notes = client.get(f"{plan['base']}/credit-notes").json()
    vat = sum(i["vat_amount"] for i in invoices) - sum(n["vat_amount"] for n in notes)
    assert vat == 5000
    assert client.get(plan["url"]).json()["balance"] == 0


def test_patient_balance(client, plan):
    pay(client, plan, 200000, method="bank_transfer")
    balance = client.get(f"{plan['base']}/patients/{plan['patient_id']}/balance").json()
    assert balance == {"patient_id": plan["patient_id"], "plans_total": 605000, "paid": 200000, "balance": 405000}
    payments = client.get(f"{plan['base']}/payments", params={"patient_id": plan["patient_id"]}).json()
    assert [p["method"] for p in payments] == ["bank_transfer"]


def test_other_clinic_cannot_see_invoices(client, plan):
    invoice = pay(client, plan, 200000).json()["invoice"]
    other = client.post("/clinics", json={"name": "Other"}).json()
    assert client.get(f"/clinics/{other['id']}/invoices/{invoice['id']}").status_code == 404
    assert client.post(
        f"/clinics/{other['id']}/invoices/{invoice['id']}/credit-notes", json={"reason": "x"}
    ).status_code == 404


def test_two_receptionists_at_once_get_different_numbers():
    """Real commits on separate connections, so the clinic row lock is exercised."""
    app.dependency_overrides.pop(get_db, None)
    from tests.conftest import OWNER, headers_for

    client = TestClient(app, headers=headers_for(OWNER))
    clinic = client.post("/clinics", json={"name": "Race Clinic", "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    patient = client.post(f"{base}/patients", json={"name": "P"}).json()
    proc = client.post(
        f"{base}/procedures", json={"name": "Aligners", "default_price": 1000000, "vat_category": "zero_rated"}
    ).json()
    plan = client.post(
        f"{base}/treatment-plans", json={"patient_id": patient["id"], "items": [{"procedure_id": proc["id"]}]}
    ).json()
    client.post(f"{base}/treatment-plans/{plan['id']}/status", json={"status": "accepted"})
    try:
        def one_payment(_):
            return client.post(
                f"{base}/payments", json={"treatment_plan_id": plan["id"], "amount": 1000, "method": "cash"}
            ).json()["invoice"]["invoice_number"]

        with ThreadPoolExecutor(max_workers=8) as pool:
            numbers = list(pool.map(one_payment, range(16)))
        assert sorted(numbers) == [f"INV-{n:05d}" for n in range(1, 17)]
    finally:
        with SessionLocal() as db:  # this test commits, so clean up after it
            for table in ("invoice_lines", "invoices", "payments", "instalments", "plan_items",
                          "treatment_plans", "procedures", "patients", "users"):
                db.execute(text(f"DELETE FROM {table} WHERE clinic_id = :c"), {"c": clinic["id"]})
            db.execute(text("DELETE FROM clinics WHERE id = :c"), {"c": clinic["id"]})
            db.commit()
