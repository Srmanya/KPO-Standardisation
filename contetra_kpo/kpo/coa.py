"""Chart of accounts onboarding: a one time activity per client.

1. Read the client's ledger list or trial balance exported from their ERP.
2. Classify every ledger: ledger type and Contetra reporting head, using rules
   on the ledger name and its parent group (Tally, Zoho, ERPNext and Business
   Central group names are all covered).
3. Ledgers the rules cannot place go to Claude in ONE batched call (if AI is
   on and within budget). Every suggestion stays editable before saving.
4. Pick the control ledgers (GST, TDS, round off, bank) and detect modules.
"""
import json
import re

import frappe
from frappe.utils import flt

from contetra_kpo.kpo.files import records, rows_from_attachment, to_amount

# ---------------------------------------------------------------- reporting heads

# head, statement, section, ledger_type, is_direct, keywords
REPORTING_HEADS = [
	("Revenue from operations", "Profit and Loss", "Revenue", "Income", 1, "sales accounts,sales,revenue,income from operations,service income,turnover,export sales,domestic sales"),
	("Other income", "Profit and Loss", "Other income", "Income", 0, "indirect income,other income,interest income,interest received,dividend,discount received,rent received,misc income,foreign exchange gain,int cr"),
	("Cost of materials", "Profit and Loss", "Direct costs", "Expense", 1, "purchase accounts,purchases,purchase,raw material,material consumed,cost of goods,cogs,stock purchase,consumables"),
	("Direct expenses", "Profit and Loss", "Direct costs", "Expense", 1, "direct expenses,freight inward,carriage inward,job work,labour charges,power and fuel,factory,manufacturing,packing material,wages"),
	("Employee costs", "Profit and Loss", "Indirect expenses", "Expense", 0, "salary,salaries,staff welfare,bonus,gratuity,pf contribution,esic,employee,leave encashment,incentive"),
	("Finance costs", "Profit and Loss", "Indirect expenses", "Expense", 0, "interest on loan,interest on term loan,interest on cc,interest on od,loan interest,interest paid,interest expense,bank interest,finance cost,processing fee"),
	("Depreciation", "Profit and Loss", "Indirect expenses", "Expense", 0, "depreciation,amortisation,amortization"),
	("Administrative expenses", "Profit and Loss", "Indirect expenses", "Expense", 0, "indirect expenses,rent,office,printing,stationery,telephone,internet,electricity,repairs,maintenance,professional,legal,audit fee,insurance,rates and taxes,bank charges,travel,conveyance,general expenses,software,subscription,courier,postage,round off,rounding"),
	("Selling and marketing expenses", "Profit and Loss", "Indirect expenses", "Expense", 0, "advertisement,advertising,marketing,sales promotion,commission,brokerage,freight outward,carriage outward,business promotion,discount allowed"),
	("Income tax", "Profit and Loss", "Tax", "Expense", 0, "income tax expense,provision for tax,current tax,deferred tax"),
	("Equity and reserves", "Balance Sheet", "Equity", "Equity", 0, "capital account,share capital,capital,reserves,surplus,retained earnings,partners capital,drawings,profit and loss a/c"),
	("Borrowings", "Balance Sheet", "Liabilities", "Liability", 0, "loans (liability),secured loans,unsecured loans,term loan,overdraft,od account,cash credit,borrowings,loan from"),
	("Trade payables", "Balance Sheet", "Liabilities", "Party", 0, "sundry creditors,trade payables,accounts payable,creditors,vendors"),
	("Statutory dues", "Balance Sheet", "Liabilities", "Duties and Taxes", 0, "duties & taxes,duties and taxes,gst,cgst,sgst,igst,tds,tcs,professional tax,pf payable,esic payable,statutory"),
	("Other current liabilities", "Balance Sheet", "Liabilities", "Liability", 0, "current liabilities,outstanding,payable,advance from customer,salary payable,expenses payable,provisions,provision"),
	("Fixed assets", "Balance Sheet", "Assets", "Asset", 0, "fixed assets,property plant,plant and machinery,furniture,computer,vehicle,building,land,office equipment,capital work in progress,intangible"),
	("Investments", "Balance Sheet", "Assets", "Asset", 0, "investments,mutual fund,fixed deposit,fd "),
	("Inventories", "Balance Sheet", "Assets", "Asset", 0, "stock-in-hand,stock in hand,inventory,inventories,closing stock,opening stock,finished goods,work in progress"),
	("Trade receivables", "Balance Sheet", "Assets", "Party", 0, "sundry debtors,trade receivables,accounts receivable,debtors,customers"),
	("Cash and bank", "Balance Sheet", "Assets", "Bank", 0, "bank accounts,bank,cash-in-hand,cash in hand,cash,petty cash,current a/c,savings a/c"),
	("Loans and advances", "Balance Sheet", "Assets", "Asset", 0, "loans & advances (asset),loans and advances,advance to supplier,staff advance,security deposit,deposits (asset),prepaid,imprest"),
	("Other current assets", "Balance Sheet", "Assets", "Asset", 0, "current assets,input credit,gst receivable,tds receivable,advance tax,balance with government,accrued income,misc. expenses (asset)"),
	("Suspense", "Balance Sheet", "Suspense", "Liability", 0, "suspense"),
]

