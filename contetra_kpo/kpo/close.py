"""Monthly close pack: the project lead's checklist and reporting pack.

Inputs: the month's work in the workbench, plus the trial balance downloaded
from the client ERP (optionally with dimension columns). Output: an automatic
checklist, P&L down to Gross profit, a balance sheet summary, Gross profit by
dimension, and a sign off that locks the period.
"""
import json

import frappe
from frappe.utils import flt, getdate, now_datetime

from contetra_kpo.kpo.coa import classify, heads
from contetra_kpo.kpo.files import find_header, rows_from_attachment, to_amount

TB_SYNONYMS = {
	"name": ["Ledger", "Ledger Name", "Particulars", "Account", "Account Name", "Name", "G/L Account Name"],
	"group": ["Group", "Under", "Parent", "Parent Group", "Account Group"],
	"debit": ["Debit", "Dr", "Closing Debit", "Debit Balance"],
	"credit": ["Credit", "Cr", "Closing Credit", "Credit Balance"],
	"balance": ["Closing Balance", "Balance", "Net Balance"],
}

OPEN = ["Draft", "Exceptions", "Checked", "Ready for Review", "Returned"]


def load_tb(doc):
	rows = rows_from_attachment(doc.tb_file)
	dims = frappe.get_all("KPO Dimension", filters={"client": doc.client}, pluck="dimension_name")
	syn = dict(TB_SYNONYMS)
	for d in dims:
		syn["dim::" + d] = [d]
	h, mapping = find_header(rows, syn, ["name"])
	ledgers = {
		l.ledger_name.lower(): l
		for l in frappe.get_all("KPO Ledger", filters={"client": doc.client}, fields=["name", "ledger_name", "reporting_head"])
	}
	head_rows = heads()
	doc.set("tb_lines", [])
	for row in rows[h + 1:]:
		get = lambda k: row[mapping[k]] if k in mapping and mapping[k] < len(row) else None
		name = str(get("name") or "").strip()
		if not name or name.lower() in ("grand total", "total"):
			continue
		dr, cr = abs(to_amount(get("debit"))), abs(to_amount(get("credit")))
		if "balance" in mapping and not (dr or cr):
			bal = to_amount(get("balance"))
			dr, cr = (bal, 0) if bal >= 0 else (0, -bal)
		if not (dr or cr):
			continue
		l = ledgers.get(name.lower())
		head = l.reporting_head if l else classify(name, get("group"), head_rows)[0]
		dimvals = {k[5:]: str(get(k)).strip() for k in mapping if k.startswith("dim::") and get(k) not in (None, "")}
		doc.append("tb_lines", {
			"ledger_name": name, "ledger": l.name if l else None, "reporting_head": head,
			"debit": dr, "credit": cr, "dims": json.dumps(dimvals) if dimvals else None,
		})


