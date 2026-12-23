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

PDFs need WeasyPrint's system libraries and the Arabic font. On Ubuntu or Debian:
`sudo apt-get install libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-core`
(on a Mac: `brew install pango` and install Noto Sans Arabic).

## Docker

```bash
docker build -t dental-backend .
docker run -p 8000:8000 -e DATABASE_URL=... dental-backend   # runs migrations, then the API
docker run --rm dental-backend python -m scripts.check_pdf_font  # checks the Arabic font is in PDFs
```

## Changing the database

Edit `app/models.py`, then:

```bash
alembic revision --autogenerate -m "what changed"
alembic upgrade head
```

## Sign-in

Every request needs `Authorization: Bearer <Supabase access token>`. Set `SUPABASE_URL` to the Supabase
project URL; tokens are checked against the project's public signing keys (JWT signing keys, the default for
new Supabase projects), plus issuer, audience and expiry. Each `/clinics/{id}/...` request also checks that
the signed-in person is active staff at that clinic, and owner-only actions check the role.
In Supabase, keep "Confirm email" switched on, so nobody can sign up with someone else's email.

## Going live

- `DATABASE_URL`: use Supabase's **pooler** address (its direct address is IPv6 only, which Render can't reach).
  `postgres://` and `postgresql://` addresses both work. Each server opens 10 connections at most.
- `SHARE_SECRET`: at least 32 random characters, or the backend refuses to start.
- `PUBLIC_API_URL` and `CORS_ORIGINS`: the real addresses of the backend and the app.
- `frontend/vercel.json` only lets the app talk to `*.supabase.co` and `*.onrender.com`. If the backend gets its
  own domain, add it to `connect-src` there.
- Every new table needs `ENABLE ROW LEVEL SECURITY` in its migration, so Supabase's Data API can never serve it.

## API so far

Open http://localhost:8000/docs for the full list.

- `GET /me`: the clinics the signed-in person works at, with their role

- `POST /clinics`, `GET/PATCH /clinics/{id}`: clinic setup (name, address, TRN, logo, invoice prefixes)
- `GET/POST /clinics/{id}/users`, `PATCH .../users/{user_id}`: doctors and staff (owner, doctor, receptionist);
  switch someone's access off with `active: false`
- `GET/POST /clinics/{id}/procedures`, `GET/PATCH .../{procedure_id}`: price list, each marked `zero_rated` or `standard`
- `GET/POST /clinics/{id}/patients` (search with `?q=`), `GET/PATCH .../{patient_id}`
- `POST /clinics/{id}/patients/import`: CSV upload with a `name` column and optional `phone` and `email`.
  20,000 rows at a time at most. Rows whose phone or email is already on file are skipped; bad rows are listed and the rest are imported.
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
  Invoices can't be edited or deleted, and keep the clinic's and patient's details as they were when issued.
  Lists return up to 500 records; use `?limit=`, `?offset=` and (invoices, credit notes) `?newest_first=true` for pages.
- Payments and refunds take an optional `request_key`: sending the same key again returns the first result
  instead of recording it twice.
- `POST .../invoices/{invoice_id}/credit-notes`: refund all or part of an invoice with a tax credit note that
  references it. `GET /clinics/{id}/credit-notes`.
- `GET /clinics/{id}/patients/{patient_id}/balance`: what the patient still owes on their plans.
- `GET .../invoices/{invoice_id}/pdf` and `GET .../credit-notes/{credit_note_id}/pdf`: the PDF, with English and
  Arabic headings.
- `GET /clinics/{id}/dashboard`: collected today and this month (after refunds), what is still owed on open plans,
  and overdue patients (money due before today that isn't paid yet), oldest first.
- `GET /clinics/{id}/exports/accountant?month=2027-01`: Excel file with the month's VAT summary (0% and 5% supplies,
  VAT, invoices minus credit notes), every invoice and every credit note.
- `PUT/DELETE/GET /clinics/{id}/logo`: the clinic logo (PNG or JPEG, up to 500 KB, owner only), shown on PDFs.
- `POST /clinics/{id}/invoices/{invoice_id}/share` (or `credit-notes`): a 30-day link to the PDF and a
  `wa.me` WhatsApp link with the message ready for the patient's number. `GET /shared/{kind}/{token}` serves the
  PDF without sign-in; the link is signed with `SHARE_SECRET`, so it can't be changed to open another document.
  Set `PUBLIC_API_URL` to the backend's public address so links point to the right place.

Invoice and credit note numbers (`INV-00001`, `CN-00001`) are taken inside a transaction that locks the clinic row,
so they are sequential with no gaps or duplicates.

Prices are whole fils: AED 5,000.00 is `500000`.