# Exact parent group names used by common ERPs: strongest signal, checked first.
GROUP_MAP = {
	"sundry creditors": "Trade payables", "sundry debtors": "Trade receivables", "bank accounts": "Cash and bank",
	"bank od a/c": "Borrowings", "bank occ a/c": "Borrowings", "cash-in-hand": "Cash and bank", "duties & taxes": "Statutory dues",
	"purchase accounts": "Cost of materials", "sales accounts": "Revenue from operations", "direct expenses": "Direct expenses",
	"indirect expenses": "Administrative expenses", "direct incomes": "Revenue from operations", "indirect incomes": "Other income",
	"fixed assets": "Fixed assets", "capital account": "Equity and reserves", "reserves & surplus": "Equity and reserves",
	"secured loans": "Borrowings", "unsecured loans": "Borrowings", "loans (liability)": "Borrowings",
	"loans & advances (asset)": "Loans and advances", "deposits (asset)": "Loans and advances", "stock-in-hand": "Inventories",
	"investments": "Investments", "provisions": "Other current liabilities", "current liabilities": "Other current liabilities",
	"current assets": "Other current assets", "suspense a/c": "Suspense", "misc. expenses (asset)": "Other current assets",
	# ERPNext / Zoho / BC style
	"accounts payable": "Trade payables", "accounts receivable": "Trade receivables", "cost of goods sold": "Cost of materials",
	"direct income": "Revenue from operations", "indirect income": "Other income", "tax assets": "Other current assets",
	"duties and taxes": "Statutory dues", "stock assets": "Inventories", "bank": "Cash and bank", "cash": "Cash and bank",
	"equity": "Equity and reserves", "income": "Revenue from operations", "expense": "Administrative expenses",
	"other current liability": "Other current liabilities", "other current asset": "Other current assets",
	"fixed asset": "Fixed assets", "long term liability": "Borrowings", "other income": "Other income",
}

LEDGER_SYNONYMS = {
	"name": ["Ledger", "Ledger Name", "Particulars", "Account", "Account Name", "Name", "G/L Account Name", "Account Head"],
	"group": ["Group", "Under", "Parent", "Parent Group", "Parent Account", "Account Group", "Account Type", "Group Name", "Primary Group"],
	"code": ["Code", "Account Code", "Account No", "Account No.", "No.", "Ledger Code", "GL Code", "Account Number"],
	"debit": ["Debit", "Dr", "Closing Debit", "Debit Balance"],
	"credit": ["Credit", "Cr", "Closing Credit", "Credit Balance"],
	"balance": ["Closing Balance", "Balance", "Net Balance", "Amount"],
}


def heads():
	return frappe.get_all("KPO Reporting Head", fields=["name", "statement", "section", "ledger_type", "is_direct", "keywords"], order_by="sequence")


def _norm(s):
	return re.sub(r"\s+", " ", str(s or "").strip().lower())


def _keyword_best(text, head_rows, skip=()):
	best, score = None, 0
	for h in head_rows:
		if h.name in skip:
			continue
		for kw in [k.strip() for k in (h.keywords or "").split(",") if k.strip()]:
			if text and re.search(r"(^|\W)" + re.escape(kw) + r"($|\W)", text):
				s = 0.6 + min(len(kw), 20) / 50
				if s > score:
					best, score = h, s
	return best, score


