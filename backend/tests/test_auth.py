import time

from cryptography.hazmat.primitives.asymmetric import ec

from tests.conftest import OWNER, headers_for, make_token


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def test_no_or_bad_token_is_refused(client, anonymous):
    clinic = client.post("/clinics", json={"name": "Smile"}).json()
    url = f"/clinics/{clinic['id']}/patients"
    assert anonymous.get(url).status_code == 401
    assert anonymous.get(url, headers=bearer("not-a-token")).status_code == 401
    expired = make_token(OWNER, exp=int(time.time()) - 10)
    assert anonymous.get(url, headers=bearer(expired)).status_code == 401
    wrong_issuer = make_token(OWNER, iss="https://evil.supabase.co/auth/v1")
    assert anonymous.get(url, headers=bearer(wrong_issuer)).status_code == 401
    wrong_audience = make_token(OWNER, aud="anon")
    assert anonymous.get(url, headers=bearer(wrong_audience)).status_code == 401
    forged = make_token(OWNER, key=ec.generate_private_key(ec.SECP256R1()))
    assert anonymous.get(url, headers=bearer(forged)).status_code == 401
    assert anonymous.post("/clinics", json={"name": "X"}).status_code == 401
    assert anonymous.get(url, headers=headers_for(OWNER)).status_code == 200


def test_creator_is_owner_and_me_lists_clinics(client):
    clinic = client.post("/clinics", json={"name": "Smile"}).json()
    me = client.get("/me").json()
    assert me["email"] == OWNER
    assert [(c["clinic_id"], c["role"]) for c in me["clinics"]] == [(clinic["id"], "owner")]


def test_other_clinics_data_is_hidden(client, anonymous):
    mine = client.post("/clinics", json={"name": "Mine"}).json()
    patient = client.post(f"/clinics/{mine['id']}/patients", json={"name": "Aisha"}).json()
    stranger = headers_for("stranger@example.com")
    theirs = anonymous.post("/clinics", json={"name": "Theirs"}, headers=stranger).json()

    base = f"/clinics/{mine['id']}"
    for path in ("", "/patients", f"/patients/{patient['id']}", "/invoices", "/dashboard", "/users"):
        assert anonymous.get(base + path, headers=stranger).status_code == 404, path
    assert anonymous.post(f"{base}/patients", json={"name": "X"}, headers=stranger).status_code == 404
    # Their own clinic works, and a made-up clinic id looks the same as someone else's.
    assert anonymous.get(f"/clinics/{theirs['id']}", headers=stranger).status_code == 200
    assert anonymous.get("/clinics/99999999", headers=stranger).status_code == 404
    assert [c["clinic_name"] for c in anonymous.get("/me", headers=stranger).json()["clinics"]] == ["Theirs"]


def test_staff_get_access_by_email_and_roles_are_enforced(client, anonymous):
    clinic = client.post("/clinics", json={"name": "Smile"}).json()
    base = f"/clinics/{clinic['id']}"
    client.post(f"{base}/users", json={"email": "Desk@Example.com", "role": "receptionist"})
    desk = headers_for("desk@example.com")

    # Linked on first sign-in, case of the email doesn't matter.
    me = anonymous.get("/me", headers=desk).json()
    assert [(c["clinic_id"], c["role"]) for c in me["clinics"]] == [(clinic["id"], "receptionist")]
    assert [u["signed_in"] for u in client.get(f"{base}/users").json()] == [True, True]

    # A receptionist can do the daily work...
    assert anonymous.post(f"{base}/patients", json={"name": "Aisha"}, headers=desk).status_code == 201
    assert anonymous.get(f"{base}/dashboard", headers=desk).status_code == 200
    # ...but not change the clinic, staff, price list, issue refunds or export.
    procedure = {"name": "Implant", "default_price": 1, "vat_category": "zero_rated"}
    assert anonymous.post(f"{base}/procedures", json=procedure, headers=desk).status_code == 403
    assert anonymous.patch(base, json={"name": "Mine now"}, headers=desk).status_code == 403
    staff = {"email": "friend@example.com", "role": "owner"}
    assert anonymous.post(f"{base}/users", json=staff, headers=desk).status_code == 403
    assert anonymous.get(f"{base}/exports/accountant", headers=desk).status_code == 403
    assert anonymous.post(f"{base}/invoices/1/credit-notes", json={"reason": "x"}, headers=desk).status_code == 403


def test_someone_else_with_a_staff_email_cannot_take_over_a_linked_account(client, anonymous):
    clinic = client.post("/clinics", json={"name": "Smile"}).json()
    base = f"/clinics/{clinic['id']}"
    client.post(f"{base}/users", json={"email": "dr@example.com", "role": "doctor"})
    assert anonymous.get(base, headers=headers_for("dr@example.com")).status_code == 200
    # A different Supabase account (new sub) with the same email doesn't match the linked record.
    impostor = make_token("dr@example.com", sub="00000000-0000-0000-0000-000000000000")
    assert anonymous.get(base, headers=bearer(impostor)).status_code == 404


def test_switched_off_staff_lose_access_and_last_owner_stays(client, anonymous):
    clinic = client.post("/clinics", json={"name": "Smile"}).json()
    base = f"/clinics/{clinic['id']}"
    doctor = client.post(f"{base}/users", json={"email": "dr@example.com", "role": "doctor"}).json()
    dr = headers_for("dr@example.com")
    assert anonymous.get(base, headers=dr).status_code == 200
    assert client.patch(f"{base}/users/{doctor['id']}", json={"active": False}).json()["active"] is False
    assert anonymous.get(base, headers=dr).status_code == 404
    assert anonymous.get("/me", headers=dr).json()["clinics"] == []

    owner_id = client.get("/me").json()["clinics"][0]["user_id"]
    assert client.patch(f"{base}/users/{owner_id}", json={"role": "doctor"}).status_code == 409
    assert client.patch(f"{base}/users/{owner_id}", json={"active": False}).status_code == 409
    assert client.get(base).status_code == 200
