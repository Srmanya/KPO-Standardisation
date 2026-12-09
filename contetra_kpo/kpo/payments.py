"""Accounts payable back end: open items, ageing, payment batches and bank files.

Flow: the team uploads the bill wise payables report from the client ERP
(open items), proposes a batch of bills to pay, a Project Owner reviews it,
the system writes the bank's bulk upload file, the team uploads it to the
bank, the client approves it in the bank portal, and the bank status file
(or a manual mark) records what was paid. Paid lines become Payment entries
that go to the client ERP through the normal export.
"""
import re

import frappe
from frappe.utils import add_days, cint, date_diff, flt, getdate, now_datetime, nowdate

from contetra_kpo.kpo import gst
from contetra_kpo.kpo.engine import Checks
from contetra_kpo.kpo.files import records, rows_from_attachment, to_amount, to_date

AP_SYNONYMS = {
	"party": ["Party", "Party Name", "Supplier", "Supplier Name", "Vendor", "Vendor Name", "Ledger", "Name"],
	"party_code": ["Party Code", "Supplier Code", "Vendor Code", "Vendor No", "Supplier No"],
	"bill_no": ["Bill No", "Bill Number", "Invoice No", "Invoice Number", "Ref No", "Reference", "Ref. No.", "Document No", "Voucher No", "Bill Ref"],
	"bill_date": ["Bill Date", "Invoice Date", "Date", "Document Date", "Posting Date"],
	"due_date": ["Due Date", "Due On", "Due"],
	"amount": ["Bill Amount", "Invoice Amount", "Opening Amount", "Original Amount", "Amount"],
	"outstanding": ["Pending Amount", "Outstanding", "Outstanding Amount", "Balance", "Balance Due", "Closing Amount", "Pending", "Remaining Amount"],
	"item_type": ["Type", "Document Type", "Voucher Type", "Vch Type"],
}

STATUS_FLOW = ["Draft", "Exceptions", "Checked", "Ready for Review", "Approved", "Uploaded to Bank", "Partly Paid", "Paid", "Cancelled"]
EDITABLE = {"Draft", "Exceptions", "Checked"}
RTGS_MIN = 200000  # RTGS is for ₹2 lakh and above
IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")


# ---------------------------------------------------------------- open items

def _signed(v):
	"""Tally shows 12,000 Cr for a payable bill and 5,000 Dr for an advance."""
	s = str(v or "").strip().upper()
	amt = abs(to_amount(v))
	return -amt if s.endswith("DR") else amt if s.endswith("CR") else to_amount(v)


def _item_type(raw, outstanding):
	t = (raw or "").lower()
	if "advance" in t or "payment" in t:
		return "Advance"
	if "debit note" in t:
		return "Debit Note"
	if "on account" in t:
		return "On Account"
	return "Bill" if outstanding >= 0 else "Advance"


def party_index(client):
	idx = {}
	for p in frappe.get_all("KPO Party", filters={"client": client, "party_type": "Supplier"}, fields=["name", "party_name", "party_code", "credit_days"]):
		idx[p.party_name.strip().lower()] = p
		if p.party_code:
			idx["code::" + p.party_code.strip().lower()] = p
	return idx


def due_date_for(bill_date, party):
	if not bill_date:
		return None
	return add_days(bill_date, cint(party.get("credit_days")) if party and party.get("credit_days") else 30)


def msme_limit(party):
	"""Days within which a micro or small supplier must be paid: agreed days capped at 45, or 15 when none agreed."""
	if not party or not party.get("msme_registered") or party.get("msme_category") == "Medium":
		return None
	days = cint(party.get("credit_days"))
	return min(days, 45) if days else 15