def classify(name, group=None, head_rows=None):
	"""Returns (reporting_head, ledger_type, confidence) from rules, or (None, None, 0).

	Order: tax and payable name patterns, then the ERP parent group refined by
	the ledger name (an expense group tells us 'expense', the name tells us
	which expense), then keywords alone."""
	head_rows = head_rows or heads()
	by_name = {h.name: h for h in head_rows}
	n, g = _norm(name), _norm(group)
	text = f"{n} {g}"

	taxy = re.search(r"\b(gst|cgst|sgst|igst|utgst|cess|tds|tcs|vat)\b", n) and not re.search(r"\b(sales?|purchases?|exports?|imports?)\b", n)
	rule = None
	if taxy and re.search(r"\b(input|itc|receivable|credit ledger)\b", n):
		rule = "Other current assets"
	elif taxy or re.search(r"\b(pf|esic|professional tax|pt) payable\b", n):
		rule = "Statutory dues"
	elif re.search(r"\b(payable|outstanding|accrued expenses|provision for)\b", n) and not re.search(r"\b(loan|od|overdraft)\b", n):
		rule = "Other current liabilities"
	if rule and rule in by_name:
		return rule, by_name[rule].ledger_type, 0.85

	name_head, name_score = _keyword_best(n, head_rows)
	if g in GROUP_MAP and GROUP_MAP[g] in by_name:
		gh = by_name[GROUP_MAP[g]]
		if gh.name == "Cash and bank" and re.search(r"\b(od|overdraft|cc|cash credit)\b", n):
			return "Borrowings", by_name["Borrowings"].ledger_type, 0.9
		compatible = name_head and name_head.statement == gh.statement and (
			name_head.ledger_type == gh.ledger_type or "Party" in (name_head.ledger_type, gh.ledger_type)
			or {name_head.ledger_type, gh.ledger_type} <= {"Asset", "Liability", "Bank"}
		)
		# a broad group (indirect expenses, current liabilities) is refined by a specific name
		if compatible and name_head.name != gh.name and gh.name in BROAD_HEADS:
			return name_head.name, name_head.ledger_type, 0.9
		return gh.name, gh.ledger_type, 0.95

	best, score = name_head, name_score
	if not best:
		best, score = _keyword_best(g, head_rows)
		score *= 0.8
	if best:
		return best.name, best.ledger_type, round(min(score, 0.9), 2)
	return None, None, 0


BROAD_HEADS = {"Administrative expenses", "Other current liabilities", "Other current assets", "Direct expenses", "Other income", "Statutory dues"}


def read_ledger_file(file_url):
	recs = records(rows_from_attachment(file_url), LEDGER_SYNONYMS, ["name"])
	out, seen = [], set()
	for r in recs:
		name = str(r.get("name") or "").strip()
		if not name or name.lower() in seen or name.lower() in ("grand total", "total", "difference in opening balances"):
			continue
		seen.add(name.lower())
		dr, cr = abs(to_amount(r.get("debit"))), abs(to_amount(r.get("credit")))
		bal = to_amount(r.get("balance")) if r.get("balance") not in (None, "") else dr - cr
		out.append({"ledger_name": name, "ledger_group": str(r.get("group") or "").strip(), "ledger_code": str(r.get("code") or "").strip(), "balance": bal})
	return out


def propose(client, file_url, use_ai=True):
	"""Returns proposed rows for review; nothing is saved yet."""
	rows = read_ledger_file(file_url)
	head_rows = heads()
	existing = {
		l.ledger_name.lower(): l
		for l in frappe.get_all("KPO Ledger", filters={"client": client}, fields=["name", "ledger_name", "reporting_head", "mapping_source"])
	}
	unmapped = []
	for r in rows:
		ex = existing.get(r["ledger_name"].lower())
		if ex and ex.reporting_head and ex.mapping_source == "Manual":
			r.update({"reporting_head": ex.reporting_head, "source": "Manual", "confidence": 1})
		else:
			head, ltype, conf = classify(r["ledger_name"], r["ledger_group"], head_rows)
			r.update({"reporting_head": head, "ledger_type": ltype, "source": "Rule" if head else "", "confidence": conf})
		if not r.get("reporting_head"):
			unmapped.append(r)
		r["exists"] = bool(ex)
	ai_note = None
	if unmapped and use_ai:
		ai_note = _ai_assist(client, unmapped, head_rows)
	by_head = {h.name: h for h in head_rows}
	for r in rows:
		if r.get("reporting_head") and not r.get("ledger_type"):
			r["ledger_type"] = by_head[r["reporting_head"]].ledger_type
	return {"rows": rows, "unmapped": sum(1 for r in rows if not r.get("reporting_head")), "ai_note": ai_note, "heads": [h.name for h in head_rows]}


