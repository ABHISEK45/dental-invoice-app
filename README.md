# Dental Invoice App

Treatment plans, payment plans and VAT invoices for dental clinics in the UAE.

Most of a dental clinic's revenue comes from treatments that run over many visits: implants, aligners, braces, crowns and veneers. Patients pay a deposit and then instalments, and clinics often track these in spreadsheets or on WhatsApp, so payments get missed. This app turns a treatment plan into a payment schedule, creates a correct VAT invoice for every payment, and shows the clinic who still owes what.

> Status: version 1 is built, tested and live for testing with made-up data. It is not ready for real clinics yet (see "Before real clinics join").

## Live app

| Part | Address | Host |
|---|---|---|
| App (what clinics open) | https://dental-invoice-app.vercel.app | Vercel, free plan |
| API | https://dental-invoice-api.onrender.com (`/health` to check it) | Render, free plan, Singapore |
| Database and sign-in | Supabase project `flqapivvsokqwemjimjh` | Supabase, free plan, Mumbai |

- A merge to `main` deploys both parts on its own. The API runs any new database migrations when it starts.
- Render's free plan sleeps after 15 minutes without use, so the first request after a quiet spell can take about a minute.
- The app installs on a phone like an app (PWA). Right after a deploy, the first load can still show the old version; one refresh fixes it.
- One platform serves every clinic. Each clinic signs up, sets itself up and adds its own staff, and the plan is a monthly fee per clinic.

## How to run it

- On your computer: the steps are in `backend/README.md` (API, database, tests) and `frontend/README.md` (the app).
- Deploying: `render.yaml` sets up the API on Render (as a Blueprint). The database address is in `render.yaml` without its password; the password goes in Render's `DB_PASSWORD` setting, typed in Render and never put in the repo. The app is a Vercel project with `frontend` as its root, using `frontend/.env.production`.
- Supabase settings: email sign-in with "Confirm email" on, the Site URL and redirect URL set to the live app, and the Data API off (the app only uses Supabase for sign-in and the database).

## Who it is for

Small and mid-size dental clinics in the UAE (1 to 5 dentists), especially orthodontic, implant and cosmetic clinics where patients pay directly and long treatment plans are tracked outside the clinic's main system (or where there is no main system).

## The problem

- Long treatments are paid in parts, and clinics lose track of what is still pending.
- UAE dental treatment is usually zero-rated for VAT, while cosmetic work (whitening, veneers for looks) is standard-rated at 5%. The two have to be invoiced and reported separately, and generic billing tools handle this badly.
- In the UAE, VAT is due when a deposit or instalment is received, not when treatment ends, so every payment needs its own correct VAT split.
- An issued tax invoice can't be edited. Cancellations and refunds need a tax credit note, which many small clinics get wrong.

## Version 1 features

1. **Clinic setup**: name, logo, address, phone, email, TRN (Tax Registration Number), doctors, and a price list of procedures. A short getting-started card on the dashboard walks a new clinic through it. The TRN and address are needed before the first payment, because every tax invoice shows them.
2. **Procedure VAT category**: each procedure is marked as zero-rated (0%) or standard-rated (5%). The clinic decides; the app never guesses.
3. **Patients**: name, phone, email and visit history. No clinical notes or X-rays in version 1.
4. **Patient import**: add existing patients from a CSV file, so nothing is typed twice.
5. **Treatment plans**: a list of procedures, a total price, a discount, and stages (for example: consultation, implant placement, crown).
6. **Payment plans**: a deposit plus an instalment schedule created from the treatment plan.
7. **Manual payments**: record cash, card machine or bank transfer payments, including partial payments.
8. **Tax invoices**: every payment creates a tax invoice with the 0% and 5% split worked out automatically (see "VAT on payments" below). Simplified tax invoices by default, since patients are individuals.
9. **Credit notes**: cancellations and refunds create a tax credit note that references the original invoice. Issued invoices are never edited or deleted.
10. **PDF and WhatsApp**: one-click PDF with bilingual English and Arabic headings, and a WhatsApp share link. The link opens a signed copy of the PDF that works for 30 days, without signing in.
11. **Dashboard**: collected today and this month, total pending dues, and overdue patients.
12. **Accountant export**: monthly VAT totals split by 0% and 5%, plus invoices and credit notes, exported to Excel.
13. **Sign-in and roles**: email and password sign-in. The owner adds staff by email as owner, doctor or receptionist. Only owners can change clinic details, staff, the price list, refunds and the export. Everyone sets their own name, which shows on plans as the doctor. One person can work at more than one clinic.

