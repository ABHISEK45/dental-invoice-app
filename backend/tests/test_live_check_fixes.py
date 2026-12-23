"""Fixes from the first check of the live app (2026-12-23)."""

from tests.conftest import OWNER, headers_for


def test_owner_name_is_saved_at_setup_and_shown_in_me(client):
    clinic = client.post(
        "/clinics",
        json={"name": "Smile", "owner_name": "  Dr Sara  ", "phone": "+971 4 000 0000", "email": "hi@example.com"},
    ).json()
    assert clinic["phone"] == "+971 4 000 0000" and clinic["email"] == "hi@example.com"
    assert "owner_name" not in clinic
    me = client.get("/me").json()
    assert me["clinics"][0]["name"] == "Dr Sara"
    users = client.get(f"/clinics/{clinic['id']}/users").json()
    assert users[0]["name"] == "Dr Sara" and users[0]["email"] == OWNER


def test_anyone_can_change_their_own_name_but_not_their_role(client, anonymous):
    clinic_id = client.post("/clinics", json={"name": "Smile"}).json()["id"]
    client.post(f"/clinics/{clinic_id}/users", json={"email": "desk@example.com", "role": "receptionist"})
    desk = headers_for("desk@example.com")

    answer = anonymous.patch(f"/clinics/{clinic_id}/me", json={"name": "Mona", "role": "owner"}, headers=desk)
    assert answer.status_code == 200
    assert answer.json()["name"] == "Mona" and answer.json()["role"] == "receptionist"

    assert client.patch(f"/clinics/{clinic_id}/me", json={"name": ""}).json()["name"] is None


def test_strangers_cannot_rename_themselves_into_a_clinic(client, anonymous):
    clinic_id = client.post("/clinics", json={"name": "Smile"}).json()["id"]
    answer = anonymous.patch(
        f"/clinics/{clinic_id}/me", json={"name": "x"}, headers=headers_for("stranger@example.com")
    )
    assert answer.status_code == 404


def test_clinic_contact_can_be_changed_and_cleared(client):
    clinic_id = client.post("/clinics", json={"name": "Smile"}).json()["id"]
    assert client.patch(f"/clinics/{clinic_id}", json={"phone": "04 123 4567"}).json()["phone"] == "04 123 4567"
    assert client.patch(f"/clinics/{clinic_id}", json={"phone": None}).json()["phone"] is None
    assert client.patch(f"/clinics/{clinic_id}", json={"email": "not an email"}).status_code == 422