def _ai_assist(client, unmapped, head_rows):
	from contetra_kpo.kpo import ai

	if not ai.is_enabled():
		return "AI is off: unmapped ledgers need a head picked by hand."
	listing = "\n".join(f"{i}. {r['ledger_name']} | group: {r['ledger_group'] or '-'}" for i, r in enumerate(unmapped[:300]))
	system = (
		"You map Indian company ledger accounts to reporting heads. Reply ONLY with JSON: "
		'{"map": {"<number>": "<head>"}}. Use only these heads exactly: '
		+ "; ".join(h.name for h in head_rows)
		+ ". Leave a ledger out if unsure."
	)
	try:
		out = ai.call("coa_mapping", system, listing, client=client, max_tokens=4000)
		data = json.loads(out[out.find("{"): out.rfind("}") + 1])
	except ai.AIDisabled as e:
		return str(e)
	except Exception as e:
		return f"AI suggestion failed: {str(e)[:120]}"
	valid = {h.name for h in head_rows}
	n = 0
	for k, head in (data.get("map") or {}).items():
		try:
			r = unmapped[int(k)]
		except (ValueError, IndexError):
			continue
		if head in valid:
			r.update({"reporting_head": head, "source": "AI", "confidence": 0.7})
			n += 1
	return f"Claude suggested heads for {n} of {len(unmapped)} ledgers the rules could not place. Review them before saving."


RESTRICTED_HEADS = {
	"Equity and reserves": "capital and reserves",
	"Borrowings": "loans and borrowings",
	"Investments": "investments",
	"Suspense": "suspense",
}
RESTRICTED_NAMES = [
	(r"\bprovision", "provisions"),
	(r"related party|\bdirector|\bpartner|\bproprietor|drawings", "related party"),
	(r"inter ?-?\s?compan|\bintercompany\b|\bico\b|group compan|holding compan|subsidiar", "intercompany"),
	(r"\bloan|\bcapital (account|a/c)", "loans and capital"),
	(r"\bwrite ?off|\bwritten off|bad debt", "write offs"),
]


def default_restriction(name, head):
	"""Ledgers that carry judgement: capital, loans, provisions, related party, intercompany, suspense, write offs."""
	n = _norm(name)
	for pat, why in RESTRICTED_NAMES:
		if re.search(pat, n):
			return why
	return RESTRICTED_HEADS.get(head or "")


def apply_restricted(client):
	"""Sets the default flag on every ledger. A flag set or cleared by hand (reason not starting with Auto:) is kept."""
	n = 0
	for l in frappe.get_all("KPO Ledger", filters={"client": client}, fields=["name", "ledger_name", "reporting_head", "restricted", "restricted_reason"]):
		if l.restricted_reason and not l.restricted_reason.startswith("Auto:"):
			continue
		why = default_restriction(l.ledger_name, l.reporting_head)
		want = (1, f"Auto: {why}") if why else (0, None)
		if (l.restricted, l.restricted_reason) != want:
			frappe.db.set_value("KPO Ledger", l.name, {"restricted": want[0], "restricted_reason": want[1]}, update_modified=False)
		n += want[0]
	return n


def save(client, rows):
	"""Writes the reviewed chart. Existing ledgers are updated, new ones created."""
	rows = json.loads(rows) if isinstance(rows, str) else rows
	head_type = {h.name: h.ledger_type for h in heads()}
	created = updated = 0
	for r in rows:
		name = (r.get("ledger_name") or "").strip()
		if not name:
			continue
		head = r.get("reporting_head") or None
		ltype = r.get("ledger_type") or head_type.get(head)
		existing = frappe.db.get_value("KPO Ledger", {"client": client, "ledger_name": name})
		values = {
			"ledger_group": r.get("ledger_group") or None,
			"ledger_code": r.get("ledger_code") or None,
			"reporting_head": head,
			"ledger_type": ltype,
			"mapping_source": r.get("source") or ("Manual" if head else None),
			"opening_balance": flt(r.get("balance")),
		}
		if existing:
			frappe.db.set_value("KPO Ledger", existing, values)
			updated += 1
		else:
			frappe.get_doc(dict(doctype="KPO Ledger", client=client, ledger_name=name, is_active=1, **values)).insert()
			created += 1
	controls = pick_control_ledgers(client)
	restricted = apply_restricted(client)
	modules = detect_modules(client)
	return {"created": created, "updated": updated, "controls": controls, "modules": modules, "restricted": restricted}


