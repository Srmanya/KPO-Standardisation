# Contetra KPO

A Frappe app that standardises KPO delivery across clients, whatever accounting system each client runs. Junior accountants prepare work in one standard format. A rules engine checks it. A Project Owner approves it. The approved entries leave as an import file in whatever layout the client's ERP expects.

Version 1 runs on rules only. The AI agent layer is built in but switched off (see "AI layer").

## KPO Workbench (the screen your team uses)

Open **`/kpo`** on the site (for example `https://contetra-managed-services.m.frappe.cloud/kpo`). The Frappe desk is only for admin setup.

| Screen | For | What it does |
|---|---|---|
| My Queue | Maker | Personal work list sorted by SLA, with counts for to do, with errors, returned, past SLA and waiting. Search, bulk submit, bulk upload, `N` for a new packet |
| Packet | Maker | Source document on the left, entry on the right. Checks show next to the field that failed. Party and ledger search as you type, create a party inline. `Ctrl+S` save and check, `Ctrl+Enter` submit and go to the next one |
| Review | Checker | Waiting items on the left, summary and accounting entry on the right. `J`/`K` move, `A` approve, `R` return with a reason, bulk approve |
| Reconciliations | Both | Bank: drop the statement and bank book, Match, and see the BRS and open items. GST: drop the 2B, Reconcile, filter by result, download Excel |
| Exports | Maker | Approved work grouped by client and type, one click to generate the ERP file, history with mark uploaded |
| Export Templates | Project Owner | Drag and drop designer for each ERP import format, with preview |
| Overview | Lead | SLA, first time right, turnaround, by client, by person, ageing |

The frontend source is in `frontend/` (Vue 3 + Vite). The built bundle is committed in `contetra_kpo/public/kpo`, so Frappe Cloud needs no extra build step. After changing the frontend, run `cd frontend && npm install && npx vite build` and commit the output.

## Roles

| Role | Who | Can do |
|---|---|---|
| Junior Accountant | Maker | Create packets, bulk upload, run reconciliations, raise party/ledger masters, generate export files, submit for review |
| Project Owner | Checker | Everything a maker can, plus approve, return, override an Error with a note, edit export templates |
| Vertical Head | Lead | Sees every client, reopens approved packets, cancels export batches, controls AI settings |

Each person sees only the clients they are assigned to (Project Owner field, or the Team table on the client). Vertical Head and System Manager see every client. Nobody can approve their own work.

## The work objects

**Client playbook** (set up once per client)
- KPO Client: ERP, GSTIN, team, SLA days, control ledgers (GST, TDS, round off), tolerance, period lock.
- KPO Ledger: the client's chart of accounts (import via Data Import from the ERP export).
- KPO Party: suppliers, customers and employees with GSTIN, PAN, party ledger, default expense ledger, TDS section, MSME flag.
- KPO Coding Rule: party or keyword to ledger. Created by hand, and **learned automatically** after a party plus ledger pair has been approved N times (client setting, default 3).
- KPO TDS Section: section, rates and thresholds. These are master data seeded with defaults. **Verify them against the Income Tax Act in force before go live.**

**Daily work**
- KPO Packet: one standard document. Types: Purchase Invoice, Sales Invoice, Debit Note, Credit Note, Expense Claim, Payroll JV, Journal.
- KPO Bulk Upload: an Excel or CSV in the standard format. Download it from the form. Rows with the same party and document number become one packet.
- KPO Bank Reconciliation: upload the bank statement and the bank book downloaded from the ERP. Matching runs in 3 passes: reference plus amount, then amount within a date window, then a wider window as Probable. It produces the BRS and can turn bank only items (charges, interest) into Journal packets coded by keyword rules.
- KPO GST Reconciliation: GSTR 2B (portal JSON, or Excel/CSV) against approved purchase packets or an uploaded purchase register. Results are Matched, Mismatch, Probable Match (invoice number typed differently), Missing in 2B, or Missing in Books.

**Export**
- KPO Export Template: an ordered list of standard fields mapped to the client ERP's column names. Edit it in the **Template Designer** (drag and drop).
- KPO Export Batch: picks every Approved packet in a date range, writes the xlsx or csv, and marks those packets Exported so they can never go out twice. Mark the batch "Uploaded to ERP" with the ERP reference once the file is in.

**Control**
- KPO Control Tower page: open work, overdue against SLA, exceptions, items awaiting review, first time right %, SLA met %, turnaround, plus breakdowns by client, by person, by process and by age.

## Packet lifecycle