def load_open_items(client, file_url, as_of=None):
	"""Replaces the client's open payables with the uploaded bill wise report."""
	as_of = getdate(as_of or nowdate())
	rows = records(rows_from_attachment(file_url), AP_SYNONYMS, ["party", "outstanding"])
	parties = party_index(client)
	held = {
		(h.party_name.lower(), gst.normalise_invoice_no(h.bill_no)): h.hold_reason
		for h in frappe.get_all("KPO AP Item", filters={"client": client, "on_hold": 1}, fields=["party_name", "bill_no", "hold_reason"])
	}
	frappe.db.delete("KPO AP Item", {"client": client})
	n, unknown, total = 0, set(), 0.0
	current = None
	for r in rows:
		name = str(r.get("party") or "").strip()
		out = _signed(r.get("outstanding"))
		# Tally style reports put the party on a header row and bills under it
		if name and not r.get("bill_no") and not out:
			current = name
			continue
		name = name or current
		if not name or name.lower() in ("total", "grand total") or not out:
			continue
		p = parties.get(name.lower()) or parties.get("code::" + str(r.get("party_code") or "").strip().lower())
		if not p:
			unknown.add(name)
		bill_date = to_date(r.get("bill_date"))
		due = to_date(r.get("due_date")) or due_date_for(bill_date, p)
		bill_no = str(r.get("bill_no") or "").strip()
		doc = frappe.get_doc({
			"doctype": "KPO AP Item",
			"client": client,
			"party": p.name if p else None,
			"party_name": p.party_name if p else name,
			"item_type": _item_type(r.get("item_type"), out),
			"bill_no": bill_no,
			"bill_date": bill_date,
			"due_date": due,
			"amount": abs(to_amount(r.get("amount"))) or abs(out),
			"outstanding": out,
			"as_of_date": as_of,
		})
		key = ((p.party_name if p else name).lower(), gst.normalise_invoice_no(bill_no))
		if key in held:
			doc.on_hold, doc.hold_reason = 1, held[key]
		doc.packet = _find_packet(client, doc)
		doc.insert(ignore_permissions=True)
		n += 1
		total += out
	frappe.db.set_value("KPO Client", client, {"ap_as_of": as_of, "ap_file": file_url}, update_modified=False) if frappe.get_meta("KPO Client").has_field("ap_as_of") else None
	return {"items": n, "total": total, "unknown_parties": sorted(unknown), "as_of": str(as_of)}


def _find_packet(client, item):
	if not (item.party and item.bill_no):
		return None
	norm = gst.normalise_invoice_no(item.bill_no)
	for p in frappe.get_all("KPO Packet", filters={"client": client, "party": item.party, "packet_type": "Purchase Invoice"}, fields=["name", "document_no"]):
		if gst.normalise_invoice_no(p.document_no) == norm:
			return p.name
	return None


def _parties(client):
	return {
		p.name: p
		for p in frappe.get_all(
			"KPO Party",
			filters={"client": client},
			fields=["name", "party_name", "party_code", "msme_registered", "msme_category", "credit_days", "beneficiary_name", "bank_account_no", "ifsc", "bank_verified", "bank_changed_on", "erp_status", "party_ledger"],
		)
	}


def in_flight(client, exclude=None):
	"""Amount already proposed per open item in batches not yet paid or cancelled."""
	out = {}
	for b in frappe.get_all("KPO Payment Batch", filters={"client": client, "status": ["not in", ["Paid", "Cancelled"]], "name": ["!=", exclude or ""]}, pluck="name"):
		for ln in frappe.get_all("KPO Payment Line", filters={"parent": b, "parenttype": "KPO Payment Batch", "line_status": ["!=", "Failed"]}, fields=["ap_item", "pay_amount"]):
			if ln.ap_item:
				out[ln.ap_item] = out.get(ln.ap_item, 0) + flt(ln.pay_amount)
	return out


