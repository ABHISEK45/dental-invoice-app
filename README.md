# Dental Invoice App

Treatment plans, payment plans and VAT invoices for dental clinics in the UAE.

Most of a dental clinic's revenue comes from treatments that run over many visits: implants, aligners, braces, crowns and veneers. Patients pay a deposit and then instalments, and clinics often track these in spreadsheets or on WhatsApp, so payments get missed. This app turns a treatment plan into a payment schedule, creates a correct VAT invoice for every payment, and shows the clinic who still owes what.

> Status: version 1 is built and tested, and not live yet. Run it with the steps in `backend/README.md` and `frontend/README.md`.

## Who it is for

Small and mid-size dental clinics in the UAE (1 to 5 dentists), especially orthodontic, implant and cosmetic clinics where patients pay directly and long treatment plans are tracked outside the clinic's main system (or where there is no main system).

## The problem

- Long treatments are paid in parts, and clinics lose track of what is still pending.
- UAE dental treatment is usually zero-rated for VAT, while cosmetic work (whitening, veneers for looks) is standard-rated at 5%. The two have to be invoiced and reported separately, and generic billing tools handle this badly.
- In the UAE, VAT is due when a deposit or instalment is received, not when treatment ends, so every payment needs its own correct VAT split.
- An issued tax invoice can't be edited. Cancellations and refunds need a tax credit note, which many small clinics get wrong.

## Version 1 features

1. **Clinic setup**: name, logo, address, TRN (Tax Registration Number), doctors, and a price list of procedures. The TRN and address are needed before the first payment, because every tax invoice shows them.
2. **Procedure VAT category**: each procedure is marked as zero-rated (0%) or standard-rated (5%). The clinic decides; the app never guesses.
3. **Patients**: name, phone, email and visit history. No clinical notes or X-rays in version 1.
4. **Patient import**: add existing patients from a CSV file, so nothing is typed twice.
5. **Treatment plans**: a list of procedures, a total price, a discount, and stages (for example: consultation, implant placement, crown).
6. **Payment plans**: a deposit plus an instalment schedule created from the treatment plan.
7. **Manual payments**: record cash, card machine or bank transfer payments, including partial payments.
8. **Tax invoices**: every payment creates a tax invoice with the 0% and 5% split worked out automatically (see "VAT on payments" below). Simplified tax invoices by default, since patients are individuals.
9. **Credit notes**: cancellations and refunds create a tax credit note that references the original invoice. Issued invoices are never edited or deleted.
10. **PDF and WhatsApp**: one-click PDF with bilingual English and Arabic headings, and a WhatsApp share link.
11. **Dashboard**: collected today and this month, total pending dues, and overdue patients.
12. **Accountant export**: monthly VAT totals split by 0% and 5%, plus invoices and credit notes, exported to Excel.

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
| Database | PostgreSQL (Supabase or Neon), SQLAlchemy, Alembic |
| Auth | Supabase Auth, with owner, doctor and receptionist roles |
| PDF invoices | WeasyPrint (HTML templates to PDF) |
| Email (later) | Resend |
| Payments (later) | Stripe, Telr or Network International, with webhooks |
| AI (later) | Gemini API with function calling |
| Tests | pytest |
| Hosting | Render (backend, deployed with a Dockerfile), Vercel (frontend) |

The backend runs from a Dockerfile because WeasyPrint needs system libraries (Pango, Cairo) and an Arabic font (`fonts-noto-core`, which includes Noto Sans Arabic). Without the font, Arabic headings show as boxes or broken letters.

## Data model (first draft)

Every table except `clinics` has a `clinic_id`, so one deployment serves many clinics.

- **clinics**: name, logo, address, TRN, currency (AED), invoice prefix, next invoice number, credit note prefix, next credit note number
- **users**: clinic, email, role (owner, doctor, receptionist)
- **procedures**: clinic, name, default price, VAT category (zero_rated or standard)
- **patients**: clinic, name, phone, email
- **treatment_plans**: patient, doctor, status (draft, accepted, in_progress, completed, cancelled), discount, total
- **plan_items**: treatment plan, procedure, tooth number (optional), price, VAT category, stage
- **instalments**: treatment plan, due date, amount, status (due, paid, overdue)
- **payments**: clinic, patient, treatment plan, amount, method (cash, card, bank_transfer), received at
- **invoices**: clinic, patient, payment, invoice number, type (simplified, full), status (draft, issued, credited), issued at, total at 0%, total at 5%, VAT amount, total, PDF path
- **invoice_lines**: invoice, description, amount, VAT rate, VAT amount
- **credit_notes**: clinic, invoice, credit note number, reason, issued at, total at 0%, total at 5%, VAT amount, total, PDF path

## Rules the app must get right

- Money is stored as integers in fils (1 AED = 100 fils), never as floats.
- VAT is calculated per line from the procedure's VAT category, then summed.
- Invoice and credit note numbers are sequential per clinic and never reused. They are given out only when a document is issued, never to drafts, so drafts leave no gaps.
- Numbers are assigned inside a transaction that locks the clinic row (`SELECT ... FOR UPDATE`), and a unique constraint on (clinic, number) stops duplicates if two receptionists issue at the same moment.
- An issued invoice is never edited or deleted. Changes go through a credit note that references it.
- A patient's balance is always total invoices minus total credit notes minus total payments.

## Invoice PDF

- Heading "Tax Invoice / فاتورة ضريبية" (or "Tax Credit Note / إشعار دائن ضريبي").
- Clinic name, address and TRN, invoice number and date.
- Lines with VAT rate, totals at 0% and 5%, VAT amount and grand total, all in AED.
- Field labels in English and Arabic. The app interface stays in English for version 1.

## Validation (running in parallel with the build)

Before going beyond version 1, talk to 10 to 15 UAE clinic managers, owners or receptionists and ask:

1. What do you use today for billing and for tracking instalments (a clinic system, Zoho or Tally, spreadsheets, WhatsApp)?
2. How do you track patients who still owe money on a long treatment, and how often do payments get missed?
3. Would a simple tool that does only this be worth AED 200 to 500 a month to you?

The answers decide which version 1.1 features come first.

## Build order

1. Backend skeleton, database models and migrations
2. Clinic, procedure and patient APIs, and CSV import
3. Treatment plans and instalment schedule
4. Payments, invoices, the pro-rata VAT split and credit notes
5. PDF generation (Dockerfile with Arabic font)
6. Frontend screens
7. Dashboard and accountant export
8. Deploy and test with a demo clinic

## Note on tax rules

VAT categories, invoice requirements and e-invoicing rules change over time. Check them with a UAE tax adviser before using this app for a real clinic.
