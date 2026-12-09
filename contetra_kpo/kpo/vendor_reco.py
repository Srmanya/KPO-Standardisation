"""Vendor statement reconciliation: the supplier's statement against the party ledger from the client ERP.

Both sides are turned into one sign convention: positive = a bill (we owe more),
negative = a payment, debit note or credit (we owe less).
Vendor statement: their debit is our bill, their credit is our payment.
Party ledger in our books: credit is a bill, debit is a payment.
"""
import frappe
from frappe.utils import date_diff, flt

from contetra_kpo.kpo import gst
from contetra_kpo.kpo.files import records, rows_from_attachment, to_amount, to_date

SYNONYMS = {
	"date": ["Date", "Txn Date", "Document Date", "Posting Date", "Voucher Date", "Invoice Date", "Bill Date"],
	"doc_no": ["Invoice No", "Bill No", "Document No", "Doc No", "Ref No", "Reference", "Voucher No", "Vch No", "Vch No.", "Invoice Number", "Supplier Invoice No"],
	"particulars": ["Particulars", "Narration", "Description", "Details", "Remarks", "Type", "Vch Type", "Voucher Type"],
	"debit": ["Debit", "Dr", "Debit Amount"],
	"credit": ["Credit", "Cr", "Credit Amount"],
	"amount": ["Amount", "Net Amount"],
}

ACTIONS = {
	("Vendor", True): "Bill not booked: get the invoice from the vendor and book it, or dispute it.",
	("Vendor", False): "Credit or payment on vendor side not in books: get the credit note or check the payment.",
	("Books", True): "Bill in books not on vendor statement: confirm with the vendor, or check for a wrong party.",
	("Books", False): "Payment or debit note not on vendor statement: usually in transit. Share the UTR or debit note.",
}


def _load(file_url, side):
	out = []
	for r in records(rows_from_attachment(file_url), SYNONYMS, ["date"]):
		dr, cr = abs(to_amount(r.get("debit"))), abs(to_amount(r.get("credit")))
		if not (dr or cr) and r.get("amount") not in (None, ""):
			a = to_amount(r.get("amount"))
			dr, cr = (a, 0) if a > 0 else (0, -a)
		if not (dr or cr):
			continue
		part = str(r.get("particulars") or "").strip()
		if part.lower() in ("opening balance", "closing balance", "total", "grand total"):
			continue
		amt = dr - cr if side == "Vendor" else cr - dr
		out.append({"side": side, "txn_date": to_date(r.get("date")), "doc_no": str(r.get("doc_no") or "").strip(), "particulars": part[:140], "amount": flt(amt, 2)})
	return out


def load(doc):
	if not (doc.vendor_file and doc.books_file):
		frappe.throw("Attach both the vendor statement and the party ledger from the ERP.")
	lines = [l for l in _load(doc.vendor_file, "Vendor") + _load(doc.books_file, "Books") if not doc.to_date or not l["txn_date"] or l["txn_date"] <= frappe.utils.getdate(doc.to_date)]
	doc.set("lines", [])
	for l in lines:
		doc.append("lines", l)


def match(doc):
	tol = flt(doc.tolerance) or 1.0
	V = [l for l in doc.lines if l.side == "Vendor"]
	B = [l for l in doc.lines if l.side == "Books"]
	for l in doc.lines:
		l.match_status, l.match_ref, l.difference, l.action = "Unmatched", "", 0, ""

	def pair(v, b, status):
		v.match_status = b.match_status = status
		v.match_ref = f"Books {b.doc_no or b.txn_date}"
		b.match_ref = f"Vendor {v.doc_no or v.txn_date}"
		v.difference = b.difference = flt(v.amount - b.amount, 2)
		if status == "Amount difference":
			v.action = b.action = f"Same document, amounts differ by {abs(v.difference):,.2f}. Check rate, GST or TDS treatment."

	free = lambda rows: [r for r in rows if r.match_status == "Unmatched"]
	# 1. document number, same sign
	for v in V:
		if not v.doc_no:
			continue
		nv = gst.normalise_invoice_no(v.doc_no)
		for b in free(B):
			if b.doc_no and gst.normalise_invoice_no(b.doc_no) == nv and (v.amount > 0) == (b.amount > 0):
				pair(v, b, "Matched" if abs(v.amount - b.amount) <= tol else "Amount difference")
				break
	# 2. amount within a week (payments carry different references on each side)
	# 3. amount within a month, flagged as probable
	for days, status in ((7, "Matched"), (31, "Probable")):
		for v in free(V):
			best, gap = None, None
			for b in free(B):
				if abs(v.amount - b.amount) > tol:
					continue
				g = abs(date_diff(v.txn_date, b.txn_date)) if v.txn_date and b.txn_date else 999
				if g <= days and (best is None or g < gap):
					best, gap = b, g
			if best:
				pair(v, best, status)
	for l in doc.lines:
		if l.match_status == "Unmatched":
			l.match_status = "Missing in books" if l.side == "Vendor" else "Missing in vendor statement"
			l.action = ACTIONS[(l.side, l.amount > 0)]
	summarise(doc)


def summarise(doc):
	V = [l for l in doc.lines if l.side == "Vendor"]
	B = [l for l in doc.lines if l.side == "Books"]
	doc.vendor_balance = flt(sum(l.amount for l in V), 2)
	doc.books_balance = flt(sum(l.amount for l in B), 2)
	doc.difference = flt(doc.vendor_balance - doc.books_balance, 2)
	only_v = sum(l.amount for l in V if l.match_status == "Missing in books")
	only_b = sum(l.amount for l in B if l.match_status == "Missing in vendor statement")
	diffs = sum(l.difference for l in V if l.match_status in ("Amount difference", "Probable", "Matched"))
	doc.unexplained = flt(doc.difference - only_v + only_b - diffs, 2)
	doc.matched_count = sum(1 for l in V if l.match_status in ("Matched", "Probable"))
	doc.amount_diff_count = sum(1 for l in V if l.match_status == "Amount difference")
	doc.missing_in_books_count = sum(1 for l in V if l.match_status == "Missing in books")
	doc.missing_in_vendor_count = sum(1 for l in B if l.match_status == "Missing in vendor statement")
	doc.status = "Reconciled" if abs(doc.unexplained) <= (flt(doc.tolerance) or 1) else "In Progress"
