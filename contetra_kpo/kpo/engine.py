"""Rules engine for KPO Packets.

Deterministic only: no AI in here. Runs on every save of an open packet and
produces totals, ledger coding, TDS, journal lines and a list of check results.
"""
import frappe
from frappe.utils import cint, flt, getdate, nowdate, add_days

from contetra_kpo.kpo import gst
from contetra_kpo.kpo.coding import suggest_ledger

PURCHASE_SIDE = {"Purchase Invoice", "Debit Note", "Expense Claim"}
SALES_SIDE = {"Sales Invoice", "Credit Note"}
MANUAL_JV = {"Payroll JV", "Journal", "Payment"}
REVERSED = {"Debit Note", "Credit Note"}  # mirror image of the base document
EDITABLE_STATES = {"Draft", "Exceptions", "Checked", "Returned"}


class Checks:
	def __init__(self, previous):
		self.rows = []
		# keep overrides made by a Project Owner across reruns
		self.overrides = {
			(c.check_code, c.message): (c.override_note, c.overridden_by)
			for c in previous
			if c.overridden
		}

	def add(self, code, severity, message):
		row = {"check_code": code, "severity": severity, "message": message}
		ov = self.overrides.get((code, message))
		if ov and severity == "Error":
			row.update({"overridden": 1, "override_note": ov[0], "overridden_by": ov[1]})
		self.rows.append(row)

	def error(self, code, msg):
		self.add(code, "Error", msg)

	def warn(self, code, msg):
		self.add(code, "Warning", msg)

	def info(self, code, msg):
		self.add(code, "Info", msg)


def fiscal_year_bounds(date):
	d = getdate(date)
	start_year = d.year if d.month >= 4 else d.year - 1
	return getdate(f"{start_year}-04-01"), getdate(f"{start_year + 1}-03-31")


def run(doc):
	client = frappe.get_cached_doc("KPO Client", doc.client)
	tol = flt(client.amount_tolerance) or 1.0
	checks = Checks(doc.get("checks") or [])
	if not doc.party and doc.packet_type not in MANUAL_JV and (doc.party_gstin or doc.get("doc_party_name")):
		# GSTIN is the key: link the party as soon as the ERP list has it
		from contetra_kpo.kpo import parties

		doc.party = parties.match(doc.client, parties.party_type_for(doc.packet_type), doc.party_gstin, doc.get("doc_party_name"))
	party = frappe.get_doc("KPO Party", doc.party) if doc.party else None

	if not doc.posting_date and doc.document_date:
		doc.posting_date = doc.document_date

	_common_checks(doc, client, party, checks)

	if doc.packet_type in MANUAL_JV:
		_manual_jv(doc, checks, tol)
	else:
		_invoice(doc, client, party, checks, tol)

	from contetra_kpo.kpo import quality

	quality.run(doc, client, party, checks, tol)

	doc.set("checks", [])
	for r in checks.rows:
		doc.append("checks", r)
	doc.error_count = sum(1 for r in checks.rows if r["severity"] == "Error" and not r.get("overridden"))
	doc.warning_count = sum(1 for r in checks.rows if r["severity"] == "Warning")
	if doc.status in EDITABLE_STATES:
		doc.status = "Exceptions" if doc.error_count else "Checked"


# ---------------------------------------------------------------- common

