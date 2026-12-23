import io
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from openpyxl import load_workbook

from app.reports import UAE, uae_today


@pytest.fixture
def clinic(client):
    clinic = client.post("/clinics", json={"name": "Smile Dental", "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    implant = client.post(
        f"{base}/procedures", json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    whitening = client.post(
        f"{base}/procedures", json={"name": "Whitening", "default_price": 100000, "vat_category": "standard"}
    ).json()

    def make_plan(name, schedule):
        patient = client.post(f"{base}/patients", json={"name": name, "phone": "0501234567"}).json()
        plan = client.post(
            f"{base}/treatment-plans",
            json={"patient_id": patient["id"], "items": [{"procedure_id": implant["id"]}, {"procedure_id": whitening["id"]}]},
        ).json()
        client.put(f"{base}/treatment-plans/{plan['id']}/schedule", json=schedule)
        client.post(f"{base}/treatment-plans/{plan['id']}/status", json={"status": "accepted"})
        return plan

    def pay(plan, amount, received_at=None):
        body = {"treatment_plan_id": plan["id"], "amount": amount, "method": "cash"}
        if received_at:
            body["received_at"] = received_at.isoformat()
        return client.post(f"{base}/payments", json=body).json()["invoice"]

    return {"base": base, "make_plan": make_plan, "pay": pay}


def test_dashboard(client, clinic):
    today = uae_today()
    long_ago = (today - timedelta(days=60)).isoformat()
    last_month = today - timedelta(days=40)
    # Late plan: deposit and first instalment are past due, only the deposit is paid.
    late = clinic["make_plan"](
        "Late Patient",
        {"deposit": 200000, "deposit_date": long_ago, "instalments": 3,
         "first_due_date": (today - timedelta(days=30)).isoformat()},
    )
    clinic["pay"](late, 200000, datetime.combine(last_month, datetime.min.time(), tzinfo=UAE))
    # On-time plan: paid today.
    on_time = clinic["make_plan"](
        "On Time", {"deposit": 605000, "deposit_date": today.isoformat(), "instalments": 0}
    )
    invoice = clinic["pay"](on_time, 100000)
    client.post(f"{clinic['base']}/invoices/{invoice['id']}/credit-notes", json={"reason": "Card error", "amount": 10000})

    data = client.get(f"{clinic['base']}/dashboard").json()
    assert data["collected_today"] == 90000
    if last_month.month != today.month:
        assert data["collected_this_month"] == 90000
    assert data["pending_dues"] == (605000 - 200000) + (605000 - 90000)
    assert [o["patient_name"] for o in data["overdue"]] == ["Late Patient"]
    assert data["overdue"][0]["overdue_amount"] == 135000
    assert data["overdue"][0]["oldest_due_date"] == (today - timedelta(days=30)).isoformat()
    assert data["overdue_total"] == 135000


def test_accountant_export(client, clinic):
    plan = clinic["make_plan"]("Aisha", {"deposit": 605000, "deposit_date": "2027-01-01", "instalments": 0})
    first = clinic["pay"](plan, 200000, datetime(2026, 11, 10, 12, tzinfo=UAE))
    clinic["pay"](plan, 405000, datetime(2026, 11, 30, 23, 30, tzinfo=UAE))
    client.post(f"{clinic['base']}/invoices/{first['id']}/credit-notes", json={"reason": "Refund", "amount": 50000})

    # Invoices are dated when issued (now), so export the current month.
    month = uae_today().strftime("%Y-%m")
    response = client.get(f"{clinic['base']}/exports/accountant", params={"month": month})
    assert response.status_code == 200
    assert f'vat-{month}.xlsx' in response.headers["content-disposition"]
    book = load_workbook(io.BytesIO(response.content))
    assert book.sheetnames == ["VAT summary", "Invoices", "Credit notes"]

    rows = {r[0]: r[1:] for r in book["VAT summary"].iter_rows(values_only=True) if r and r[0]}
    issued_vat, credited_vat, net_vat = rows["VAT at 5%"]
    assert issued_vat == Decimal("50.00") or float(issued_vat) == 50.0
    assert float(rows["Total received"][2]) == 5550.0
    assert float(rows["Zero-rated (0%) supplies"][0]) == 5000.0
    assert rows["Number of invoices"][0] == 2

    invoices = list(book["Invoices"].iter_rows(values_only=True))
    assert invoices[0][0] == "Invoice number"
    assert [r[0] for r in invoices[1:]] == ["INV-00001", "INV-00002"]
    notes = list(book["Credit notes"].iter_rows(values_only=True))
    assert notes[1][0] == "CN-00001" and notes[1][2] == "INV-00001"


def test_export_other_month_is_empty_and_bad_month_rejected(client, clinic):
    response = client.get(f"{clinic['base']}/exports/accountant", params={"month": "2020-01"})
    book = load_workbook(io.BytesIO(response.content))
    assert book["Invoices"].max_row == 1
    assert client.get(f"{clinic['base']}/exports/accountant", params={"month": "January"}).status_code == 422