def build_pack(doc):
	head_rows = {h.name: h for h in heads()}
	by_head, by_dim = {}, {}
	for t in doc.tb_lines:
		net = flt(t.debit) - flt(t.credit)  # debit positive
		if t.reporting_head:
			by_head[t.reporting_head] = by_head.get(t.reporting_head, 0) + net
		h = head_rows.get(t.reporting_head)
		if h and h.statement == "Profit and Loss" and h.is_direct and t.dims:
			for dname, val in json.loads(t.dims).items():
				d = by_dim.setdefault(dname, {}).setdefault(val, {"revenue": 0, "direct_costs": 0})
				if h.ledger_type == "Income":
					d["revenue"] += -net
				else:
					d["direct_costs"] += net

	def total(pred):
		return sum(v for k, v in by_head.items() if k in head_rows and pred(head_rows[k]))

	revenue = -total(lambda h: h.statement == "Profit and Loss" and h.is_direct and h.ledger_type == "Income")
	direct = total(lambda h: h.statement == "Profit and Loss" and h.is_direct and h.ledger_type == "Expense")
	gross_profit = revenue - direct
	pnl = []
	for name, h in head_rows.items():
		if h.statement == "Profit and Loss" and name in by_head:
			amt = -by_head[name] if h.ledger_type == "Income" else by_head[name]
			pnl.append({"head": name, "section": h.section, "amount": round(amt, 2), "direct": h.is_direct})
	bs = []
	for name, h in head_rows.items():
		if h.statement == "Balance Sheet" and name in by_head:
			bs.append({"head": name, "section": h.section, "amount": round(by_head[name], 2)})
	dims = {
		dn: sorted(
			[{"value": v, "revenue": round(x["revenue"], 2), "direct_costs": round(x["direct_costs"], 2),
				"gross_profit": round(x["revenue"] - x["direct_costs"], 2),
				"gp_pct": round((x["revenue"] - x["direct_costs"]) / x["revenue"] * 100, 1) if x["revenue"] else None}
				for v, x in vals.items()],
			key=lambda r: -r["revenue"],
		)
		for dn, vals in by_dim.items()
	}
	return {
		"revenue": round(revenue, 2), "direct_costs": round(direct, 2), "gross_profit": round(gross_profit, 2),
		"gp_pct": round(gross_profit / revenue * 100, 1) if revenue else None,
		"pnl": pnl, "bs": bs, "by_dimension": dims,
		"tb_debit": round(sum(flt(t.debit) for t in doc.tb_lines), 2),
		"tb_credit": round(sum(flt(t.credit) for t in doc.tb_lines), 2),
	}


