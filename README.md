# Dental Invoice App

Treatment plans, payment plans and VAT invoices for dental clinics in the UAE.

Most of a dental clinic's revenue comes from treatments that run over many visits: implants, aligners, braces, crowns and veneers. Patients pay a deposit and then instalments, and clinics often track these in spreadsheets or on WhatsApp, so payments get missed. This app turns a treatment plan into a payment schedule, creates a correct VAT invoice for every payment, and reminds patients when money is due.

> Status: planning. Version 1 is not built yet.

## Who it is for

Small and mid-size dental clinics in the UAE (1 to 5 dentists), especially clinics with a lot of cosmetic, orthodontic and implant work that patients pay for directly.

## The problem

- Long treatments are paid in parts, and clinics lose track of what is still pending.
- UAE dental treatment is usually zero-rated for VAT, while cosmetic work (whitening, veneers for looks) is standard-rated at 5%. The two have to be invoiced and reported separately, and generic billing tools handle this badly.
- Chasing payments by hand on WhatsApp takes staff time.

## Version 1 features

1. **Clinic setup**: name, logo, address, TRN (Tax Registration Number), doctors, and a price list of procedures.
2. **Procedure VAT category**: each procedure is marked as zero-rated (0%) or standard-rated (5%). The clinic decides; the app never guesses.
3. **Patients**: name, phone, email, nationality and visit history. No clinical notes or X-rays in version 1.
4. **Treatment plans**: a list of procedures, a total price, a discount, and stages (for example: consultation, implant placement, crown).
5. **Payment plans**: a deposit plus an instalment schedule created from the treatment plan.
6. **Invoices and receipts**: one click to create a PDF invoice with correct numbering, the TRN, and VAT shown per line.
7. **Payments**: cash, card or payment link; partial payments; balance due per patient.
8. **Payment links**: a card payment link for each due instalment. The invoice is marked paid automatically when the payment comes in.
9. **Reminders**: WhatsApp share links and email reminders before an instalment is due.
10. **Dashboard**: collected today and this month, total pending dues, and overdue patients.
11. **VAT report**: monthly totals split by 0% and 5%, exportable to Excel for the clinic's accountant.

## Later

- AI assistant: the dentist types notes like "implant 36, crown in 3 months, AED 9,000, 3,000 paid" and the app drafts the treatment plan, payment plan and quote.
- Automated WhatsApp reminders through the WhatsApp Business API.
- UAE e-invoicing through an Accredited Service Provider's API (for invoices to insurers and companies).
- Arabic and right-to-left layout.
- Multi-branch clinics.
- Saudi Arabia, through a ZATCA (Fatoora) certified e-invoicing provider.

## Out of scope for now

Full medical records, X-ray imaging, insurance claims and appointment calendars. These bring health-data rules and are already covered by large clinic management systems.

## Tech stack

| Part | Choice |
|---|---|
| Frontend | React, Vite, Tailwind CSS (PWA, works on phones) |
| Backend | FastAPI (Python), Pydantic |
| Database | PostgreSQL (Supabase or Neon), SQLAlchemy, Alembic |
| Auth | Supabase Auth, with owner, doctor and receptionist roles |
| PDF invoices | WeasyPrint (HTML templates to PDF) |
| Payments | Stripe or a UAE gateway (Telr or Network International), with webhooks |
| Email | Resend |
| AI (later) | Gemini API with function calling |
| Tests | pytest |
| Hosting | Render (backend), Vercel (frontend) |

## Data model (first draft)

Every table except `clinics` has a `clinic_id`, so one deployment serves many clinics.

- **clinics**: name, logo, address, TRN, currency (AED), invoice prefix, next invoice number
- **users**: clinic, email, role (owner, doctor, receptionist)
- **procedures**: clinic, name, default price, VAT category (zero_rated or standard)
- **patients**: clinic, name, phone, email, nationality
- **treatment_plans**: patient, doctor, status (draft, accepted, in_progress, completed, cancelled), discount, total
- **plan_items**: treatment plan, procedure, tooth number (optional), price, VAT category, stage
- **instalments**: treatment plan, due date, amount, status (due, paid, overdue)
- **invoices**: clinic, patient, invoice number, date, subtotal per VAT category, VAT amount, total, PDF path
- **invoice_lines**: invoice, description, amount, VAT rate, VAT amount
- **payments**: invoice, amount, method (cash, card, link), paid at, gateway reference

## Rules the app must get right

- Invoice numbers are sequential per clinic and never reused.
- VAT is calculated per line from the procedure's VAT category, then summed.
- Money is stored as integers in fils (1 AED = 100 fils), never as floats.
- A patient's balance is always total of invoices minus total of payments.

## Build order

1. Backend skeleton, database models and migrations
2. Clinic, procedure and patient APIs
3. Treatment plans and instalment schedule
4. Invoices, VAT calculation and PDF generation
5. Payments and payment-link webhooks
6. Frontend screens
7. Reminders and the VAT report
8. Deploy and test with a demo clinic

## Note on tax rules

VAT categories, invoice requirements and e-invoicing rules change over time. Check them with a UAE tax adviser before using this app for a real clinic.