def ageing(client, as_of=None):
	as_of = getdate(as_of or nowdate())
	parties = _parties(client)
	flight = in_flight(client)
	buckets = ["Not due", "0-30", "31-60", "61-90", "Over 90"]
	by_party, totals, msme_breaches, rows = {}, dict.fromkeys(buckets, 0.0), [], []
	items = frappe.get_all("KPO AP Item", filters={"client": client}, fields=["*"], order_by="due_date asc")
	for it in items:
		p = parties.get(it.party) or {}
		od = date_diff(as_of, it.due_date) if it.due_date else 0
		b = "Not due" if od <= 0 else "0-30" if od <= 30 else "31-60" if od <= 60 else "61-90" if od <= 90 else "Over 90"
		limit = msme_limit(p)
		msme_due = add_days(it.bill_date, limit) if limit and it.bill_date else None
		msme_late = bool(msme_due and it.outstanding > 0 and getdate(msme_due) < as_of)
		row = dict(it, bucket=b, days_overdue=max(od, 0), msme=bool(p.get("msme_registered")), msme_due=msme_due, msme_late=msme_late,
			proposed=flt(flight.get(it.name)), bank_ready=bool(p.get("bank_verified")))
		rows.append(row)
		if it.outstanding > 0:
			totals[b] += flt(it.outstanding)
		g = by_party.setdefault(it.party_name, {"party": it.party, "party_name": it.party_name, "msme": row["msme"], "total": 0.0, "advance": 0.0, **dict.fromkeys(buckets, 0.0)})
		if it.outstanding > 0:
			g[b] += flt(it.outstanding)
			g["total"] += flt(it.outstanding)
		else:
			g["advance"] += -flt(it.outstanding)
		if msme_late:
			msme_breaches.append(row)
	payable = sum(flt(i.outstanding) for i in items if i.outstanding > 0)
	return {
		"as_of": str(as_of),
		"buckets": buckets,
		"totals": totals,
		"payable": payable,
		"advances": -sum(flt(i.outstanding) for i in items if i.outstanding < 0),
		"overdue": sum(v for k, v in totals.items() if k != "Not due"),
		"msme_breaches": msme_breaches,
		"msme_breach_amount": sum(flt(r["outstanding"]) for r in msme_breaches),
		"by_party": sorted(by_party.values(), key=lambda g: -g["total"]),
		"items": rows,
		"on_hold": [r for r in rows if r["on_hold"]],
		"unknown_parties": sorted({r["party_name"] for r in rows if not r["party"]}),
	}


# ---------------------------------------------------------------- batches

def _mode(amount):
	return "RTGS" if flt(amount) >= RTGS_MIN else "NEFT"


def propose(client, bank_ledger, payment_date, due_by=None, include=None, bank_balance=None):
	"""Draft batch from open bills. MSME bills that are due go first, then oldest due date."""
	due_by = getdate(due_by or payment_date)
	parties = _parties(client)
	flight = in_flight(client)
	led = frappe.db.get_value("KPO Ledger", bank_ledger, ["client", "ledger_type", "bank_account_no"], as_dict=True)
	if not led or led.client != client:
		frappe.throw("Pick a bank ledger of this client.")
	b = frappe.get_doc({
		"doctype": "KPO Payment Batch", "client": client, "bank_ledger": bank_ledger, "payment_date": payment_date,
		"due_by": due_by, "debit_account_no": led.bank_account_no, "bank_balance": flt(bank_balance) or None,
		"prepared_by": frappe.session.user,
	})
	tmpl = frappe.get_all("KPO Export Template", filters={"row_level": "Bank Payment", "client": client}, pluck="name", limit=1) or \
		frappe.get_all("KPO Export Template", filters={"row_level": "Bank Payment", "client": ["is", "not set"]}, pluck="name", order_by="is_starter asc", limit=1)
	b.bank_template = tmpl[0] if tmpl else None
	filters = {"client": client, "outstanding": [">", 0], "on_hold": 0, "item_type": "Bill"}
	if include:
		filters["name"] = ["in", include]
	items = frappe.get_all("KPO AP Item", filters=filters, fields=["*"])
	chosen = []
	for it in items:
		p = parties.get(it.party) or {}
		limit = msme_limit(p)
		msme_due = add_days(it.bill_date, limit) if limit and it.bill_date else None
		due = min(filter(None, [getdate(it.due_date) if it.due_date else None, getdate(msme_due) if msme_due else None]), default=None)
		if not include and (not due or due > due_by):
			continue
		left = flt(it.outstanding) - flt(flight.get(it.name))
		if left <= 0.009:
			continue
		chosen.append((0 if msme_due else 1, due or getdate(nowdate()), it, p, left))
	chosen.sort(key=lambda x: (x[0], x[1]))
	for _, due, it, p, left in chosen:
		b.append("lines", {
			"party": it.party, "party_name": it.party_name, "ap_item": it.name, "bill_no": it.bill_no, "bill_date": it.bill_date,
			"due_date": it.due_date, "outstanding": it.outstanding, "pay_amount": flt(left, 2), "msme": cint(p.get("msme_registered")),
		})
	b.insert()
	return b