## Version 1.1 and later

- Card payment links through the clinic's own payment gateway (Stripe, Telr or Network International), marked paid automatically by webhook.
- Automatic reminders before an instalment is due (email, then the WhatsApp Business API).
- Full tax invoices (customer name, address and TRN) for corporate clients and insurers.
- Export in Zoho Books import format.
- Instalments linked to treatment stages, as an option alongside the pro-rata rule.
- AI assistant: the dentist types notes like "implant 36, crown in 3 months, AED 9,000, 3,000 paid" and the app drafts the treatment plan, payment plan and quote.
- UAE e-invoicing through an Accredited Service Provider's API (for invoices to insurers and companies).
- Arabic app interface and right-to-left layout.
- Multi-branch clinics.
- Saudi Arabia, through a ZATCA (Fatoora) certified e-invoicing provider.

## Out of scope for now

Full medical records, X-ray imaging, insurance claims and appointment calendars. These bring health-data rules and are already covered by large clinic management systems.

## VAT on payments (pro-rata rule)

Each payment is split across the treatment plan's items in proportion to their VAT-inclusive value.

Example plan:

| Item | Price | VAT | Total |
|---|---|---|---|
| Implant (0%) | AED 5,000.00 | AED 0.00 | AED 5,000.00 |
| Whitening (5%) | AED 1,000.00 | AED 50.00 | AED 1,050.00 |
| **Plan total** | | | **AED 6,050.00** |

A deposit of AED 2,000.00 is split as:

- 0% part: 2,000 × 5,000 / 6,050 = **AED 1,652.89**
- 5% part: 2,000 − 1,652.89 = **AED 347.11**, of which VAT is 347.11 × 5 / 105 = **AED 16.53**

Rounding rules (all amounts are whole fils):

- Calculate one part with rounding, and get the other part by subtraction, so the parts always add up to the payment exactly.
- The last instalment of a plan is always the remaining balance, never a fresh percentage, so the patient's balance ends at exactly zero.
- The VAT on the plan's last payment is the plan's total VAT minus the VAT already charged, so total VAT matches the plan to the fils.

> This rule must be confirmed by a UAE accountant before the app is used by a real clinic.

## Tech stack

| Part | Choice |
|---|---|
| Frontend | React, Vite, Tailwind CSS (PWA, works on phones) |
| Backend | FastAPI (Python), Pydantic |
| Database | PostgreSQL on Supabase (through its connection pooler), SQLAlchemy, Alembic |
| Auth | Supabase Auth, with owner, doctor and receptionist roles |
| PDF invoices | WeasyPrint (HTML templates to PDF) |
| Email (later) | Resend |
| Payments (later) | Stripe, Telr or Network International, with webhooks |
| AI (later) | Gemini API with function calling |
| Tests | pytest (backend), vitest (frontend), Playwright browser runs, GitHub Actions on every PR |
| Hosting | Render (backend, deployed with a Dockerfile), Vercel (frontend), Supabase (database and sign-in) |

The backend runs from a Dockerfile because WeasyPrint needs system libraries (Pango, Cairo) and an Arabic font (`fonts-noto-core`, which includes Noto Sans Arabic). Without the font, Arabic headings show as boxes or broken letters.

## Data model

Every table except `clinics` has a `clinic_id`, so one deployment serves many clinics.