CONTROL_PATTERNS = {
	"input_cgst_ledger": r"(input|itc|receivable).*cgst|cgst.*(input|itc|receivable)",
	"input_sgst_ledger": r"(input|itc|receivable).*(sgst|utgst)|(sgst|utgst).*(input|itc|receivable)",
	"input_igst_ledger": r"(input|itc|receivable).*igst|igst.*(input|itc|receivable)",
	"output_cgst_ledger": r"(output|payable).*cgst|cgst.*(output|payable)",
	"output_sgst_ledger": r"(output|payable).*(sgst|utgst)|(sgst|utgst).*(output|payable)",
	"output_igst_ledger": r"(output|payable).*igst|igst.*(output|payable)",
	"tds_payable_ledger": r"^tds( payable)?$|tds payable|tds on|tax deducted at source",
	"round_off_ledger": r"round(ing)? ?off|rounding",
	"employee_payable_ledger": r"reimbursement payable|employee payable|staff reimbursement|expenses payable",
}


def pick_control_ledgers(client):
	doc = frappe.get_doc("KPO Client", client)
	ledgers = frappe.get_all("KPO Ledger", filters={"client": client, "is_active": 1}, fields=["name", "ledger_name"])
	picked = {}
	for field, pat in CONTROL_PATTERNS.items():
		if doc.get(field):
			continue
		for l in ledgers:
			if re.search(pat, l.ledger_name.lower()):
				doc.set(field, l.name)
				picked[field] = l.ledger_name
				break
	if picked:
		doc.save()
	return picked


# ---------------------------------------------------------------- modules

NO_PAYMENT_RUN = {"Tally Prime", "Other"}


def detect_modules(client):
	"""Modules switch on from what the client's chart and data show. No toggles."""
	c = frappe.get_doc("KPO Client", client)
	led = frappe.get_all("KPO Ledger", filters={"client": client, "is_active": 1}, fields=["ledger_name", "ledger_type", "reporting_head"])
	types = {l.ledger_type for l in led}
	names = " | ".join(l.ledger_name.lower() for l in led)
	heads_used = {l.reporting_head for l in led}
	found = []

	def add(m, why):
		found.append({"module": m, "detected_from": why})

	if "Expense" in types and ("Trade payables" in heads_used or "Party" in types):
		add("Purchase Invoice", "Expense and creditor ledgers")
		add("Debit Note", "Expense and creditor ledgers")
	if "Income" in types and ("Trade receivables" in heads_used or "Party" in types):
		add("Sales Invoice", "Income and debtor ledgers")
		add("Credit Note", "Income and debtor ledgers")
	if re.search(r"salar|wages|payroll", names):
		add("Payroll JV", "Salary ledgers")
	if c.employee_payable_ledger or re.search(r"reimburse|imprest|staff advance", names):
		add("Expense Claim", "Employee reimbursement ledger")
	if "Bank" in types:
		add("Bank Reconciliation", f"{sum(1 for l in led if l.ledger_type == 'Bank')} bank ledger(s)")
	if c.gstin and (c.input_cgst_ledger or c.input_igst_ledger or re.search(r"input.*gst|gst.*input|itc", names)):
		add("GST Reconciliation", "GSTIN and input GST ledgers")
	if c.tds_payable_ledger or re.search(r"\btds\b", names):
		add("TDS", "TDS ledger")
	# only for ERPs without their own payment run; elsewhere the team pays from the ERP
	if "Bank" in types and ("Trade payables" in heads_used or "Party" in types) and (c.erp_system or "") in NO_PAYMENT_RUN:
		add("Payments", f"Bank and creditor ledgers; {c.erp_system} has no payment run")
	if frappe.db.exists("KPO PO Line", {"client": client}):
		add("PO and GRN Matching", "PO register loaded")
	add("Journal", "Always on")
	add("Month Close", "Always on")
	c.set("modules", found)
	c.flags.ignore_permissions = True
	c.save()
	return [m["module"] for m in found]


def client_modules(client):
	return [m.module for m in frappe.get_all("KPO Client Module", filters={"parent": client, "parenttype": "KPO Client"}, fields=["module"], order_by="idx")]
