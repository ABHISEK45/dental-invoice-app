import pytest


@pytest.fixture
def clinic(client):
    response = client.post(
        "/clinics", json={"name": "Smile Dental", "trn": "100000000000003", "address": "Dubai"}
    )
    assert response.status_code == 201
    return response.json()


def test_create_and_update_clinic(client, clinic):
    assert clinic["currency"] == "AED"
    assert clinic["invoice_prefix"] == "INV-"
    response = client.patch(f"/clinics/{clinic['id']}", json={"address": "Abu Dhabi"})
    assert response.json()["address"] == "Abu Dhabi"
    assert response.json()["name"] == "Smile Dental"


def test_trn_must_be_15_digits(client):
    assert client.post("/clinics", json={"name": "X", "trn": "12345"}).status_code == 422


def test_unknown_clinic_is_404(client):
    assert client.get("/clinics/999999").status_code == 404
    assert client.get("/clinics/999999/patients").status_code == 404


def test_doctors_and_staff(client, clinic):
    url = f"/clinics/{clinic['id']}/users"
    doctor = {"email": "Dr.Sara@example.com", "name": "Dr Sara", "role": "doctor"}
    assert client.post(url, json=doctor).status_code == 201
    assert client.post(url, json=doctor).status_code == 409
    assert client.post(url, json={**doctor, "email": "x@example.com", "role": "admin"}).status_code == 422
    users = client.get(url).json()
    assert [(u["email"], u["role"]) for u in users] == [("owner@example.com", "owner"), ("dr.sara@example.com", "doctor")]


def test_procedure_price_list(client, clinic):
    url = f"/clinics/{clinic['id']}/procedures"
    implant = client.post(
        url, json={"name": "Implant", "default_price": 500000, "vat_category": "zero_rated"}
    ).json()
    client.post(url, json={"name": "Whitening", "default_price": 100000, "vat_category": "standard"})
    assert [p["name"] for p in client.get(url).json()] == ["Implant", "Whitening"]

    response = client.patch(f"{url}/{implant['id']}", json={"default_price": 550000})
    assert response.json()["default_price"] == 550000
    assert response.json()["vat_category"] == "zero_rated"


def test_procedure_needs_valid_vat_category_and_price(client, clinic):
    url = f"/clinics/{clinic['id']}/procedures"
    bad_category = {"name": "Scaling", "default_price": 30000, "vat_category": "exempt"}
    negative = {"name": "Scaling", "default_price": -1, "vat_category": "zero_rated"}
    missing = {"name": "Scaling", "default_price": 30000}
    for body in (bad_category, negative, missing):
        assert client.post(url, json=body).status_code == 422


def test_clinics_cannot_see_each_others_data(client, clinic):
    other = client.post("/clinics", json={"name": "Other Clinic"}).json()
    patient = client.post(f"/clinics/{clinic['id']}/patients", json={"name": "Aisha"}).json()
    assert client.get(f"/clinics/{other['id']}/patients/{patient['id']}").status_code == 404
    assert client.get(f"/clinics/{other['id']}/patients").json() == []


def test_patients_create_search_update(client, clinic):
    url = f"/clinics/{clinic['id']}/patients"
    aisha = client.post(url, json={"name": "Aisha Khan", "phone": "050 123 4567"}).json()
    client.post(url, json={"name": "Omar Ali", "email": "omar@example.com"})

    assert [p["name"] for p in client.get(url).json()] == ["Aisha Khan", "Omar Ali"]
    assert [p["name"] for p in client.get(url, params={"q": "omar"}).json()] == ["Omar Ali"]
    assert [p["name"] for p in client.get(url, params={"q": "4567"}).json()] == ["Aisha Khan"]

    response = client.patch(f"{url}/{aisha['id']}", json={"email": "aisha@example.com"})
    assert response.json()["email"] == "aisha@example.com"
    assert response.json()["phone"] == "050 123 4567"
    assert client.post(url, json={"name": "Bad", "email": "not-an-email"}).status_code == 422


def test_csv_import(client, clinic):
    url = f"/clinics/{clinic['id']}/patients"
    client.post(url, json={"name": "Aisha Khan", "phone": "+971 50 123 4567"})
    csv_text = (
        "\ufeffName,Phone,Email\n"
        "Aisha K,0501234567,\n"  # same phone as existing patient: skipped
        "Omar Ali,,omar@example.com\n"
        "Omar again,,OMAR@example.com\n"  # same email as row 3: skipped
        ",0559999999,\n"  # no name: error
        "Fatima,,not-an-email\n"  # bad email: error
        "\n"
        "Rahul Nair,055 222 3333,rahul@example.com\n"
    )
    response = client.post(
        f"{url}/import", files={"file": ("patients.csv", csv_text.encode("utf-8"), "text/csv")}
    )
    assert response.status_code == 200
    result = response.json()
    assert result["created"] == 2
    assert result["skipped_duplicates"] == 2
    assert [e["row"] for e in result["errors"]] == [5, 6]
    names = [p["name"] for p in client.get(url).json()]
    assert names == ["Aisha Khan", "Omar Ali", "Rahul Nair"]


def test_csv_import_needs_name_column(client, clinic):
    response = client.post(
        f"/clinics/{clinic['id']}/patients/import",
        files={"file": ("p.csv", b"phone,email\n0501234567,a@b.com\n", "text/csv")},
    )
    assert response.status_code == 400


def test_csv_import_rejects_non_utf8(client, clinic):
    response = client.post(
        f"/clinics/{clinic['id']}/patients/import",
        files={"file": ("p.csv", "name\nJos\u00e9\n".encode("latin-1"), "text/csv")},
    )
    assert response.status_code == 400


def test_required_fields_cannot_be_cleared(client, clinic):
    url = f"/clinics/{clinic['id']}"
    assert client.patch(url, json={"name": None}).status_code == 422
    assert client.patch(url, json={"address": None}).json()["address"] is None
