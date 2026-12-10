# Contetra KPO

A Frappe app that standardises KPO delivery across clients, whatever accounting system each client runs. One admin allocates people to clients. Each client is set up once by its project lead (chart of accounts, dimensions, parties, POs). Junior accountants then work from a per client inbox, a rules engine checks every entry so the client never sees a basic accounting error, a Project Owner approves, and approved entries leave as an import file in the layout the client's ERP expects. The project lead closes each month from a checklist and reporting pack.

## Two things on the site: the Workbench and the framework

| | Who uses it | Where |
|---|---|---|
| **KPO Workbench** | Everyone in delivery: Junior Accountants, Project Owners, Vertical Heads, KPO Admin | `/kpo` on the site. Non admin users who open `/app` are sent here automatically |
| Frappe desk (the framework) | System Manager only, for users, backups and settings | `/app` |

## Who sees what

| Role | Menu |
|---|---|
| Junior Accountant | My work (new documents, to do, needs fixing, with checker, done), Reconciliations, Payments |
| Project Owner | My work, Review, Reconciliations, Payments, Exports, Month close, Clients, Export Templates |
| Vertical Head | Overview, Review, Payments, Exports, Month close, Clients, Export Templates, Resources |
| KPO Admin | Overview, Clients, Resources |

Each person can click their name in the sidebar to see what their role does. Testers: Clients → Load demo data creates `ja1@`, `ja2@`, `po1@`, `vh@` and `admin@contetra.test` (password `Demo@12345`).

## The workbench rule: the ERP is the master

The Workbench controls the work; the client ERP holds the books. Anything copied from the ERP is a dated, read only snapshot that is refreshed by uploading it again:

| Snapshot | Loaded in | Rule |
|---|---|---|
| Supplier and customer list (with GSTIN, bank details, MSME, credit days) | Client setup | Re upload refreshes existing parties; the ERP's spelling wins. A bank detail change clears its verification. The upload lists parties with no GSTIN so they can be fixed in the ERP |
| PO and GRN register | Client setup | Entries warn when it is more than 7 days old |
| Open payables | Payments | A payment batch is blocked when it is older than the client's limit (2 days by default) |

**A party not in the ERP.** The Workbench never creates parties on its own. GSTIN is the key (exact name only for parties without one). An invoice from a supplier not in the list gets one error with the details to create it (name, GSTIN, PAN, state). The maker creates it in the ERP and clicks Created in ERP; the next list upload confirms it, or flags it and blocks its entries if it is not there.

Never built here: general ledger, trial balance from our own entries, invoicing, inventory, fixed assets, AR or AP as the source of truth.

## Payments (P2P back end)

Shown only for clients whose ERP has no payment run of its own (Tally Prime, Other). ERPNext, Business Central, SAP, NetSuite and Zoho Books clients pay from the ERP.

1. Upload the bill wise payables report from the ERP. The Payments screen shows ageing, overdue, MSME bills past their limit and advances to adjust.
2. New payment batch: MSME bills past their limit first, then oldest due. Bills on hold are left out.
3. Checks before review: open payables fresh, supplier in the ERP, bank details present, IFSC valid, bank details verified by a Project Owner (any change clears it), not over outstanding, bill not already in another batch, same amount paid recently, open advances, not in GSTR 2B, RTGS minimum, bank balance.
4. Project Owner approves (not the preparer). The bank file is written from a Bank Payment export template; match its columns to the client's bank.
5. Upload to the bank; the client approves in the bank portal. Record the result from the bank's status file or mark all paid. Paid bills become Payment entries for the ERP export; failed ones go back to open payables.

Vendor statement reconciliation is built in the engine but not shown in the Workbench yet.

## KPO Workbench screens

| Screen | For | What it does |
|---|---|---|
| Inbox | Maker | Documents dropped for a client (PDF, images, zip). Picked up every 5 minutes. Duplicates caught by file fingerprint. With AI on, Claude reads each one and fills the entry; with AI off, the entry is created with the document attached for keying |
| My Queue | Maker | Work list by SLA: to do, with errors, returned, past SLA, waiting |
| Entry | Maker | Document left, entry right. Checks next to the failing field. Dimension columns (cost centre etc.) per line when the client uses them. PO number, quantity and rate when the client has PO and GRN matching |
| Review | Checker | `J`/`K` move, `A` approve, `R` return with a reason, bulk approve |
| Reconciliations | Both | Bank (BRS) and GSTR 2B |
| Exports | Maker | One click ERP file per client and type, mark uploaded |
| Month close | Project lead | Gross profit pack (P&L to Gross profit, GP by dimension, balance sheet) from the client's trial balance, plus a system checked closure checklist. Sign off locks the period |
| Overview | Lead | SLA, first time right, turnaround, by client and person |
| Export Templates | Project Owner | Drag and drop designer per ERP import format |
| Clients | Project lead | Client list and the one time setup |
| Resources | KPO Admin | Allocation matrix: people by client, role on the project (Maker, Checker, Lead) and allocation %. Flags over allocation and clients without a lead. Add person, create client |

The frontend source is in `frontend/` (Vue 3 + Vite). The built bundle is committed in `contetra_kpo/public/kpo`, so Frappe Cloud needs no build step. After changing the frontend run `cd frontend && npm install && npx vite build` and commit the output.

## Roles

