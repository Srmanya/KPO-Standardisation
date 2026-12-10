"""Accounting quality checks: the client should never see a basic accounting error.

Runs after the engine has coded lines and built the journal. Everything here is
deterministic. Codes are stable so overrides survive reruns.
"""
import json
import re

import frappe
from frappe.utils import flt, getdate

from contetra_kpo.kpo import gst

EXPENSE_SIDE = {"Purchase Invoice", "Debit Note", "Expense Claim"}
INCOME_SIDE = {"Sales Invoice", "Credit Note"}
ALLOWED_ITEM_TYPES = {
	"Purchase Invoice": {"Expense", "Asset"},
	"Debit Note": {"Expense", "Asset"},
	"Expense Claim": {"Expense", "Asset"},
	"Sales Invoice": {"Income", "Asset"},
	"Credit Note": {"Income", "Asset"},
}
BLOCKED_ITC = re.compile(r"\b(food|beverage|catering|canteen|outdoor catering|club|membership|gym|health insurance|life insurance|motor vehicle|car hire|cab|rent a cab|gift|beauty|cosmetic|personal|travel benefit|leave travel)\b", re.I)
RCM_HINT = re.compile(r"\b(advocate|legal fee|lawyer|goods transport|gta|lorry freight|truck freight|sponsorship|director sitting fee|security service)\b", re.I)


def _ledger_meta(names):
	names = [n for n in set(names) if n]
	if not names:
		return {}
	return {
		r.name: r
		for r in frappe.get_all(
			"KPO Ledger", filters={"name": ["in", names]},
			fields=["name", "ledger_name", "ledger_type", "is_active", "reporting_head", "client"],
		)
	}


def _dims(row):
	try:
		return json.loads(row.dims) if row.get("dims") else {}
	except Exception:
		return {}


def client_dimensions(client):
	out = []
	for d in frappe.get_all("KPO Dimension", filters={"client": client}, fields=["name", "dimension_name", "required_for"], order_by="sequence, creation"):
		vals = frappe.get_all("KPO Dimension Value", filters={"parent": d.name, "parenttype": "KPO Dimension", "is_active": 1}, pluck="value")
		d["values"] = vals
		out.append(d)
	return out


def _required(dim, ledger_type, statement):
	rf = dim.required_for or "Not mandatory"
	if rf == "Expense ledgers":
		return ledger_type == "Expense"
	if rf == "Income ledgers":
		return ledger_type == "Income"
	if rf == "All profit and loss ledgers":
		return statement == "Profit and Loss" or ledger_type in ("Expense", "Income")
	return False


SENIOR_ROLES = {"Project Owner", "Vertical Head", "System Manager"}
SYSTEM_JOURNAL_SOURCES = {"Bank Reconciliation", "Payment Batch"}
GST_CONTROL_FIELDS = ("input_cgst_ledger", "input_sgst_ledger", "input_igst_ledger", "output_cgst_ledger", "output_sgst_ledger", "output_igst_ledger")
CONTROL_HEADS = {"Trade payables": "creditors", "Trade receivables": "debtors", "Cash and bank": "bank"}


def control_ledgers(client):
	"""Ledger name -> what kind of control account it is."""
	out = {}
	for l in frappe.get_all("KPO Ledger", filters={"client": client.name}, fields=["name", "ledger_name", "ledger_type", "reporting_head"]):
		kind = CONTROL_HEADS.get(l.reporting_head) or {"Party": "party", "Bank": "bank"}.get(l.ledger_type)
		if kind:
			out[l.name] = f"{l.ledger_name} ({kind})"
	for f in GST_CONTROL_FIELDS + ("tds_payable_ledger",):
		v = client.get(f)
		if v:
			out[v] = f"{frappe.db.get_value('KPO Ledger', v, 'ledger_name')} ({'TDS' if f.startswith('tds') else 'GST'})"
	return out


