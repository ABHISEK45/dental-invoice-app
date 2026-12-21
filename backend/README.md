# Backend

FastAPI, SQLAlchemy and Alembic on PostgreSQL. Money is stored in fils (integers).

## Run locally

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # point DATABASE_URL at your Postgres
alembic upgrade head          # create the tables
uvicorn app.main:app --reload # http://localhost:8000/health
pytest                        # tests use the same database, and roll back
```

## Changing the database

Edit `app/models.py`, then:

```bash
alembic revision --autogenerate -m "what changed"
alembic upgrade head
```

## API so far

Open http://localhost:8000/docs for the full list. Until auth is added, the clinic is part of the URL.

- `POST /clinics`, `GET/PATCH /clinics/{id}`: clinic setup (name, address, TRN, logo, invoice prefixes)
- `GET/POST /clinics/{id}/users`: doctors and staff (owner, doctor, receptionist)
- `GET/POST /clinics/{id}/procedures`, `GET/PATCH .../{procedure_id}`: price list, each marked `zero_rated` or `standard`
- `GET/POST /clinics/{id}/patients` (search with `?q=`), `GET/PATCH .../{patient_id}`
- `POST /clinics/{id}/patients/import`: CSV upload with a `name` column and optional `phone` and `email`.
  Rows whose phone or email is already on file are skipped; bad rows are listed and the rest are imported.

Prices are whole fils: AED 5,000.00 is `500000`.