def _common_checks(doc, client, party, checks):
	if not doc.document_date:
		checks.error("REQUIRED", "Document date is missing.")
	if doc.packet_type not in MANUAL_JV:
		if not doc.party:
			if doc.get("doc_party_name") or doc.party_gstin:
				erp = client.erp_system or "the ERP"
				kind = "customer" if doc.packet_type in ("Sales Invoice", "Credit Note") else "employee" if doc.packet_type == "Expense Claim" else "supplier"
				checks.error("PARTY_NOT_IN_ERP", f"{doc.get('doc_party_name') or doc.party_gstin} is not in the {erp} {kind} list. Create it in {erp}, then click Created in {erp}.")
			else:
				checks.error("PARTY_MISSING", "Party not selected. Type the name or GSTIN.")
		if not doc.document_no:
			checks.error("REQUIRED", "Document number is missing.")
		if not doc.get("items"):
			checks.error("REQUIRED", "No lines entered.")

	if doc.posting_date:
		if client.books_locked_till and getdate(doc.posting_date) <= getdate(client.books_locked_till):
			checks.error("PERIOD_LOCKED", f"Posting date falls in a locked period (books locked till {client.books_locked_till}).")
		if getdate(doc.posting_date) > getdate(nowdate()):
			checks.error("FUTURE_DATE", "Posting date is in the future.")
	if doc.document_date and client.max_document_age_days:
		if getdate(doc.document_date) < getdate(add_days(nowdate(), -cint(client.max_document_age_days))):
			checks.warn("OLD_DOCUMENT", f"Document is older than {client.max_document_age_days} days. Confirm it is not already booked.")

	if doc.document_hash:
		dup = frappe.db.get_value(
			"KPO Packet", {"client": doc.client, "document_hash": doc.document_hash, "name": ["!=", doc.name or ""]}, "name"
		)
		if dup:
			checks.error("DUPLICATE_FILE", f"The same file was already received as {dup}.")

	if doc.document_no and doc.party and doc.packet_type not in MANUAL_JV:
		norm = gst.normalise_invoice_no(doc.document_no)
		fy_start, fy_end = fiscal_year_bounds(doc.document_date or nowdate())
		candidates = frappe.get_all(
			"KPO Packet",
			filters={
				"client": doc.client,
				"party": doc.party,
				"packet_type": doc.packet_type,
				"name": ["!=", doc.name or ""],
				"document_date": ["between", [fy_start, fy_end]],
			},
			fields=["name", "document_no", "status", "creation"],
			ignore_permissions=True,
		)
		mine = doc.creation and frappe.utils.get_datetime(doc.creation)
		for c in candidates:
			# flag only the later arrival, or any copy of something already in review / booked
			earlier = not mine or c.creation < mine or c.status in ("Ready for Review", "Approved", "Exported")
			if earlier and gst.normalise_invoice_no(c.document_no) == norm:
				checks.error("DUPLICATE_DOC", f"Same party and document number already exists as {c.name}.")
				break

	if party:
		if party.get("erp_status") == "Not found in last upload":
			checks.error("PARTY_NOT_FOUND_IN_ERP", f"{party.party_name} was marked created in the ERP but is not in the last party list upload. Check the name and GSTIN in the ERP, then upload the list again.")
		if party.client != doc.client:
			checks.error("PARTY_CLIENT", "Selected party belongs to a different client.")
		doc_gstin = gst.normalise_gstin(doc.party_gstin)
		if doc_gstin:
			doc.party_gstin = doc_gstin
			if not gst.is_valid_gstin(doc_gstin):
				checks.error("GSTIN_INVALID", f"GSTIN {doc_gstin} on the document fails format or checksum validation.")
			elif party.gstin and gst.normalise_gstin(party.gstin) != doc_gstin:
				checks.warn("GSTIN_MASTER", f"GSTIN on document ({doc_gstin}) differs from party master ({party.gstin}).")
		elif party.gstin:
			doc.party_gstin = gst.normalise_gstin(party.gstin)
		if doc.packet_type in PURCHASE_SIDE and party.msme_registered and doc.document_date:
			due = add_days(doc.document_date, min(cint(party.credit_days) or 45, 45))
			checks.info("MSME_DUE", f"MSME supplier: pay by {due} to keep the expense deductible.")


# ---------------------------------------------------------------- invoices