def run(doc, client, party, checks, tol):
	items = doc.get("items") or []
	lines = doc.get("lines") or []
	meta = _ledger_meta([i.ledger for i in items] + [l.ledger for l in lines])
	head_stmt = {h.name: h.statement for h in frappe.get_all("KPO Reporting Head", fields=["name", "statement"])}

	# 1. every ledger belongs to this client and is active
	for name, m in meta.items():
		if m.client != doc.client:
			checks.error("LEDGER_CLIENT", f"Ledger {m.ledger_name} belongs to another client.")
		elif not m.is_active:
			checks.error("LEDGER_INACTIVE", f"Ledger {m.ledger_name} is inactive in the client's chart.")
		if "suspense" in (m.ledger_name or "").lower():
			checks.error("SUSPENSE", f"Suspense ledger {m.ledger_name} used. Code to the correct ledger.")

	# 2. ledger nature fits the module
	allowed = ALLOWED_ITEM_TYPES.get(doc.packet_type)
	for i, it in enumerate(items, start=1):
		m = meta.get(it.ledger)
		if allowed and m and m.ledger_type and m.ledger_type not in allowed:
			checks.error("LEDGER_NATURE", f"Line {i}: {m.ledger_name} is a {m.ledger_type} ledger; a {doc.packet_type} line must go to {' or '.join(sorted(allowed))}.")
		if flt(it.taxable_value) < 0:
			checks.error("NEGATIVE_LINE", f"Line {i}: negative amount. Use a {'Debit' if doc.packet_type in EXPENSE_SIDE else 'Credit'} Note instead.")
		elif not flt(it.taxable_value) and doc.packet_type not in ("Payroll JV", "Journal", "Payment"):
			checks.error("ZERO_LINE", f"Line {i}: amount is zero.")
		tax = flt(it.cgst) + flt(it.sgst) + flt(it.igst)
		if tax and not it.hsn_sac and doc.packet_type != "Expense Claim":
			checks.warn("HSN_MISSING", f"Line {i}: HSN / SAC missing on a taxed line.")
		if doc.packet_type == "Purchase Invoice" and tax and not doc.reverse_charge and BLOCKED_ITC.search(it.description or ""):
			checks.warn("BLOCKED_ITC", f"Line {i}: '{it.description}' may be blocked credit under section 17(5). Confirm before taking ITC.")
		if doc.packet_type == "Purchase Invoice" and not doc.reverse_charge and RCM_HINT.search(it.description or ""):
			checks.warn("RCM_LIKELY", f"Line {i}: '{it.description}' is usually under reverse charge. Confirm the RCM flag.")

	# 3. party ledger is a party / payable ledger
	if party and party.party_ledger:
		pm = frappe.db.get_value("KPO Ledger", party.party_ledger, ["ledger_name", "ledger_type"], as_dict=True)
		if pm and pm.ledger_type not in ("Party", "Liability", None, ""):
			checks.error("PARTY_LEDGER", f"Party ledger {pm.ledger_name} is a {pm.ledger_type} ledger, not a party ledger.")
	if party and party.pan and doc.party_gstin and gst.pan_from_gstin(doc.party_gstin) != party.pan:
		checks.error("PAN_GSTIN", f"PAN in GSTIN ({gst.pan_from_gstin(doc.party_gstin)}) differs from party PAN ({party.pan}).")

	# 3b. restricted ledgers carry judgement: a Project Owner posts, or overrides with a reason
	used = {}
	for r in list(doc.get("items") or []) + list(doc.get("lines") or []):
		if r.ledger:
			used.setdefault(r.ledger, 0)
			used[r.ledger] += 1
	if used:
		restricted = {x.name: x for x in frappe.get_all("KPO Ledger", filters={"name": ["in", list(used)], "restricted": 1}, fields=["name", "ledger_name", "restricted_reason"])}
		if restricted:
			# whoever prepared it: the maker once submitted, else the creator, else the person editing (inbox drafts)
			maker = doc.get("maker") or (doc.owner if doc.owner not in (None, "Administrator", "Guest") else frappe.session.user)
			senior = bool(set(frappe.get_roles(maker)) & SENIOR_ROLES)
			for led in restricted.values():
				why = (led.restricted_reason or "").replace("Auto: ", "")
				if senior:
					checks.info("RESTRICTED_LEDGER", f"{led.ledger_name} is a restricted ledger ({why}). Posted by a Project Owner.")
				else:
					checks.error("RESTRICTED_LEDGER", f"{led.ledger_name} is a restricted ledger ({why}). Only a Project Owner can post to it. Ask your Project Owner to post it, or to override with the reason.")

	# 4. dates in order
	if doc.document_date and doc.posting_date and getdate(doc.document_date) > getdate(doc.posting_date):
		checks.error("DATE_ORDER", "Document date is after the posting date.")

	# 5. journals: control accounts move only through their own modules
	if doc.packet_type == "Journal" and doc.source not in SYSTEM_JOURNAL_SOURCES:
		ctl = control_ledgers(client)
		hit = [l for l in lines if l.ledger in ctl]
		if hit:
			names = ", ".join(sorted({ctl[l.ledger] for l in hit}))
			checks.error("CONTROL_IN_JV", f"Manual journal posts to control account(s) {names}. Suppliers, customers, bank and GST move through invoices, notes, payments and reconciliations. If this is a genuine adjustment (set off, write off, reclass), a Project Owner overrides with the reason and the supporting document.")
	if doc.packet_type == "Payroll JV":
		gst_ledgers = {client.get(f) for f in GST_CONTROL_FIELDS if client.get(f)}
		if any(l.ledger in gst_ledgers for l in lines):
			checks.warn("GST_IN_JV", "GST ledger used in a payroll journal. GST should come through an invoice or note.")
	if doc.packet_type in ("Payroll JV", "Journal", "Payment"):
		if len([l for l in lines if l.ledger]) < 2:
			checks.error("JV_SIDES", "A journal needs at least one debit and one credit line.")

	# 6. dimensions
	dims = client_dimensions(doc.client)
	if dims:
		rows = items if doc.packet_type not in ("Payroll JV", "Journal", "Payment") else lines
		for i, r in enumerate(rows, start=1):
			m = meta.get(r.ledger)
			if not m:
				continue
			given = _dims(r)
			for d in dims:
				val = given.get(d.dimension_name)
				if val and d["values"] and val not in d["values"]:
					checks.error("DIM_VALUE", f"Line {i}: '{val}' is not a valid {d.dimension_name}.")
				elif not val and _required(d, m.ledger_type, head_stmt.get(m.reporting_head)):
					checks.error("DIM_MISSING", f"Line {i}: {d.dimension_name} is mandatory for {m.ledger_name}.")

	# 7. PO, GRN and invoice
	if doc.packet_type == "Purchase Invoice":
		_three_way(doc, client, checks, tol)