- **clinics**: name, logo, address, phone, email, TRN, currency (AED), invoice prefix, next invoice number, credit note prefix, next credit note number
- **users**: clinic, email, name, role (owner, doctor, receptionist), active (staff who leave are switched off, not deleted)
- **procedures**: clinic, name, default price, VAT category (zero_rated or standard)
- **patients**: clinic, name, phone, email
- **treatment_plans**: patient, doctor, status (draft, accepted, in_progress, completed, cancelled), discount, total
- **plan_items**: treatment plan, procedure, tooth number (optional), price, VAT category, stage
- **instalments**: treatment plan, due date, amount, status (due, paid, overdue)
- **payments**: clinic, patient, treatment plan, amount, method (cash, card, bank_transfer), received at, recorded by
- **invoices**: clinic, patient, payment, invoice number, type (simplified, full), status (draft, issued, credited), issued at, total at 0%, total at 5%, VAT amount, total, and the clinic's and patient's details as they were when issued
- **invoice_lines**: invoice, description, amount, VAT rate, VAT amount
- **credit_notes**: clinic, invoice, credit note number, reason, issued at, total at 0%, total at 5%, VAT amount, total, and the details as they were when issued

PDFs are made when someone opens them, not stored. Every table has row level security switched on, so Supabase's Data API can never serve it.

## Rules the app must get right

- Money is stored as integers in fils (1 AED = 100 fils), never as floats.
- VAT is calculated per line from the procedure's VAT category, then summed.
- Invoice and credit note numbers are sequential per clinic and never reused. They are given out only when a document is issued, never to drafts, so drafts leave no gaps.
- Numbers are assigned inside a transaction that locks the clinic row (`SELECT ... FOR UPDATE`), and a unique constraint on (clinic, number) stops duplicates if two receptionists issue at the same moment.
- An issued invoice is never edited or deleted. Changes go through a credit note that references it.
- A patient's balance is always total invoices minus total credit notes minus total payments.

## Invoice PDF

- Heading "Tax Invoice / فاتورة ضريبية" (or "Tax Credit Note / إشعار دائن ضريبي").
- Clinic logo, name, address, phone, email and TRN, invoice number and date.
- Lines with VAT rate, totals at 0% and 5%, VAT amount and grand total, all in AED.
- Field labels in English and Arabic. The app interface stays in English for version 1.

## Validation (running in parallel with the build)

Before going beyond version 1, talk to 10 to 15 UAE clinic managers, owners or receptionists and ask:

1. What do you use today for billing and for tracking instalments (a clinic system, Zoho or Tally, spreadsheets, WhatsApp)?
2. How do you track patients who still owe money on a long treatment, and how often do payments get missed?
3. Would a simple tool that does only this be worth AED 200 to 500 a month to you?

The answers decide which version 1.1 features come first.

## Build order (all done)

1. Backend skeleton, database models and migrations (PR 2)
2. Clinic, procedure and patient APIs, and CSV import (PR 3)
3. Treatment plans and instalment schedule (PR 4)
4. Payments, invoices, the pro-rata VAT split and credit notes (PR 5)
5. PDF generation (Dockerfile with Arabic font) (PR 6)
6. Frontend screens (PR 7)
7. Dashboard and accountant export (PR 8)
8. Sign-in, staff roles, logo and WhatsApp links (PRs 9 and 10)
9. Edge-case tests, business rule gaps, and a security and reliability review (PRs 11 to 13)
10. Deploy to Render, Vercel and Supabase, and test with a demo clinic (PRs 14 to 17)
11. Fixes from checking the live app, tested again in full (PR 18)

## Before real clinics join

The live app holds made-up data only. Before a real clinic uses it:

- Move the database and API to a UAE region, since UAE law expects health data to stay in the UAE (the Supabase project is in Mumbai and the API in Singapore).
- Get a UAE accountant to confirm the pro-rata VAT rule and the invoice layout.
- Add privacy and terms pages.
- Move off the free plans, so the API doesn't sleep and the database has backups.
- Bill clinics by hand at first; add subscription payments later.

## Note on tax rules

VAT categories, invoice requirements and e-invoicing rules change over time. Check them with a UAE tax adviser before using this app for a real clinic.