def refresh_lines(b):
	parties = _parties(b.client)
	for ln in b.lines:
		p = parties.get(ln.party) or {}
		ln.party_name = ln.party_name or p.get("party_name")
		ln.beneficiary_name = p.get("beneficiary_name")
		ln.bank_account_no = p.get("bank_account_no")
		ln.ifsc = p.get("ifsc")
		ln.msme = cint(p.get("msme_registered"))
		if not ln.payment_mode or ln.payment_mode in ("NEFT", "RTGS"):
			ln.payment_mode = _mode(ln.pay_amount)


def run_checks(b):
	"""Every rule that stops money going to the wrong place, twice, or late."""
	checks = Checks(b.get("checks") or [])
	parties = _parties(b.client)
	flight = in_flight(b.client, exclude=b.name)
	items = {i.name: i for i in frappe.get_all("KPO AP Item", filters={"client": b.client}, fields=["*"])}
	if not b.lines:
		checks.error("REQUIRED", "No bills in this batch.")
	c = frappe.db.get_value("KPO Client", b.client, ["ap_as_of", "snapshot_max_days", "erp_system"], as_dict=True)
	max_days = cint(c.snapshot_max_days) or 2
	if not c.ap_as_of:
		checks.error("STALE_PAYABLES", f"Open payables have not been loaded from {c.erp_system}. Upload the bill wise payables report first.")
	elif date_diff(nowdate(), c.ap_as_of) > max_days:
		checks.error("STALE_PAYABLES", f"Open payables are as of {frappe.utils.formatdate(c.ap_as_of)}, more than {max_days} days old. Bills may have been paid in {c.erp_system} since. Upload a fresh payables report.")
	led = frappe.db.get_value("KPO Ledger", b.bank_ledger, ["ledger_type", "client"], as_dict=True) or {}
	if led.get("client") != b.client:
		checks.error("BANK_LEDGER", "Bank ledger does not belong to this client.")
	elif led.get("ledger_type") != "Bank":
		checks.warn("BANK_LEDGER", "The pay from ledger is not marked as a Bank ledger.")
	if not b.debit_account_no:
		checks.warn("DEBIT_ACCOUNT", "Debit account number is blank. Most bank files need it; add it on the bank ledger.")
	if not b.bank_template:
		checks.error("BANK_FORMAT", "Pick the bank file format (an export template with one row per Bank Payment).")
	if b.payment_date and getdate(b.payment_date) < getdate(nowdate()) and b.status in EDITABLE:
		checks.error("PAST_DATE", "Payment date is in the past.")

	seen = {}
	recent = _recent_paid(b.client, b.payment_date or nowdate())
	party_adv = {}
	for i in items.values():
		if flt(i.outstanding) < 0 and i.party:
			party_adv[i.party] = party_adv.get(i.party, 0) + -flt(i.outstanding)
	in_batch = {ln.ap_item for ln in b.lines if ln.ap_item}
	not_here = []
	for n, ln in enumerate(b.lines, start=1):
		tag = f"Line {n} ({ln.party_name or 'no supplier'} {ln.bill_no or ''})".strip()
		p = parties.get(ln.party)
		if not p:
			checks.error("PARTY", f"{tag}: supplier is not in the master. Add the supplier with bank details first.")
			continue
		if p.erp_status == "To create in ERP":
			checks.error("PARTY_NOT_IN_ERP", f"{tag}: supplier was added in the Workbench and is not in {c.erp_system} yet. Create it there and reload the supplier list.")
		if not (p.bank_account_no and p.ifsc and p.beneficiary_name):
			checks.error("BANK_DETAILS", f"{tag}: bank details missing in the {c.erp_system} supplier master. Add them there and reload the supplier list.")
		elif not IFSC_RE.match(p.ifsc or ""):
			checks.error("IFSC", f"{tag}: IFSC {p.ifsc} is not valid. Correct it in {c.erp_system}.")
		elif not p.bank_verified:
			why = f"changed in {c.erp_system} on {frappe.utils.format_datetime(p.bank_changed_on, 'dd MMM yyyy')}" if p.bank_changed_on else "not verified yet"
			checks.error("BANK_UNVERIFIED", f"{tag}: bank details {why}. A Project Owner must verify them against a cancelled cheque or bank letter.")
		if flt(ln.pay_amount) <= 0:
			checks.error("AMOUNT", f"{tag}: payment amount must be more than zero.")
		it = items.get(ln.ap_item)
		if ln.ap_item and not it:
			checks.error("NOT_OPEN", f"{tag}: bill is no longer in the open payables. It may already be paid; refresh open items.")
		elif it:
			if it.on_hold:
				checks.error("ON_HOLD", f"{tag}: bill is on hold ({it.hold_reason or 'no reason given'}).")
			if flt(ln.pay_amount) - flt(it.outstanding) > 0.009:
				checks.error("OVER_PAY", f"{tag}: paying {ln.pay_amount:,.2f} against outstanding {it.outstanding:,.2f}.")
			if flt(flight.get(it.name)) + flt(ln.pay_amount) - flt(it.outstanding) > 0.009:
				checks.error("DUPLICATE_PAYMENT", f"{tag}: the same bill is already in another batch for {flight[it.name]:,.2f}.")
			if not it.packet:
				not_here.append(ln.bill_no or tag)
		key = (ln.party, gst.normalise_invoice_no(ln.bill_no))
		if ln.bill_no and key in seen:
			checks.error("DUPLICATE_LINE", f"{tag}: same bill appears twice in this batch (line {seen[key]}).")
		seen[key] = n
		for r in recent.get(ln.party, []):
			if abs(flt(r.pay_amount) - flt(ln.pay_amount)) < 0.01:
				checks.warn("RECENT_SAME_AMOUNT", f"{tag}: {ln.pay_amount:,.2f} was paid to this supplier on {r.paid_on} ({r.parent}). Make sure this is not a repeat.")
				break
		if party_adv.get(ln.party):
			checks.warn("ADVANCE_OPEN", f"{tag}: supplier has {party_adv[ln.party]:,.2f} in advances or debit notes not adjusted. Adjust before paying.")
			party_adv[ln.party] = 0
		if _not_in_2b(b.client, ln):
			checks.warn("NOT_IN_2B", f"{tag}: bill not in GSTR 2B yet, so input tax credit is at risk. Consider holding the GST portion.")
		if ln.payment_mode == "RTGS" and flt(ln.pay_amount) < RTGS_MIN:
			checks.error("MODE", f"{tag}: RTGS needs ₹2,00,000 or more. Use NEFT.")

	if not_here:
		checks.info("NOT_BOOKED_HERE", f"{len(not_here)} bill(s) were booked outside the KPO Workbench ({', '.join(not_here[:6])}{' …' if len(not_here) > 6 else ''}). They come from the ERP payables report, so they are booked there.")

	# MSME suppliers past their limit that are left out of this batch
	as_of = getdate(b.payment_date or nowdate())
	for i in items.values():
		p = parties.get(i.party) or {}
		limit = msme_limit(p)
		if limit and flt(i.outstanding) > 0 and i.bill_date and i.name not in in_batch and not flight.get(i.name) and not i.on_hold:
			due = getdate(add_days(i.bill_date, limit))
			if due <= as_of:
				checks.warn("MSME_LEFT_OUT", f"MSME bill {i.bill_no} of {i.party_name} ({i.outstanding:,.2f}) is past its {limit} day limit and not in this batch. Interest under the MSMED Act and a tax disallowance at year end apply if it stays unpaid.")

	total = flt(sum(flt(ln.pay_amount) for ln in b.lines), 2)
	if flt(b.bank_balance) and total > flt(b.bank_balance):
		checks.error("BALANCE", f"Batch total {total:,.2f} is more than the available balance {flt(b.bank_balance):,.2f}.")
	b.set("checks", [])
	for r in checks.rows:
		b.append("checks", r)
	b.total_amount = total
	b.line_count = len(b.lines)
	b.error_count = sum(1 for r in checks.rows if r["severity"] == "Error" and not r.get("overridden"))
	b.warning_count = sum(1 for r in checks.rows if r["severity"] == "Warning")
	if b.status in EDITABLE:
		b.status = "Exceptions" if b.error_count else "Checked"