def _invoice(doc, client, party, checks, tol):
	is_purchase = doc.packet_type in PURCHASE_SIDE
	client_state = client.state_code or gst.state_from_gstin(client.gstin)
	party_state = gst.state_from_gstin(doc.party_gstin) or (party.state_code if party else None)

	if is_purchase:
		supplier_state = party_state
		if not doc.place_of_supply:
			doc.place_of_supply = client_state
	else:
		supplier_state = client_state
		if not doc.place_of_supply:
			doc.place_of_supply = party_state or client_state
	expected = gst.expected_tax_type(supplier_state, doc.place_of_supply)
	unregistered = is_purchase and not doc.party_gstin

	taxable = cgst = sgst = igst = 0.0
	for i, it in enumerate(doc.get("items") or [], start=1):
		if not flt(it.taxable_value) and flt(it.qty) and flt(it.rate):
			it.taxable_value = flt(flt(it.qty) * flt(it.rate), 2)
		tv = flt(it.taxable_value)
		rate = flt(it.gst_rate)
		if rate and not (flt(it.cgst) or flt(it.sgst) or flt(it.igst)) and expected and not unregistered:
			# tax not keyed in: compute it from the rate
			if expected == "IGST":
				it.igst = flt(tv * rate / 100, 2)
			else:
				it.cgst = it.sgst = flt(tv * rate / 200, 2)
		if rate and rate not in gst.VALID_GST_RATES:
			checks.warn("GST_RATE", f"Line {i}: GST rate {rate}% is not a standard slab.")
		has_igst = flt(it.igst) > 0
		has_split = flt(it.cgst) > 0 or flt(it.sgst) > 0
		if expected == "IGST" and has_split:
			checks.error("TAX_TYPE", f"Line {i}: interstate supply (state {supplier_state} to {doc.place_of_supply}) must carry IGST, not CGST/SGST.")
		if expected == "CGST_SGST" and has_igst:
			checks.error("TAX_TYPE", f"Line {i}: intrastate supply must carry CGST + SGST, not IGST.")
		if has_split and abs(flt(it.cgst) - flt(it.sgst)) > tol:
			checks.error("CGST_SGST", f"Line {i}: CGST and SGST must be equal.")
		line_tax = flt(it.cgst) + flt(it.sgst) + flt(it.igst)
		if rate and abs(line_tax - tv * rate / 100) > tol:
			checks.error("GST_ARITH", f"Line {i}: tax {line_tax:,.2f} does not equal {rate}% of {tv:,.2f}.")
		if not rate and line_tax:
			checks.warn("GST_RATE", f"Line {i}: tax charged but GST rate not entered.")

		if not it.ledger:
			ledger, source = suggest_ledger(doc.client, doc.party, it.description)
			if ledger:
				it.ledger, it.coding_source = ledger, source
		elif not it.coding_source:
			it.coding_source = "Manual"
		if not it.ledger:
			checks.error("UNCODED", f"Line {i}: no ledger. Code it manually; it will be learned on approval.")

		taxable += tv
		cgst += flt(it.cgst)
		sgst += flt(it.sgst)
		igst += flt(it.igst)

	doc.taxable_total = flt(taxable, 2)
	doc.cgst_total, doc.sgst_total, doc.igst_total = flt(cgst, 2), flt(sgst, 2), flt(igst, 2)
	doc.tax_total = flt(cgst + sgst + igst, 2)
	tax_in_invoice = 0 if doc.reverse_charge else doc.tax_total
	doc.computed_total = flt(doc.taxable_total + tax_in_invoice, 2)

	if not flt(doc.document_total):
		doc.document_total = doc.computed_total
		checks.warn("TOTAL_NOT_KEYED", "Total as per document was not entered; computed total used. Key the printed total for a real check.")
	diff = flt(flt(doc.document_total) - doc.computed_total, 2)
	doc.round_off = 0
	if abs(diff) > tol:
		checks.error("TOTAL_MISMATCH", f"Document total {flt(doc.document_total):,.2f} differs from computed {doc.computed_total:,.2f} by {diff:,.2f}.")
	else:
		doc.round_off = diff

	if doc.reverse_charge:
		checks.info("RCM", "Reverse charge: tax is booked as input and RCM liability, not paid to the supplier.")

	_tds(doc, party, checks)

	party_ledger = None
	if party:
		party_ledger = party.party_ledger
		if doc.packet_type == "Expense Claim" and not party_ledger:
			party_ledger = client.employee_payable_ledger
	if not party_ledger and doc.party:
		checks.error("LEDGER_SETUP", "Party ledger is not set on the party master.")

	_build_invoice_journal(doc, client, party_ledger, checks, tol, is_purchase)


def _tds(doc, party, checks):
	doc.tds_rate = 0
	doc.tds_amount = 0
	if doc.packet_type != "Purchase Invoice":
		return
	section = doc.tds_section or (party.tds_section if party else None)
	if not section:
		return
	doc.tds_section = section
	sec = frappe.get_cached_doc("KPO TDS Section", section)
	pan = (party.pan if party else None) or gst.pan_from_gstin(doc.party_gstin)
	if not pan:
		rate = flt(sec.rate_no_pan) or 20
		checks.warn("TDS_NO_PAN", f"No PAN for party: TDS at {rate}% (higher rate).")
	else:
		rate = flt(sec.rate_company) if gst.is_company_pan(pan) else flt(sec.rate_individual)

	applicable = True
	single, annual = flt(sec.threshold_single), flt(sec.threshold_annual)
	if single or annual:
		fy_start, fy_end = fiscal_year_bounds(doc.document_date or nowdate())
		prior = frappe.db.sql(
			"""select coalesce(sum(taxable_total), 0) from `tabKPO Packet`
			where client=%s and party=%s and packet_type='Purchase Invoice' and name != %s
			and status in ('Ready for Review', 'Approved', 'Exported') and document_date between %s and %s""",
			(doc.client, doc.party, doc.name or "", fy_start, fy_end),
		)[0][0]
		over_single = single and flt(doc.taxable_total) > single
		over_annual = annual and flt(prior) + flt(doc.taxable_total) > annual
		applicable = bool(over_single or over_annual)
		if not applicable:
			checks.info("TDS_THRESHOLD", f"TDS {section} not deducted: below threshold (year to date {flt(prior) + flt(doc.taxable_total):,.0f}).")
	if applicable:
		doc.tds_rate = rate
		doc.tds_amount = round(flt(doc.taxable_total) * rate / 100)
		checks.info("TDS_APPLIED", f"TDS {section} at {rate}% = {doc.tds_amount:,.0f}.")


