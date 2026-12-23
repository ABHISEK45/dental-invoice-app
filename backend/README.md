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
- `GET/POST /clinics/{id}/treatment-plans` (filter with `?patient_id=`), `GET/PATCH .../{plan_id}`:
  a plan's items are copied from the price list (price can be changed per item). A discount is taken off
  before VAT and shared between items by price. Only a draft can be edited, and editing clears its schedule.
- `POST .../{plan_id}/status`: draft → accepted → in_progress → completed, or cancelled at any step before completed.
- `PUT .../{plan_id}/schedule`: deposit plus N equal instalments every `interval_months`. The last
  instalment is the remaining balance, so the schedule always adds up to the plan total. An instalment
  past its due date shows as `overdue`.
- `POST /clinics/{id}/payments`: record a cash, card or bank transfer payment (partial payments are fine) on an
  accepted plan. It issues a simplified tax invoice straight away, split into 0% and 5% parts by the README's
  pro-rata rule, and marks instalments paid, earliest first.
- `GET /clinics/{id}/payments`, `GET /clinics/{id}/invoices`, `GET .../invoices/{invoice_id}` (filter with `?patient_id=`).
  Invoices can't be edited or deleted.
- `POST .../invoices/{invoice_id}/credit-notes`: refund all or part of an invoice with a tax credit note that
  references it. `GET /clinics/{id}/credit-notes`.
- `GET /clinics/{id}/patients/{patient_id}/balance`: what the patient still owes on their plans.

Invoice and credit note numbers (`INV-00001`, `CN-00001`) are taken inside a transaction that locks the clinic row,
so they are sequential with no gaps or duplicates.

Prices are whole fils: AED 5,000.00 is `500000`.