def _recent_paid(client, as_of):
	out = {}
	start = add_days(as_of, -30)
	for bname in frappe.get_all("KPO Payment Batch", filters={"client": client, "status": ["in", ["Paid", "Partly Paid", "Uploaded to Bank", "Approved"]]}, pluck="name"):
		for ln in frappe.get_all("KPO Payment Line", filters={"parent": bname, "parenttype": "KPO Payment Batch", "line_status": ["!=", "Failed"]}, fields=["party", "pay_amount", "parent"]):
			ln.paid_on = frappe.db.get_value("KPO Payment Batch", bname, "payment_date")
			if ln.paid_on and getdate(ln.paid_on) >= getdate(start):
				out.setdefault(ln.party, []).append(ln)
	return out


def _not_in_2b(client, ln):
	if not ln.bill_no or not ln.party:
		return False
	gstin = frappe.db.get_value("KPO Party", ln.party, "gstin")
	if not gstin:
		return False
	rows = frappe.db.sql(
		"""select l.invoice_no, l.status from `tabKPO GST Reco Line` l join `tabKPO GST Reconciliation` r on r.name = l.parent
		where r.client = %s and l.supplier_gstin = %s order by r.modified desc""",
		(client, gstin), as_dict=True,
	)
	norm = gst.normalise_invoice_no(ln.bill_no)
	for r in rows:
		if gst.normalise_invoice_no(r.invoice_no) == norm:
			return r.status == "Missing in 2B"
	return False