```
Draft → (save runs checks) → Exceptions or Checked
Checked → Submit for Review (maker) → Ready for Review   [locked]
Ready for Review → Approve (checker, not the maker) → Approved → Export Batch → Exported
Ready for Review → Return to Maker (with reason) → Returned → edit → checks rerun
```

## Rules engine checks (no AI)

- Required fields; party belongs to the client
- Duplicate document (same party and normalised number in the same financial year, so `SGP/0101` equals `SGP-101`); duplicate file (SHA256 hash)
- GSTIN format and checksum; GSTIN against the party master
- Tax type: IGST for interstate, CGST + SGST for intrastate (from the supplier state and place of supply)
- CGST equals SGST; tax arithmetic per line; non standard GST rate warning
- Printed total against computed total, within tolerance; small differences go to round off
- Posting date in a locked period, or in the future; old document warning
- TDS: section from the party, rate from the PAN type (20% when there's no PAN), single and annual thresholds using the year to date from approved packets
- Ledger coding: party plus keyword rule, then party rule, then keyword rule, then party default. Anything still uncoded is an Error.
- Journal built automatically and checked for balance. MSME payment due date info. Reverse charge handling.

An Error blocks submission. A Project Owner can override an Error with a note, and the override is kept across reruns and visible in the audit trail.

## Export templates and the designer

Open **Template Designer** from the workspace, or from any template using "Open Template Designer".

- Pick "One Row Per": Document, Item or Journal Line. The left panel shows the standard fields available at that level.
- Drag fields onto the right panel in the order the ERP import wants, and rename each header to the ERP's column name.
- Use **Fixed Value** for constants (for example Voucher Type = Purchase), and **Blank Column** for columns the ERP needs but you leave empty.
- Per column transforms: Uppercase, Absolute Value, Negate. Set the date format and xlsx or csv per template.
- **Preview** shows the file using the latest packets.

Starter templates are included for Tally Prime (Journal, Purchase), Zoho Books (Bills), ERPNext (Journal Entry), Business Central (General Journal), plus a Contetra standard register. They're starting points: match them to each client's actual import format in the designer, and save a client specific copy.

## AI layer (off by default)

KPO AI Settings: enable switch, API key, model names, price per million tokens (enter these from the provider's current price list), monthly cap in ₹ (default ₹1,000), and an alert % for the Vertical Head.

Guard rails:
- Every call goes through one function. It refuses when AI is off or the month's spend has reached the cap.
- Token counts and ₹ cost are logged per client, per packet and per agent in KPO Token Ledger.
- Only locally extracted PDF text is sent, never the image. Packets that already have lines are never sent. The playbook prompt is cached.
- Rules and learned coding run first, so the AI only sees what they could not settle.

Agent included now: document extraction (fills an empty packet from its PDF). It appears as "AI: Read Document" on the packet once AI is enabled.

## Deploy on Frappe Cloud

1. Bench Groups → New Bench Group → Frappe Framework **version 15**, region **Mumbai**.
2. In the bench group, open Apps → Add App → GitHub. Authorise Frappe Cloud for `Srmanya/KPO-Standardisation`, branch `main`.
3. Deploy the bench group.
4. Sites → New Site on this bench group → select the **contetra_kpo** app → create.
5. Log in as Administrator and create users. Give each user one role: Junior Accountant, Project Owner or Vertical Head.
6. Optional demo data (fictional clients ACME and BLUE, users `ja1@`, `ja2@`, `po1@`, `vh@contetra.test`, password `Demo@12345`): from the site's console, run `from contetra_kpo.kpo.demo import create_demo; create_demo()`. Don't run this on the live site once real clients are loaded.

## Onboarding a real client

1. Create the KPO Client: ERP, GSTIN, Project Owner, Vertical Head, team, SLA days.
2. Import the chart of accounts into KPO Ledger (Data Import, from the ERP's ledger export).
3. Set the control ledgers on the client (GST input and output, TDS payable, round off, employee payable).
4. Import parties into KPO Party (supplier and customer export from the ERP, with GSTIN, PAN, party ledger, default ledger, TDS section).
5. Copy the closest starter template in the designer, then match it to the client's import format.
6. Set "Books Locked Till" whenever the client closes a period.

## Tests

```
bench --site <site> execute contetra_kpo.kpo.demo.create_demo
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --module contetra_kpo.kpo.tests.test_kpo
```

## Not in version 1 (planned)

- Direct ERP connectors (version 1 uses download and upload)
- Microsoft 365 mailbox and OneDrive intake (needs an Azure app registration with admin consent)
- OCR for scanned invoices; AI coding suggestions and query drafting agents
- Client portal for queries and approvals
