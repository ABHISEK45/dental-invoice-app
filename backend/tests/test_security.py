"""Clinics kept apart, hostile input, and two people working at the same moment."""

import io
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import jwt
import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError
from sqlalchemy import event, text

from app import auth
from app.api.clinics import MAX_LOGO_PIXELS
from app.config import Settings, settings
from app.db import engine
from app.main import app
from tests.conftest import headers_for, make_token


def make_clinic(client, name="Smile Dental"):
    clinic = client.post("/clinics", json={"name": name, "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    zero = client.post(
        f"{base}/procedures", json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    standard = client.post(
        f"{base}/procedures", json={"name": "Whitening", "default_price": 100000, "vat_category": "standard"}
    ).json()
    patient = client.post(f"{base}/patients", json={"name": "Aisha", "phone": "0501234567"}).json()
    return {"base": base, "procedures": [zero["id"], standard["id"]], "patient_id": patient["id"]}


def make_plan(client, clinic, accept=True):
    items = [{"procedure_id": p} for p in clinic["procedures"]]
    plan = client.post(
        f"{clinic['base']}/treatment-plans", json={"patient_id": clinic["patient_id"], "items": items}
    ).json()
    if accept:
        client.post(f"{clinic['base']}/treatment-plans/{plan['id']}/status", json={"status": "accepted"})
    return plan["id"]


def pay(client, clinic, plan_id, amount, **extra):
    return client.post(
        f"{clinic['base']}/payments",
        json={"treatment_plan_id": plan_id, "amount": amount, "method": "cash", **extra},
    )


@pytest.fixture
def clinic(client):
    return make_clinic(client)


# Clinics kept apart


def test_every_clinic_route_refuses_another_clinics_staff(client, anonymous, clinic, monkeypatch):
    """Walks every route in the app, so a new one that forgets the check fails here."""
    monkeypatch.setattr(settings, "share_secret", "x" * 40)
    base = clinic["base"]
    plan_id = make_plan(client, clinic)
    invoice = pay(client, clinic, plan_id, 200000).json()["invoice"]
    note = client.post(f"{base}/invoices/{invoice['id']}/credit-notes", json={"reason": "x", "amount": 100}).json()
    user = client.get(f"{base}/users").json()[0]
    ids = {
        "patient_id": clinic["patient_id"],
        "plan_id": plan_id,
        "invoice_id": invoice["id"],
        "credit_note_id": note["id"],
        "procedure_id": clinic["procedures"][0],
        "user_id": user["id"],
        "kind": "invoices",
        "doc_id": invoice["id"],
    }
    stranger = headers_for("stranger@example.com")
    theirs = anonymous.post("/clinics", json={"name": "Theirs"}, headers=stranger).json()

    bodies = {
        "/payments": {"treatment_plan_id": plan_id, "amount": 1, "method": "cash"},
        "/treatment-plans": {
            "patient_id": clinic["patient_id"],
            "items": [{"procedure_id": clinic["procedures"][0]}],
        },
        "/status": {"status": "cancelled"},
        "/schedule": {"deposit": 605000, "deposit_date": "2027-01-01", "instalments": 0},
        "/credit-notes": {"reason": "x"},
        "/users": {"email": "a@example.com", "role": "owner"},
        "/procedures": {"name": "x", "default_price": 1, "vat_category": "standard"},
        "/patients": {"name": "x"},
    }
    checked = 0
    for path, operations in app.openapi()["paths"].items():
        if "{clinic_id}" not in path:
            continue
        for method in operations:
            url = path
            for name, value in ids.items():
                url = url.replace("{%s}" % name, str(value))
            body = {}
            if path.endswith(("/import", "/logo")) and method != "get":
                body = {"files": {"file": ("a.csv", b"name\nx", "text/csv")}}
            elif method in ("post", "put", "patch"):
                body = {"json": next((b for end, b in bodies.items() if path.endswith(end)), {})}
            # Their own sign-in on our clinic's address, then our records under their clinic's address.
            clinic_ids = [base.split("/")[-1]]
            if url.replace("{clinic_id}", "").count("{") == 0 and path.count("{") > 1:
                clinic_ids.append(str(theirs["id"]))
            for clinic_id in clinic_ids:
                response = anonymous.request(
                    method, url.replace("{clinic_id}", clinic_id), headers=stranger, **body
                )
                assert response.status_code == 404, (method, path, clinic_id, response.text)
                checked += 1
    assert checked > 40
    assert client.get(f"{base}/treatment-plans/{plan_id}").json()["status"] == "in_progress"


def test_filters_never_show_another_clinics_records(client, anonymous, clinic):
    pay(client, clinic, make_plan(client, clinic), 1000)
    stranger = headers_for("stranger@example.com")
    theirs = anonymous.post("/clinics", json={"name": "Theirs"}, headers=stranger).json()
    for what in ("payments", "invoices", "credit-notes", "treatment-plans"):
        url = f"/clinics/{theirs['id']}/{what}?patient_id={clinic['patient_id']}"
        assert anonymous.get(url, headers=stranger).json() == []


def test_every_table_has_row_level_security(db):
    rows = db.execute(
        text(
            "SELECT relname FROM pg_class JOIN pg_namespace n ON n.oid = relnamespace"
            " WHERE nspname = 'public' AND relkind = 'r' AND NOT relrowsecurity"
        )
    ).all()
    assert rows == []


# Accounts


def test_the_only_owner_cant_give_up_the_role(client, clinic):
    owner = client.get(f"{clinic['base']}/users").json()[0]
    for change in ({"role": "doctor"}, {"active": False}):
        assert client.patch(f"{clinic['base']}/users/{owner['id']}", json=change).status_code == 409
    assert client.get(f"{clinic['base']}/users").json()[0]["role"] == "owner"


def test_changing_email_to_another_invited_address_still_signs_in(client, anonymous, clinic):
    for email in ("old@example.com", "new@example.com"):
        client.post(f"{clinic['base']}/users", json={"email": email, "role": "doctor"})

    def me(email):
        token = make_token(email, sub="same-person")
        return anonymous.get("/me", headers={"Authorization": f"Bearer {token}"})

    first = me("old@example.com").json()["clinics"]
    again = me("new@example.com")
    assert again.status_code == 200
    assert again.json()["clinics"] == first  # one entry for the clinic, the record already linked

    # The old record is switched off: the new invitation takes over, and the old one stays off.
    client.patch(f"{clinic['base']}/users/{first[0]['user_id']}", json={"active": False})
    now = me("new@example.com").json()["clinics"]
    assert len(now) == 1 and now[0]["user_id"] != first[0]["user_id"]


def test_supabase_outage_doesnt_look_like_a_bad_sign_in(anonymous, monkeypatch):
    def unreachable(token):
        raise jwt.PyJWKClientConnectionError("down")

    monkeypatch.setattr(auth, "signing_key", unreachable)
    assert anonymous.get("/me", headers=headers_for("a@example.com")).status_code == 503


def test_weak_share_secret_is_refused():
    with pytest.raises(ValidationError):
        Settings(share_secret="short")
    with pytest.raises(ValidationError):
        Settings(share_secret="change-me-to-a-long-random-value")


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+psycopg"])
def test_database_url_from_any_host_works(scheme):
    assert Settings(database_url=f"{scheme}://u:p@h/db").database_url == "postgresql+psycopg://u:p@h/db"


# Hostile or broken input


def test_values_the_database_cant_hold_are_refused():
    # Real sessions: a refused value aborts the transaction that the `db` fixture shares.
    client = TestClient(app, headers=headers_for(f"values-{uuid.uuid4().hex[:8]}@example.com"))
    clinic = make_clinic(client)
    base = clinic["base"]
    assert client.get(f"{base}/patients/99999999999999").status_code == 422
    assert client.get("/clinics/99999999999999").status_code == 422
    assert pay(client, clinic, 10**30, 1).status_code == 422
    assert client.get(f"{base}/patients", params={"q": "\0"}).status_code == 200
    response = client.post(f"{base}/patients", json={"name": "A\0\x0bli"})
    assert response.json()["name"] == "Ali"
    broken = b'{"name": "Ali\\ud800"}'
    response = client.post(f"{base}/patients", content=broken, headers={"Content-Type": "application/json"})
    assert response.json()["name"] == "Ali"


def test_payment_dates(client, clinic):
    plan_id = make_plan(client, clinic)
    paid = pay(client, clinic, plan_id, 100, received_at="2026-12-01T10:00:00").json()["payment"]
    assert paid["received_at"].startswith(("2026-12-01T06:00:00", "2026-12-01T10:00:00+04"))  # UAE time
    assert pay(client, clinic, plan_id, 100, received_at="0001-01-01T00:00:00+14:00").status_code == 422
    assert client.get(f"{clinic['base']}/payments").status_code == 200


def test_oversized_requests_are_refused(client, clinic):
    assert client.patch(clinic["base"], json={"address": "x" * 501}).status_code == 422
    assert client.patch(clinic["base"], json={"address": "x" * 7_000_000}).status_code == 413
    huge = {"file": ("a.csv", b"name\n" + b"x" * 7_000_000, "text/csv")}
    assert client.post(f"{clinic['base']}/patients/import", files=huge).status_code == 413


def test_logo_that_unpacks_into_a_huge_picture_is_refused(client, clinic):
    side = int(MAX_LOGO_PIXELS**0.5) + 1
    out = io.BytesIO()
    Image.new("1", (side, side)).save(out, "PNG")
    assert len(out.getvalue()) < 500 * 1024
    response = client.put(f"{clinic['base']}/logo", files={"file": ("l.png", out.getvalue(), "image/png")})
    assert response.status_code == 422


def test_csv_that_cant_be_read_and_old_mac_line_endings(client, clinic):
    def upload(content):
        return client.post(f"{clinic['base']}/patients/import", files={"file": ("a.csv", content, "text/csv")})

    assert upload(b"name\n" + b"x" * 200_000).status_code == 400
    assert upload(b"name\n" + b"x\n" * 20_001).status_code == 413
    assert upload(b"name\rOmar\rSara").json()["created"] == 2
    assert upload(b"name\nHu\0da").json()["created"] == 1


def test_excel_export_keeps_formulas_as_text(client, clinic):
    formula = '=HYPERLINK("http://example.com","Click")'
    client.patch(f"{clinic['base']}/patients/{clinic['patient_id']}", json={"name": formula})
    pay(client, clinic, make_plan(client, clinic), 1000)
    content = client.get(f"{clinic['base']}/exports/accountant").content
    cell = openpyxl.load_workbook(io.BytesIO(content))["Invoices"]["C2"]
    assert (cell.value, cell.data_type) == (formula, "s")
    for month in ("9999-12", "0001-01"):
        assert client.get(f"{clinic['base']}/exports/accountant?month={month}").status_code == 422


def test_invoice_prefix_is_safe_in_a_file_name(client, clinic):
    for prefix in ("فاتورة-", 'A"\r\nX: y', "a b"):
        assert client.patch(clinic["base"], json={"invoice_prefix": prefix}).status_code == 422
    client.patch(clinic["base"], json={"invoice_prefix": "2027/"})
    invoice = pay(client, clinic, make_plan(client, clinic), 1000).json()["invoice"]
    assert invoice["invoice_number"] == "2027/00001"
    pdf = client.get(f"{clinic['base']}/invoices/{invoice['id']}/pdf")
    assert pdf.headers["content-disposition"] == 'inline; filename="2027-00001.pdf"'
    assert pdf.headers["cache-control"] == "no-store"


def test_a_crash_gives_a_plain_message_the_browser_can_read(monkeypatch):
    from app.api import clinics

    def broken(*args):
        raise RuntimeError("database password is hunter2")

    monkeypatch.setattr(clinics, "MeOut", broken)
    response = TestClient(app).get(
        "/me", headers={**headers_for("a@example.com"), "Origin": "http://localhost:5173"}
    )
    assert response.status_code == 500 and "hunter2" not in response.text
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


# Issued documents and retries


def test_issued_invoice_keeps_its_details(client, clinic):
    invoice = pay(client, clinic, make_plan(client, clinic), 1000).json()["invoice"]
    client.patch(f"{clinic['base']}/patients/{clinic['patient_id']}", json={"name": "Someone Else"})
    client.patch(clinic["base"], json={"name": "New Name", "trn": "999999999999999"})
    from pypdf import PdfReader

    pdf = client.get(f"{clinic['base']}/invoices/{invoice['id']}/pdf").content
    words = PdfReader(io.BytesIO(pdf)).pages[0].extract_text()
    assert "Aisha" in words and "Smile Dental" in words and "100000000000003" in words
    assert "Someone Else" not in words and "New Name" not in words


def test_sending_a_payment_or_refund_twice_records_it_once(client, clinic):
    plan_id = make_plan(client, clinic)
    key = str(uuid.uuid4())
    first = pay(client, clinic, plan_id, 1000, request_key=key).json()
    assert pay(client, clinic, plan_id, 1000, request_key=key).json() == first
    assert pay(client, clinic, plan_id, 2000, request_key=key).status_code == 409
    assert len(client.get(f"{clinic['base']}/invoices").json()) == 1

    url = f"{clinic['base']}/invoices/{first['invoice']['id']}/credit-notes"
    refund = {"reason": "x", "amount": 300, "request_key": key}
    note = client.post(url, json=refund).json()
    assert client.post(url, json=refund).json() == note
    assert client.post(url, json={**refund, "amount": 400}).status_code == 409
    assert len(client.get(f"{clinic['base']}/credit-notes").json()) == 1


# Two people at once (real transactions, so these leave a clinic behind in the test database)


def at_once(*calls):
    barrier = threading.Barrier(len(calls))

    def run(call):
        barrier.wait()
        return call()

    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def test_two_people_changing_one_plan():
    email = f"race-{uuid.uuid4().hex[:8]}@example.com"
    first, second = (TestClient(app, headers=headers_for(email)) for _ in range(2))
    clinic = make_clinic(first)
    base = clinic["base"]
    zero, standard = clinic["procedures"]
    schedule = {"deposit": 0, "deposit_date": "2027-01-01", "instalments": 3, "first_due_date": "2027-02-01"}
    for _ in range(4):
        url = f"{base}/treatment-plans/{make_plan(first, clinic, accept=False)}"
        at_once(
            lambda: first.patch(url, json={"items": [{"procedure_id": zero}]}),
            lambda: second.patch(url, json={"items": [{"procedure_id": standard}]}),
        )
        plan = first.get(url).json()
        assert sum(i["total"] for i in plan["items"]) == plan["total"]

        at_once(
            lambda: first.put(f"{url}/schedule", json=schedule),
            lambda: second.put(f"{url}/schedule", json=schedule),
        )
        plan = first.get(url).json()
        assert sum(i["amount"] for i in plan["instalments"]) == plan["total"]

        first.post(f"{url}/status", json={"status": "accepted"})
        codes = at_once(
            lambda: pay(first, clinic, plan["id"], 1000).status_code,
            lambda: second.post(f"{url}/status", json={"status": "cancelled"}).status_code,
        )
        assert sorted(codes) in ([200, 409], [201, 409])  # one wins, the other is told why

    csv = {"file": ("a.csv", b"name,phone\nZed,0559999999", "text/csv")}
    created = at_once(
        *(lambda c=c: c.post(f"{base}/patients/import", files=csv).json()["created"] for c in (first, second))
    )
    assert sorted(created) == [0, 1]


# Speed: the number of queries must not grow with the clinic


def test_lists_and_dashboard_dont_query_per_record(client, clinic):
    def count(path):
        queries = []
        listener = lambda *args: queries.append(args[2])  # noqa: E731
        event.listen(engine, "before_cursor_execute", listener)
        try:
            assert client.get(clinic["base"] + path).status_code == 200
        finally:
            event.remove(engine, "before_cursor_execute", listener)
        return len(queries)

    paths = ("/dashboard", "/invoices", "/credit-notes", "/treatment-plans", "/payments")

    def add_one():
        plan_id = make_plan(client, clinic)
        schedule = {"deposit": 605000, "deposit_date": "2020-01-01", "instalments": 0}
        client.put(f"{clinic['base']}/treatment-plans/{plan_id}/schedule", json=schedule)
        invoice = pay(client, clinic, plan_id, 1000).json()["invoice"]
        client.post(f"{clinic['base']}/invoices/{invoice['id']}/credit-notes", json={"reason": "x", "amount": 1})

    add_one()
    before = [count(p) for p in paths]
    for _ in range(3):
        add_one()
    assert [count(p) for p in paths] == before


def test_invoice_pages(client, clinic):
    plan_id = make_plan(client, clinic)
    for _ in range(3):
        pay(client, clinic, plan_id, 1000)
    page = client.get(f"{clinic['base']}/invoices?newest_first=true&limit=2").json()
    assert [i["invoice_number"] for i in page] == ["INV-00003", "INV-00002"]
    assert page[0]["patient_name"] == "Aisha"
    page = client.get(f"{clinic['base']}/invoices?newest_first=true&limit=2&offset=2").json()
    assert [i["invoice_number"] for i in page] == ["INV-00001"]