# ---------------------------------------------------------------- bank file

def bank_rows(b):
	code = {p.name: p.party_code for p in frappe.get_all("KPO Party", filters={"client": b.client}, fields=["name", "party_code"])}
	for n, ln in enumerate(b.lines, start=1):
		if ln.line_status == "Failed":
			continue
		yield {
			"pay_batch_id": b.name,
			"pay_reference": f"{b.name}-{n}",
			"pay_mode": ln.payment_mode or _mode(ln.pay_amount),
			"pay_date": b.payment_date,
			"pay_amount": ln.pay_amount,
			"pay_debit_account": b.debit_account_no,
			"pay_beneficiary": ln.beneficiary_name,
			"pay_account": ln.bank_account_no,
			"pay_ifsc": ln.ifsc,
			"pay_party_code": code.get(ln.party),
			"pay_party_name": ln.party_name,
			"pay_bills": ln.bill_no,
			"pay_narration": f"Payment {ln.bill_no or ''}".strip()[:30],
			"pay_client_code": b.client,
		}


def bank_table(template, b):
	from contetra_kpo.kpo.canonical import kind_of
	from contetra_kpo.kpo.exporter import _fmt

	t = frappe.get_doc("KPO Export Template", template) if isinstance(template, str) else template
	header = [c.column_header for c in t.fields]
	data = []
	for row in bank_rows(b):
		out = []
		for c in t.fields:
			if c.source_field == "__fixed__":
				out.append(c.fixed_value or "")
			elif c.source_field == "__blank__":
				out.append("")
			else:
				out.append(_fmt(row.get(c.source_field), kind_of(c.source_field), c.transform, t.date_format))
		data.append(out)
	return header, data


def write_bank_file(b):
	from contetra_kpo.kpo.exporter import to_file_bytes
	from contetra_kpo.kpo.files import save_file

	t = frappe.get_doc("KPO Export Template", b.bank_template)
	header, data = bank_table(t, b)
	content, ext = to_file_bytes(t, header, data)
	return save_file("KPO Payment Batch", b.name, f"{b.name} bank file.{ext}", content, "bank_file")


