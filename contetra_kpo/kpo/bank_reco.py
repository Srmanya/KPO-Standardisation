"""Bank reconciliation: statement against bank book downloaded from the client ERP."""
import frappe
from frappe.utils import date_diff, flt

from contetra_kpo.kpo.files import records, rows_from_attachment, to_amount, to_date

BANK_SYNONYMS = {
	"date": ["Date", "Txn Date", "Transaction Date", "Value Date", "Tran Date", "Posting Date"],
	"description": ["Narration", "Description", "Particulars", "Remarks", "Transaction Remarks", "Details"],
	"reference": ["Chq No", "Cheque No", "Chq./Ref.No.", "Ref No", "Reference", "Cheque Number", "Ref No./Cheque No.", "Chq / Ref No"],
	"withdrawal": ["Withdrawal", "Withdrawal Amt", "Withdrawal Amount", "Debit", "Debit Amount", "Dr", "Withdrawals"],
	"deposit": ["Deposit", "Deposit Amt", "Deposit Amount", "Credit", "Credit Amount", "Cr", "Deposits"],
	"balance": ["Balance", "Closing Balance", "Running Balance"],
}

BOOK_SYNONYMS = {
	"date": ["Date", "Posting Date", "Voucher Date"],
	"voucher_no": ["Voucher No", "Vch No.", "Voucher Number", "Document No", "Vch No"],
	"particulars": ["Particulars", "Narration", "Description", "Account", "Party", "Remarks"],
	"reference": ["Cheque No", "Chq No", "Reference", "Instrument No", "Ref No", "Cheque/Ref No"],
	"debit": ["Debit", "Dr", "Receipt", "Debit Amount"],
	"credit": ["Credit", "Cr", "Payment", "Credit Amount"],
}


def load_lines(doc):
	if doc.statement_file:
		doc.set("bank_lines", [])
		for r in records(rows_from_attachment(doc.statement_file), BANK_SYNONYMS, ["date", "description"]):
			d = to_date(r.get("date"))
			w, dep = abs(to_amount(r.get("withdrawal"))), abs(to_amount(r.get("deposit")))
			if not d or not (w or dep):
				continue
			doc.append(
				"bank_lines",
				{
					"txn_date": d,
					"description": str(r.get("description") or "")[:140],
					"reference": _ref(r.get("reference")),
					"withdrawal": w,
					"deposit": dep,
					"balance": to_amount(r.get("balance")),
				},
			)
	if doc.books_file:
		doc.set("book_lines", [])
		for r in records(rows_from_attachment(doc.books_file), BOOK_SYNONYMS, ["date"]):
			d = to_date(r.get("date"))
			dr, cr = abs(to_amount(r.get("debit"))), abs(to_amount(r.get("credit")))
			if not d or not (dr or cr):
				continue
			doc.append(
				"book_lines",
				{
					"posting_date": d,
					"voucher_no": str(r.get("voucher_no") or ""),
					"particulars": str(r.get("particulars") or "")[:140],
					"reference": _ref(r.get("reference")),
					"debit": dr,
					"credit": cr,
				},
			)
	if doc.bank_lines and not flt(doc.balance_as_per_bank):
		last = doc.bank_lines[-1]
		if flt(last.balance):
			doc.balance_as_per_bank = last.balance


def _ref(v):
	if v in (None, ""):
		return ""
	s = str(v).strip()
	if s.endswith(".0"):
		s = s[:-2]
	return s.lstrip("0") or s


def match(doc):
	window = int(doc.date_window_days or 3)
	for b in doc.bank_lines:
		b.match_status, b.match_ref, b.match_rule = "Unmatched", "", ""
	for k in doc.book_lines:
		k.match_status, k.match_ref = "Unmatched", ""

	def amount_bank(b):
		return ("out", flt(b.withdrawal, 2)) if flt(b.withdrawal) else ("in", flt(b.deposit, 2))

	def amount_book(k):
		# book credit = payment out of bank, book debit = receipt into bank
		return ("out", flt(k.credit, 2)) if flt(k.credit) else ("in", flt(k.debit, 2))

	passes = [
		("Reference + amount", lambda b, k: b.reference and k.reference and b.reference == k.reference, 45, "Matched"),
		("Amount + date", lambda b, k: True, window, "Matched"),
		("Amount, wider date", lambda b, k: True, 10, "Probable"),
	]
	for rule, cond, days, status in passes:
		for b in doc.bank_lines:
			if b.match_status != "Unmatched":
				continue
			key_b = amount_bank(b)
			best, best_gap = None, None
			for k in doc.book_lines:
				if k.match_status != "Unmatched" or amount_book(k) != key_b:
					continue
				gap = abs(date_diff(b.txn_date, k.posting_date))
				if gap > days or not cond(b, k):
					continue
				if best is None or gap < best_gap:
					best, best_gap = k, gap
			if best:
				b.match_status = best.match_status = status
				b.match_ref = best.voucher_no or best.particulars[:40]
				best.match_ref = f"Bank {b.txn_date} {b.reference or ''}".strip()
				b.match_rule = rule
	summarise(doc)


def summarise(doc):
	open_b = [b for b in doc.bank_lines if b.match_status == "Unmatched"]
	open_k = [k for k in doc.book_lines if k.match_status == "Unmatched"]
	doc.deposits_not_credited = flt(sum(flt(k.debit) for k in open_k), 2)
	doc.cheques_not_presented = flt(sum(flt(k.credit) for k in open_k), 2)
	doc.bank_debits_not_in_books = flt(sum(flt(b.withdrawal) for b in open_b), 2)
	doc.bank_credits_not_in_books = flt(sum(flt(b.deposit) for b in open_b), 2)
	doc.computed_bank_balance = flt(
		flt(doc.balance_as_per_books)
		- doc.deposits_not_credited
		+ doc.cheques_not_presented
		- doc.bank_debits_not_in_books
		+ doc.bank_credits_not_in_books,
		2,
	)
	doc.difference = flt(flt(doc.balance_as_per_bank) - doc.computed_bank_balance, 2)
	doc.matched_count = sum(1 for b in doc.bank_lines if b.match_status != "Unmatched")
	doc.unmatched_bank_count = len(open_b)
	doc.unmatched_book_count = len(open_k)


def create_packets_for_bank_items(doc):
	"""Bank only items (charges, interest, direct credits) become Journal packets.
	The bank side is filled; the other side is coded from keyword rules if one fits."""
	from contetra_kpo.kpo.coding import suggest_ledger

	created = []
	for b in doc.bank_lines:
		if b.match_status != "Unmatched" or b.packet:
			continue
		amt = flt(b.withdrawal) or flt(b.deposit)
		other, _src = suggest_ledger(doc.client, None, b.description)
		bank_dr = bool(flt(b.deposit))
		p = frappe.get_doc(
			{
				"doctype": "KPO Packet",
				"client": doc.client,
				"packet_type": "Journal",
				"source": "Bank Reconciliation",
				"document_no": b.reference or None,
				"document_date": b.txn_date,
				"posting_date": b.txn_date,
				"narration": f"{b.description} (from {doc.name})",
				"lines": [
					{"ledger": doc.bank_ledger, "debit": amt if bank_dr else 0, "credit": 0 if bank_dr else amt, "narration": b.description[:140]},
					{"ledger": other, "debit": 0 if bank_dr else amt, "credit": amt if bank_dr else 0, "narration": b.description[:140]},
				],
			}
		)
		p.insert()
		b.packet = p.name
		created.append(p.name)
	return created