def _build_invoice_journal(doc, client, party_ledger, checks, tol, is_purchase):
	lines = []

	def add(ledger, amount, party=None, narration=None):
		amount = flt(amount, 2)
		if not amount:
			return
		lines.append({"ledger": ledger, "amount": amount, "party": party, "narration": narration})

	# signed amounts: positive = debit for a purchase style document
	sign = 1 if is_purchase else -1
	if doc.packet_type in REVERSED:
		sign = -sign

	for it in doc.get("items") or []:
		add(it.ledger, sign * flt(it.taxable_value), narration=it.description)

	tax_side = "input" if is_purchase else "output"
	for head in ("cgst", "sgst", "igst"):
		amt = flt(doc.get(f"{head}_total"))
		if not amt:
			continue
		ledger = client.get(f"{tax_side}_{head}_ledger")
		if not ledger:
			checks.error("LEDGER_SETUP", f"{tax_side.title()} {head.upper()} ledger not set on the client.")
		add(ledger, sign * amt, narration=f"{head.upper()}")
		if doc.reverse_charge and is_purchase:
			add(client.get(f"output_{head}_ledger"), -sign * amt, narration=f"RCM {head.upper()} payable")

	if flt(doc.round_off):
		if not client.round_off_ledger:
			checks.error("LEDGER_SETUP", "Round off ledger not set on the client.")
		add(client.round_off_ledger, sign * flt(doc.round_off), narration="Round off")

	if flt(doc.tds_amount):
		if not client.tds_payable_ledger:
			checks.error("LEDGER_SETUP", "TDS payable ledger not set on the client.")
		add(client.tds_payable_ledger, -sign * flt(doc.tds_amount), narration=f"TDS {doc.tds_section}")

	# if the printed total does not tie, book on the computed total so the only
	# error shown is TOTAL_MISMATCH (not a second, derived imbalance)
	base_total = flt(doc.document_total) if abs(flt(doc.document_total) - flt(doc.computed_total) - flt(doc.round_off)) <= tol else flt(doc.computed_total)
	party_amount = base_total - flt(doc.tds_amount)
	doc.net_payable = flt(party_amount, 2)
	add(party_ledger, -sign * party_amount, party=doc.party, narration=doc.document_no)

	doc.set("lines", [])
	for ln in lines:
		doc.append(
			"lines",
			{
				"ledger": ln["ledger"],
				"debit": ln["amount"] if ln["amount"] > 0 else 0,
				"credit": -ln["amount"] if ln["amount"] < 0 else 0,
				"party": ln["party"],
				"narration": ln["narration"],
			},
		)
	_balance(doc, checks, tol)


def _manual_jv(doc, checks, tol):
	if not doc.get("lines"):
		checks.error("REQUIRED", "Enter the journal lines.")
	for i, ln in enumerate(doc.get("lines") or [], start=1):
		if not ln.ledger:
			ledger, source = suggest_ledger(doc.client, ln.party, ln.narration)
			if ledger:
				ln.ledger = ledger
			else:
				checks.error("UNCODED", f"Journal line {i}: ledger missing.")
		if flt(ln.debit) and flt(ln.credit):
			checks.error("JV_LINE", f"Journal line {i}: both debit and credit entered.")
	doc.document_total = sum(flt(ln.debit) for ln in doc.get("lines") or [])
	_balance(doc, checks, tol)


def _balance(doc, checks, tol):
	doc.total_debit = flt(sum(flt(ln.debit) for ln in doc.get("lines") or []), 2)
	doc.total_credit = flt(sum(flt(ln.credit) for ln in doc.get("lines") or []), 2)
	if abs(doc.total_debit - doc.total_credit) > 0.009:
		checks.error("UNBALANCED", f"Journal does not balance: debit {doc.total_debit:,.2f}, credit {doc.total_credit:,.2f}.")
