# Frontend

React, Vite and Tailwind CSS. Installable on phones as a PWA.

## Run locally

Start the backend first (see `backend/README.md`), then:

```bash
cd frontend
npm install
npm run dev     # http://localhost:5173, /api is passed to the backend on port 8000
npm test        # money formatting tests
npm run build   # production build in dist/
```

On first open, create the clinic. Until sign-in is added, the clinic number is kept in the browser;
to open the same clinic on another device, enter the number shown on the Clinic screen.

## Screens

- **Clinic**: name, address, TRN, invoice prefixes, doctors and staff
- **Price list**: procedures with their price and 0% or 5% VAT
- **Patients**: search, add, CSV import; each patient shows plans, what they still owe, invoices and credit notes
- **Treatment plan**: procedures with tooth and stage, discount, payment schedule, recording payments
  (each issues an invoice), PDFs, and refunds with credit notes
- **Invoices**: every invoice and credit note, with PDFs

## Deploying

Set `VITE_API_URL` to the backend's address when building (Vercel: Project settings > Environment variables),
and add the frontend's address to the backend's `CORS_ORIGINS`.
