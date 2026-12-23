from datetime import date, timedelta

import pytest


@pytest.fixture
def setup(client):
    clinic = client.post("/clinics", json={"name": "Smile Dental", "trn": "100000000000003", "address": "Dubai"}).json()
    base = f"/clinics/{clinic['id']}"
    patient = client.post(f"{base}/patients", json={"name": "Aisha Khan"}).json()
    doctor = client.post(f"{base}/users", json={"email": "sara@example.com", "role": "doctor"}).json()
    receptionist = client.post(
        f"{base}/users", json={"email": "desk@example.com", "role": "receptionist"}
    ).json()
    procedures = f"{base}/procedures"
    implant = client.post(
        procedures, json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    whitening = client.post(
        procedures, json={"name": "Whitening", "default_price": 100000, "vat_category": "standard"}
    ).json()
    return {
        "plans": f"{base}/treatment-plans",
        "base": base,
        "patient": patient,
        "doctor": doctor,
        "receptionist": receptionist,
        "implant": implant,
        "whitening": whitening,
    }


def create_readme_plan(client, s, **extra):
    body = {
        "patient_id": s["patient"]["id"],
        "doctor_id": s["doctor"]["id"],
        "items": [
            {"procedure_id": s["implant"]["id"], "tooth_number": "36", "stage": "Implant placement"},
            {"procedure_id": s["whitening"]["id"], "stage": "Whitening"},
        ],
        **extra,
    }
    response = client.post(s["plans"], json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_create_plan_matches_readme_example(client, setup):
    plan = create_readme_plan(client, setup)
    assert plan["status"] == "draft"
    assert (plan["subtotal"], plan["vat"], plan["total"]) == (600000, 5000, 605000)
    implant, whitening = plan["items"]
    assert (implant["procedure_name"], implant["tooth_number"], implant["vat"]) == ("Implant", "36", 0)
    assert (whitening["vat_category"], whitening["total"]) == ("standard", 105000)


def test_plan_keeps_its_price_when_price_list_changes(client, setup):
    plan = create_readme_plan(client, setup)
    client.patch(f"{setup['base']}/procedures/{setup['implant']['id']}", json={"default_price": 1})
    assert client.get(f"{setup['plans']}/{plan['id']}").json()["total"] == 605000


def test_custom_price_and_discount(client, setup):
    plan = client.post(
        setup["plans"],
        json={
            "patient_id": setup["patient"]["id"],
            "discount": 60000,
            "items": [
                {"procedure_id": setup["implant"]["id"]},
                {"procedure_id": setup["whitening"]["id"], "price": 100000},
            ],
        },
    ).json()
    assert [i["discount"] for i in plan["items"]] == [50000, 10000]
    assert (plan["vat"], plan["total"]) == (4500, 544500)


def test_bad_plans_are_rejected(client, setup):
    plans, patient_id = setup["plans"], setup["patient"]["id"]
    implant = {"procedure_id": setup["implant"]["id"]}
    assert client.post(plans, json={"patient_id": patient_id, "items": []}).status_code == 422
    assert client.post(plans, json={"patient_id": 999999, "items": [implant]}).status_code == 404
    too_much = {"patient_id": patient_id, "discount": 600000, "items": [implant]}
    assert client.post(plans, json=too_much).status_code == 422
    not_a_doctor = {"patient_id": patient_id, "doctor_id": setup["receptionist"]["id"], "items": [implant]}
    assert client.post(plans, json=not_a_doctor).status_code == 422


def test_schedule_with_deposit(client, setup):
    plan = create_readme_plan(client, setup)
    response = client.put(
        f"{setup['plans']}/{plan['id']}/schedule",
        json={
            "deposit": 200000,
            "deposit_date": "2027-01-31",
            "instalments": 3,
            "first_due_date": "2027-02-28",
        },
    )
    assert response.status_code == 200, response.text
    instalments = response.json()["instalments"]
    assert [(i["due_date"], i["amount"]) for i in instalments] == [
        ("2027-01-31", 200000),
        ("2027-02-28", 135000),
        ("2027-03-28", 135000),
        ("2027-04-28", 135000),
    ]
    assert sum(i["amount"] for i in instalments) == plan["total"]


def test_schedule_replaces_the_old_one_and_shows_overdue(client, setup):
    plan = create_readme_plan(client, setup)
    url = f"{setup['plans']}/{plan['id']}/schedule"
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    client.put(url, json={"deposit": 5000, "deposit_date": yesterday, "instalments": 2, "first_due_date": "2099-01-01"})
    instalments = client.put(
        url, json={"deposit": 605000, "deposit_date": yesterday, "instalments": 0}
    ).json()["instalments"]
    assert [(i["amount"], i["status"]) for i in instalments] == [(605000, "overdue")]


def test_bad_schedule_is_rejected(client, setup):
    plan = create_readme_plan(client, setup)
    url = f"{setup['plans']}/{plan['id']}/schedule"
    too_big = {"deposit": 700000, "deposit_date": "2027-01-01", "instalments": 1, "first_due_date": "2027-02-01"}
    assert client.put(url, json=too_big).status_code == 422


def test_editing_a_draft_recalculates_and_clears_the_schedule(client, setup):
    plan = create_readme_plan(client, setup)
    url = f"{setup['plans']}/{plan['id']}"
    client.put(f"{url}/schedule", json={"deposit": 605000, "deposit_date": "2027-01-01", "instalments": 0})
    updated = client.patch(url, json={"discount": 100000}).json()
    assert updated["total"] < 605000
    assert len(updated["items"]) == 2
    assert updated["instalments"] == []


def test_status_flow(client, setup):
    plan = create_readme_plan(client, setup)
    url = f"{setup['plans']}/{plan['id']}"
    assert client.post(f"{url}/status", json={"status": "completed"}).status_code == 409
    assert client.post(f"{url}/status", json={"status": "accepted"}).json()["status"] == "accepted"
    assert client.patch(url, json={"discount": 0}).status_code == 409
    assert client.post(f"{url}/status", json={"status": "in_progress"}).json()["status"] == "in_progress"
    # Can't complete until it is paid in full.
    assert client.post(f"{url}/status", json={"status": "completed"}).status_code == 409
    client.post(
        f"{setup['base']}/payments",
        json={"treatment_plan_id": plan["id"], "amount": 605000, "method": "cash"},
    )
    assert client.post(f"{url}/status", json={"status": "completed"}).json()["status"] == "completed"
    schedule = {"deposit": 605000, "deposit_date": "2027-01-01", "instalments": 0}
    assert client.put(f"{url}/schedule", json=schedule).status_code == 409


def test_list_plans_by_patient(client, setup):
    create_readme_plan(client, setup)
    other = client.post(f"{setup['base']}/patients", json={"name": "Omar"}).json()
    assert len(client.get(setup["plans"]).json()) == 1
    assert client.get(setup["plans"], params={"patient_id": other["id"]}).json() == []


def test_plans_are_private_to_their_clinic(client, setup):
    plan = create_readme_plan(client, setup)
    other = client.post("/clinics", json={"name": "Other"}).json()
    assert client.get(f"/clinics/{other['id']}/treatment-plans/{plan['id']}").status_code == 404
    other_proc = client.post(
        f"/clinics/{other['id']}/procedures",
        json={"name": "X", "default_price": 1, "vat_category": "standard"},
    ).json()
    body = {"patient_id": setup["patient"]["id"], "items": [{"procedure_id": other_proc["id"]}]}
    assert client.post(setup["plans"], json=body).status_code == 404