| Role | Who | Can do |
|---|---|---|
| KPO Admin | Delivery admin | Sees every client, allocates people, creates clients and users |
| Vertical Head | Lead | Sees every client, reopens approved entries, changes a client after it goes live, AI settings |
| Project Owner | Checker and project lead | Runs the client setup, approves, returns, overrides an Error with a note, month close sign off |
| Junior Accountant | Maker | Inbox, entries, reconciliations, export files |

People see only the clients they are allocated to. Nobody approves their own work.

## One time client setup (project lead)

Open **Clients → Open setup**. Seven steps, each ticked when done:

1. **Client details**: ERP, GSTIN, inbox alias (stored for email intake later), tolerance, SLA days.
2. **Chart of accounts**: drop the ledger list or trial balance from the ERP (xlsx or csv: ledger, parent group, balance). Each ledger is mapped to a Contetra reporting head by rules on the name and parent group (Tally, ERPNext and Zoho group names are known). With AI on, Claude suggests heads for the ledgers the rules can't place. Review the unmapped ones, then save.
3. **Control ledgers**: GST input and output, TDS payable, round off, proposed from the chart.
4. **Dimensions**: cost centre, profit centre, branch, project. Values, and whether each is mandatory on expense or income lines.
5. **Suppliers and customers**: import from the ERP export.
6. **PO and GRN**: upload open PO lines with received quantity from the client ERP.
7. **Modules**: detected, never switched on. Purchase, sales, notes, payroll, bank, GST, TDS, PO matching appear from the chart, the GSTIN and the data.

**Complete setup** makes the client Live. After that only a Vertical Head or KPO Admin can change it.

## Quality checks (the client never sees a basic error)

Errors block submission; warnings need a look. On every entry:

- Required fields, party belongs to client, party ledger is a payable or receivable
- Ledger exists, is active, is not suspense, and suits the document (purchase to expense or asset, sales to income)
- Duplicate document (normalised number, same year) and duplicate file
- GSTIN format and checksum, PAN matches GSTIN, IGST vs CGST plus SGST by place of supply, CGST equals SGST, line tax arithmetic, non standard rate, HSN missing, blocked ITC under 17(5), likely reverse charge, GST posted through a journal
- Negative or zero lines, printed total vs computed, round off
- Posting date locked, future or before document date
- TDS section, rate by PAN, single and annual thresholds
- Journal balance and both sides present
- Dimensions: value valid, mandatory dimension filled
- **PO, GRN and invoice match** (when the client has POs): PO exists and belongs to the supplier, line matched by item or description, invoiced quantity within received (GRN) quantity, rate within tolerance of PO rate, PO value not exceeded. Approved quantities are recorded so the next invoice is checked against what remains.

- **Restricted ledgers:** capital, loans, provisions, related party, intercompany, suspense and write off ledgers are flagged at chart setup (by head and name; the project lead can change any flag, and a hand set flag survives re upload). Only a Project Owner can post to them; a maker's entry gets an error that a Project Owner overrides with the reason.
- **No control accounts in manual journals:** creditors, debtors, bank, GST and TDS ledgers move only through invoices, notes, payments and reconciliations. A genuine adjustment (set off, write off, reclass) needs a Project Owner's override with the reason.

A Project Owner can override an Error with a note; the override stays in the audit trail.

## How PO and GRN matching works

POs and GRNs live in the client ERP. Each month (or as often as needed) the team downloads the open PO register with received quantity and uploads it in setup step 6. Every supplier invoice carrying a PO number is checked line by line against it. Nothing is posted back; the ERP stays the master.

## Month close

Month close → New close → pick client and month → drop the trial balance. The pack shows revenue, direct costs, **Gross profit** and GP %, items below Gross profit, balance sheet heads and GP by dimension. The checklist is checked by the system: inbox cleared, no open entries, everything approved is exported and uploaded, overrides reviewed, every bank ledger reconciled, GSTR 2B reconciled, goods received not invoiced, trial balance tallies, every ledger mapped, suspense nil, no negative bank or odd party balances, TDS and payroll booked, previous period locked. Sign off locks the books for that month.

## AI (Claude), capped at ₹1,000 a month

1. Create an API key in the Anthropic Console (console.anthropic.com), under your company account. Add billing there.
2. On the site open **KPO AI Settings**, paste the key, tick Enabled. Models and per million token prices are prefilled (Haiku for reading documents, Sonnet for harder cases); update them from the current price list if it changes.
3. Monthly cap ₹1,000 and alert % are set. Every call goes through one function that refuses once the cap is reached; tokens and ₹ cost are logged per client and per entry in KPO Token Ledger.

What uses AI: reading inbox documents into entries, and suggesting reporting heads for ledgers the rules can't place. Rules and learned coding always run first.

## Deploy on Frappe Cloud

1. Bench group "Contetra KPO", Frappe **version 16**, Mumbai, with the app from `Srmanya/KPO-Standardisation`, branch `main`.
2. After each push: bench group → Deploy, then the site migrates. Hard refresh the browser (Ctrl+Shift+R).
3. Optional demo data: Workbench first run offers "Load demo data", or from the console `from contetra_kpo.kpo.demo import create_demo; create_demo()`. Demo users `ja1@`, `ja2@`, `po1@`, `vh@contetra.test`, password `Demo@12345`. Don't run on a site with real clients.

## Tests

```
bench --site <site> execute contetra_kpo.kpo.demo.create_demo
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --module contetra_kpo.kpo.tests.test_kpo
```

## Planned

- Email intake per client alias (alias field is ready; needs a mailbox decision)
- Direct ERP connectors (download and upload for now)
- Client portal for queries and approvals