# ---------------------------------------------------------------- results

RESPONSE_SYNONYMS = {
	"reference": ["Customer Reference", "Payment Reference", "Reference", "Ref No", "Customer Ref No", "Transaction Reference", "Remarks"],
	"account": ["Beneficiary Account No", "Beneficiary Account", "Account No", "Credit Account", "Bene Account No"],
	"amount": ["Amount", "Transaction Amount", "Payment Amount", "Txn Amount"],
	"status": ["Status", "Transaction Status", "Payment Status"],
	"utr": ["UTR", "UTR No", "UTR Number", "Bank Reference", "Bank Ref No"],
}


def apply_response(b, file_url=None, all_paid=False, utrs=None):
	"""Marks lines paid or failed from the bank's status file, or all paid by hand."""
	utrs = utrs or {}
	if all_paid:
		for n, ln in enumerate(b.lines, start=1):
			if ln.line_status == "Proposed":
				ln.line_status = "Paid"
				ln.utr = utrs.get(str(n)) or ln.utr
		return
	rows = records(rows_from_attachment(file_url), RESPONSE_SYNONYMS, ["amount", "status"])
	refs = {f"{b.name}-{n}": ln for n, ln in enumerate(b.lines, start=1)}
	for r in rows:
		ln = refs.get(str(r.get("reference") or "").strip())
		if not ln:
			acct = re.sub(r"\s", "", str(r.get("account") or ""))
			amt = flt(to_amount(r.get("amount")), 2)
			ln = next((l for l in b.lines if l.line_status == "Proposed" and l.bank_account_no == acct and flt(l.pay_amount, 2) == amt), None)
		if not ln:
			continue
		st = str(r.get("status") or "").lower()
		ok = any(w in st for w in ("success", "paid", "processed", "complete", "executed", "settled"))
		bad = any(w in st for w in ("fail", "reject", "return", "cancel"))
		if ok:
			ln.line_status, ln.utr = "Paid", str(r.get("utr") or ln.utr or "").strip()
		elif bad:
			ln.line_status, ln.remark = "Failed", str(r.get("status"))[:140]


def book_payments(b):
	"""One Payment entry per paid line, approved on the strength of the batch review."""
	parties = _parties(b.client)
	made = []
	for ln in b.lines:
		if ln.line_status != "Paid" or ln.packet:
			continue
		p = parties.get(ln.party) or {}
		pk = frappe.get_doc({
			"doctype": "KPO Packet",
			"client": b.client,
			"packet_type": "Payment",
			"source": "Payment Batch",
			"party": ln.party,
			"party_name": ln.party_name,
			"document_no": ln.utr or f"{b.name} {ln.idx}",
			"document_date": b.paid_on or b.payment_date,
			"posting_date": b.paid_on or b.payment_date,
			"narration": f"Paid {ln.bill_no or ''} by {ln.payment_mode} {ln.utr or ''} ({b.name})".replace("  ", " ").strip(),
			"lines": [
				{"ledger": p.get("party_ledger"), "party": ln.party, "debit": ln.pay_amount, "narration": f"Against {ln.bill_no}"},
				{"ledger": b.bank_ledger, "credit": ln.pay_amount, "narration": ln.utr or b.name},
			],
		})
		pk.flags.ignore_permissions = True
		pk.insert()
		pk.db_set({"status": "Approved" if not pk.error_count else pk.status, "maker": b.prepared_by, "checker": b.approved_by, "approved_on": now_datetime()})
		ln.packet = pk.name
		made.append(pk.name)
		if ln.ap_item and frappe.db.exists("KPO AP Item", ln.ap_item):
			left = flt(frappe.db.get_value("KPO AP Item", ln.ap_item, "outstanding")) - flt(ln.pay_amount)
			if left <= 0.009:
				frappe.delete_doc("KPO AP Item", ln.ap_item, ignore_permissions=True, force=True)
				ln.ap_item = None
			else:
				frappe.db.set_value("KPO AP Item", ln.ap_item, "outstanding", left)
	return made