def run_checklist(doc):
	c = frappe.get_doc("KPO Client", doc.client)
	from contetra_kpo.kpo.coa import client_modules

	modules = set(client_modules(doc.client))
	out = []

	def add(area, name, ok, detail="", warn=False, na=False):
		out.append({"area": area, "check_name": name, "result": "Not applicable" if na else ("Pass" if ok else ("Warn" if warn else "Fail")), "detail": detail})

	period = [doc.from_date, doc.to_date]
	pk = lambda extra: frappe.get_all("KPO Packet", filters=dict({"client": doc.client, "posting_date": ["between", period]}, **extra), pluck="name")

	# work in the workbench
	inbox_open = frappe.db.count("KPO Inbox Item", {"client": doc.client, "status": ["in", ["New", "Processing", "Needs Keying", "Failed"]]})
	add("Documents", "Inbox cleared", inbox_open == 0, f"{inbox_open} document(s) still in the inbox" if inbox_open else "Every received document is an entry")
	open_ = pk({"status": ["in", OPEN]})
	add("Documents", "No open entries for the period", not open_, f"{len(open_)} entries not yet approved" if open_ else "All entries approved")
	unexp = pk({"status": "Approved"})
	add("Documents", "Approved entries exported to ERP", not unexp, f"{len(unexp)} approved entries not exported" if unexp else "All exported")
	pending_upload = frappe.db.count("KPO Export Batch", {"client": doc.client, "status": "Generated", "to_date": [">=", doc.from_date]})
	add("Documents", "Export files uploaded in ERP", pending_upload == 0, f"{pending_upload} batch(es) not marked uploaded" if pending_upload else "All batches uploaded")
	overrides = frappe.db.sql(
		"""select count(*) from `tabKPO Check Result` c join `tabKPO Packet` p on p.name = c.parent
		where p.client=%s and p.posting_date between %s and %s and c.overridden=1""", (doc.client, doc.from_date, doc.to_date))[0][0]
	add("Quality", "Overridden errors reviewed", True, f"{overrides} error(s) overridden this month; list them in the pack" if overrides else "No overrides", warn=bool(overrides))
	if overrides:
		out[-1]["result"] = "Warn"

	# reconciliations
	if "Bank Reconciliation" in modules:
		banks = frappe.get_all("KPO Ledger", filters={"client": doc.client, "ledger_type": "Bank", "is_active": 1}, fields=["name", "ledger_name"])
		for b in banks:
			r = frappe.get_all("KPO Bank Reconciliation", filters={"client": doc.client, "bank_ledger": b.name, "to_date": [">=", doc.to_date]}, fields=["name", "status", "difference"], limit=1)
			ok = bool(r) and r[0].status == "Approved" and abs(flt(r[0].difference)) < 1
			add("Reconciliations", f"Bank reconciled: {b.ledger_name}", ok,
				"Approved, nil difference" if ok else ("No reconciliation up to month end" if not r else f"{r[0].name} is {r[0].status}, difference {flt(r[0].difference):,.2f}"))
	if "GST Reconciliation" in modules:
		g = frappe.get_all("KPO GST Reconciliation", filters={"client": doc.client, "return_period": doc.period}, fields=["name", "status", "missing_in_books_count", "mismatch_count"], limit=1)
		ok = bool(g) and g[0].status == "Approved"
		add("Reconciliations", "GSTR 2B reconciled", ok, "Not started" if not g else f"{g[0].status}: {g[0].mismatch_count or 0} mismatch, {g[0].missing_in_books_count or 0} not booked")
	if "PO and GRN Matching" in modules:
		grn_open = frappe.db.sql("""select count(*) from `tabKPO PO Line` where client=%s and received_qty > invoiced_qty""", doc.client)[0][0]
		add("Reconciliations", "Goods received not invoiced", grn_open == 0, f"{grn_open} PO line(s) received but not invoiced: accrue or chase the bill" if grn_open else "None", warn=True)

	# trial balance checks
	if doc.tb_lines:
		dr = sum(flt(t.debit) for t in doc.tb_lines)
		cr = sum(flt(t.credit) for t in doc.tb_lines)
		add("Trial balance", "Trial balance tallies", abs(dr - cr) < 1, f"Debit {dr:,.2f}, credit {cr:,.2f}")
		unmapped = [t.ledger_name for t in doc.tb_lines if not t.reporting_head]
		add("Trial balance", "Every ledger mapped to a reporting head", not unmapped, ", ".join(unmapped[:8]) + (" …" if len(unmapped) > 8 else "") if unmapped else "All mapped")
		susp = [t for t in doc.tb_lines if t.reporting_head == "Suspense" or "suspense" in t.ledger_name.lower()]
		bal = sum(flt(t.debit) - flt(t.credit) for t in susp)
		add("Trial balance", "Suspense cleared", abs(bal) < 1, f"Suspense balance {bal:,.2f}" if abs(bal) >= 1 else "Nil")
		neg_bank = [t.ledger_name for t in doc.tb_lines if t.reporting_head == "Cash and bank" and flt(t.credit) > flt(t.debit) and "od" not in t.ledger_name.lower()]
		add("Trial balance", "No negative cash or bank balance", not neg_bank, ", ".join(neg_bank) if neg_bank else "None")
		lt = {l.ledger_name.lower(): l.ledger_type for l in frappe.get_all("KPO Ledger", filters={"client": doc.client}, fields=["ledger_name", "ledger_type"])}
		odd = [t.ledger_name for t in doc.tb_lines if (t.reporting_head == "Trade payables" and flt(t.debit) > flt(t.credit)) or (t.reporting_head == "Trade receivables" and flt(t.credit) > flt(t.debit))]
		add("Trial balance", "No debit balance creditors or credit balance debtors", not odd, ", ".join(odd[:8]) if odd else "None", warn=True)
		if "TDS" in modules:
			tds_booked = flt(frappe.db.sql("""select coalesce(sum(tds_amount),0) from `tabKPO Packet` where client=%s and posting_date between %s and %s and status in ('Approved','Exported')""", (doc.client, doc.from_date, doc.to_date))[0][0])
			add("Statutory", "TDS deducted this month", True, f"₹{tds_booked:,.0f} deducted through the workbench; match with the TDS payable ledger before paying by the 7th", warn=True)
			out[-1]["result"] = "Warn" if tds_booked else "Pass"
	else:
		add("Trial balance", "Trial balance loaded", False, "Upload the month end trial balance from the ERP")

	if "Payroll JV" in modules:
		pay = pk({"packet_type": "Payroll JV", "status": ["in", ["Approved", "Exported"]]})
		add("Statutory", "Payroll booked", bool(pay), f"{len(pay)} payroll entry(ies)" if pay else "No approved payroll entry this month")

	if "Payments" in modules:
		from contetra_kpo.kpo import payments

		ag = payments.ageing(doc.client, doc.to_date)
		if ag["items"]:
			late = ag["msme_breaches"]
			add("Payables", "MSME suppliers paid within limit", not late, f"{len(late)} bill(s), ₹{ag['msme_breach_amount']:,.0f} past the MSME limit: pay now, interest is payable and the amount is disallowed for tax if unpaid at year end" if late else "No MSME dues past the limit")
		else:
			add("Payables", "Open payables loaded", False, "Upload the bill wise payables report from the ERP", warn=True)
		stuck = frappe.get_all("KPO Payment Batch", filters={"client": doc.client, "status": ["in", ["Approved", "Uploaded to Bank", "Partly Paid"]], "payment_date": ["<=", doc.to_date]}, pluck="name")
		add("Payables", "Payment batches closed", not stuck, f"{len(stuck)} batch(es) not yet recorded as paid: {', '.join(stuck[:5])}" if stuck else "All recorded")
	if "Vendor Reconciliation" in modules:
		vr = frappe.get_all("KPO Vendor Reconciliation", filters={"client": doc.client, "to_date": ["between", [doc.from_date, doc.to_date]]}, fields=["party_name", "status"])
		open_v = [v.party_name for v in vr if v.status != "Reconciled"]
		add("Payables", "Vendor statements reconciled", bool(vr) and not open_v, ("None done this month" if not vr else f"Open: {', '.join(open_v[:5])}" if open_v else f"{len(vr)} reconciled"), warn=True)

	locked = c.books_locked_till and getdate(c.books_locked_till) >= getdate(doc.from_date) - __import__("datetime").timedelta(days=1)
	add("Period", "Previous period locked", bool(locked), f"Books locked till {c.books_locked_till}" if c.books_locked_till else "No period locked yet", warn=True)

	doc.set("checklist", out)
	doc.pass_count = sum(1 for r in out if r["result"] == "Pass")
	doc.fail_count = sum(1 for r in out if r["result"] == "Fail")
	doc.warn_count = sum(1 for r in out if r["result"] == "Warn")


def refresh(doc):
	if doc.tb_file:
		load_tb(doc)
	run_checklist(doc)
	doc.summary_json = json.dumps(build_pack(doc)) if doc.tb_lines else None
	if doc.status != "Closed":
		doc.status = "Ready for Sign Off" if not doc.fail_count else "Open"


def sign_off(doc, note=None):
	roles = set(frappe.get_roles())
	if not roles.intersection({"Project Owner", "Vertical Head", "System Manager", "KPO Admin"}):
		frappe.throw("Only the project lead can sign off the month.", frappe.PermissionError)
	if doc.fail_count and not note:
		frappe.throw(f"{doc.fail_count} check(s) failed. Clear them, or give a sign off note explaining why the month can close anyway.")
	doc.status = "Closed"
	doc.signed_off_by = frappe.session.user
	doc.signed_off_on = now_datetime()
	if note:
		doc.add_comment("Comment", f"Signed off with open checks: {note}")
	c = frappe.get_doc("KPO Client", doc.client)
	if not c.books_locked_till or getdate(c.books_locked_till) < getdate(doc.to_date):
		c.books_locked_till = doc.to_date
		c.flags.ignore_permissions = True
		c.save()