PO_MAX_DAYS = 7


def _three_way(doc, client, checks, tol):
	po_nos = {(it.po_no or doc.po_no or "").strip() for it in doc.get("items") or []}
	po_nos.discard("")
	if not po_nos:
		if client.po_required and frappe.db.exists("KPO PO Line", {"client": doc.client}):
			checks.error("PO_MISSING", "This client requires a PO for every purchase. Enter the PO number.")
		return
	as_of = frappe.db.get_value("KPO Client", doc.client, "po_as_of")
	if as_of and frappe.utils.date_diff(frappe.utils.nowdate(), as_of) > PO_MAX_DAYS:
		checks.warn("PO_STALE", f"PO and GRN register is as of {frappe.utils.formatdate(as_of)}. Goods received since then are not in the match; reload the register from the ERP.")
	rate_tol = flt(client.po_rate_tolerance) / 100
	qty_tol = flt(client.po_qty_tolerance) / 100
	for po in po_nos:
		lines = frappe.get_all(
			"KPO PO Line", filters={"client": doc.client, "po_no": po},
			fields=["name", "party", "supplier_name", "item_code", "description", "qty", "rate", "amount", "received_qty", "invoiced_qty"],
		)
		if not lines:
			checks.error("PO_UNKNOWN", f"PO {po} is not in the PO register. Load the latest register or correct the PO number.")
			continue
		if doc.party and lines[0].party and lines[0].party != doc.party:
			checks.error("PO_SUPPLIER", f"PO {po} was raised on {lines[0].supplier_name}, not this supplier.")
		for i, it in enumerate(doc.get("items") or [], start=1):
			if (it.po_no or doc.po_no) != po:
				continue
			line = _match_po_line(lines, it)
			if not line:
				checks.warn("PO_LINE", f"Line {i}: no matching item on PO {po}. Value checked at PO level only.")
				continue
			qty = flt(it.qty) or 1
			open_grn = flt(line.received_qty) - flt(line.invoiced_qty)
			if qty > open_grn * (1 + qty_tol) + 0.0001:
				if flt(line.received_qty) <= 0:
					checks.error("GRN_MISSING", f"Line {i}: no goods received yet against PO {po} for {line.description or line.item_code}.")
				else:
					checks.error("QTY_OVER_GRN", f"Line {i}: invoiced {qty:g} but only {open_grn:g} received and not yet invoiced on PO {po}.")
			rate = flt(it.rate) or (flt(it.taxable_value) / qty if qty else 0)
			if flt(line.rate) and abs(rate - flt(line.rate)) > flt(line.rate) * rate_tol + 0.01:
				checks.error("RATE_VS_PO", f"Line {i}: rate {rate:,.2f} differs from PO rate {flt(line.rate):,.2f} beyond {client.po_rate_tolerance or 0}% tolerance.")
		po_value = sum(flt(l.amount) or flt(l.qty) * flt(l.rate) for l in lines)
		billed = sum(flt(it.taxable_value) for it in doc.get("items") or [] if (it.po_no or doc.po_no) == po)
		if po_value and billed > po_value * (1 + rate_tol) + 1:
			checks.error("PO_VALUE", f"Billed {billed:,.0f} exceeds PO {po} value {po_value:,.0f}.")
		else:
			checks.info("PO_MATCH", f"PO {po}: supplier, GRN quantity and rate checked.")


def _match_po_line(lines, it):
	code = (it.item_code or "").strip().lower()
	if code:
		for l in lines:
			if (l.item_code or "").strip().lower() == code:
				return l
	desc = (it.description or "").strip().lower()
	if desc:
		for l in lines:
			d = (l.description or "").strip().lower()
			if d and (d in desc or desc in d):
				return l
	return lines[0] if len(lines) == 1 else None


def record_invoiced(doc):
	"""On approval, move invoiced quantity against the PO lines."""
	if doc.packet_type != "Purchase Invoice":
		return
	for it in doc.get("items") or []:
		po = (it.po_no or doc.po_no or "").strip()
		if not po:
			continue
		lines = frappe.get_all("KPO PO Line", filters={"client": doc.client, "po_no": po}, fields=["name", "item_code", "description", "invoiced_qty"])
		line = _match_po_line(lines, it)
		if line:
			frappe.db.set_value("KPO PO Line", line.name, "invoiced_qty", flt(line.invoiced_qty) + (flt(it.qty) or 1), update_modified=False)
