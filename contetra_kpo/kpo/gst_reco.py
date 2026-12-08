"""GSTR 2B against books (approved purchase packets or an uploaded purchase register)."""
import json

import frappe
from frappe.utils import date_diff, flt

from contetra_kpo.kpo import gst
from contetra_kpo.kpo.files import read_attachment, records, rows_from_bytes, rows_from_attachment, to_amount, to_date

TABLE_SYNONYMS = {
	"gstin": ["GSTIN of supplier", "Supplier GSTIN", "GSTIN", "GSTIN/UIN", "GSTIN of Supplier", "Party GSTIN"],
	"name": ["Trade/Legal name", "Supplier Name", "Party Name", "Legal Name", "Trade Name", "Name"],
	"invoice_no": ["Invoice number", "Invoice No", "Bill No", "Document No", "Supplier Invoice No", "Invoice Number"],
	"invoice_date": ["Invoice Date", "Invoice date", "Bill Date", "Document Date", "Date"],
	"taxable": ["Taxable Value", "Taxable Value (₹)", "Taxable Amount", "Taxable"],
	"igst": ["Integrated Tax", "Integrated Tax(₹)", "IGST", "Integrated Tax (₹)"],
	"cgst": ["Central Tax", "Central Tax(₹)", "CGST", "Central Tax (₹)"],
	"sgst": ["State/UT Tax", "State/UT tax(₹)", "SGST", "State/UT Tax (₹)", "State Tax"],
}


def parse_2b(file_url):
	name, content = read_attachment(file_url)
	if name.lower().endswith(".json"):
		data = json.loads(content)
		root = data.get("data", data)
		docdata = root.get("docdata", root)
		out = []
		for sup in docdata.get("b2b", []):
			for inv in sup.get("inv", []):
				items = inv.get("items") or [inv]
				out.append(
					{
						"gstin": sup.get("ctin"),
						"name": sup.get("trdnm"),
						"invoice_no": inv.get("inum"),
						"invoice_date": to_date(inv.get("dt")),
						"taxable": sum(flt(i.get("txval")) for i in items),
						"tax": sum(flt(i.get("igst")) + flt(i.get("cgst")) + flt(i.get("sgst")) for i in items),
						"itc_available": inv.get("itcavl", "Y"),
					}
				)
		return out
	return _table(rows_from_bytes(name, content))


def parse_register(file_url):
	return _table(rows_from_attachment(file_url))


def _table(rows):
	out = []
	for r in records(rows, TABLE_SYNONYMS, ["gstin", "invoice_no"]):
		if not r.get("gstin"):
			continue
		out.append(
			{
				"gstin": r.get("gstin"),
				"name": r.get("name"),
				"invoice_no": str(r.get("invoice_no") or ""),
				"invoice_date": to_date(r.get("invoice_date")),
				"taxable": to_amount(r.get("taxable")),
				"tax": to_amount(r.get("igst")) + to_amount(r.get("cgst")) + to_amount(r.get("sgst")),
			}
		)
	return out


def books_from_packets(client, from_date, to_date_):
	rows = frappe.get_all(
		"KPO Packet",
		filters={
			"client": client,
			"packet_type": ["in", ["Purchase Invoice", "Debit Note"]],
			"status": ["in", ["Approved", "Exported"]],
			"reverse_charge": 0,
			"document_date": ["between", [from_date, to_date_]],
		},
		fields=["name", "packet_type", "party_gstin", "party_name", "document_no", "document_date", "taxable_total", "tax_total"],
	)
	out = []
	for p in rows:
		if not p.party_gstin:
			continue
		sign = -1 if p.packet_type == "Debit Note" else 1
		out.append(
			{
				"gstin": p.party_gstin,
				"name": p.party_name,
				"invoice_no": p.document_no,
				"invoice_date": p.document_date,
				"taxable": sign * flt(p.taxable_total),
				"tax": sign * flt(p.tax_total),
				"packet": p.name,
			}
		)
	return out


def reconcile(doc):
	if not doc.gstr2b_file:
		frappe.throw("Attach the GSTR 2B file.")
	twob = parse_2b(doc.gstr2b_file)
	if doc.books_source == "Uploaded Purchase Register":
		if not doc.purchase_register_file:
			frappe.throw("Attach the purchase register.")
		books = parse_register(doc.purchase_register_file)
	else:
		books = books_from_packets(doc.client, doc.from_date, doc.to_date)
	tol = flt(doc.tolerance) or 1
	results = match(twob, books, tol)

	doc.set("results", [])
	for r in results:
		doc.append("results", r)
	doc.itc_as_per_2b = flt(sum(flt(x["tax"]) for x in twob), 2)
	doc.itc_as_per_books = flt(sum(flt(x["tax"]) for x in books), 2)
	doc.itc_matched = flt(sum(flt(r["gstr2b_tax"]) for r in results if r["status"] == "Matched"), 2)
	counts = {}
	for r in results:
		counts[r["status"]] = counts.get(r["status"], 0) + 1
	doc.matched_count = counts.get("Matched", 0)
	doc.mismatch_count = counts.get("Mismatch", 0) + counts.get("Probable Match", 0)
	doc.missing_in_2b_count = counts.get("Missing in 2B", 0)
	doc.missing_in_books_count = counts.get("Missing in Books", 0)


def match(twob, books, tol=1.0):
	for x in twob + books:
		x["gstin"] = gst.normalise_gstin(x["gstin"])
		x["key"] = (x["gstin"], gst.normalise_invoice_no(x["invoice_no"]))
		x["used"] = False

	results = []
	book_index = {}
	for b in books:
		book_index.setdefault(b["key"], []).append(b)

	def row(t, b, status, remarks=""):
		src = t or b
		return {
			"supplier_gstin": src["gstin"],
			"supplier_name": (t or {}).get("name") or (b or {}).get("name"),
			"invoice_no": src["invoice_no"],
			"invoice_date": src.get("invoice_date"),
			"books_taxable": flt(b["taxable"], 2) if b else 0,
			"books_tax": flt(b["tax"], 2) if b else 0,
			"gstr2b_taxable": flt(t["taxable"], 2) if t else 0,
			"gstr2b_tax": flt(t["tax"], 2) if t else 0,
			"difference": flt((t["tax"] if t else 0) - (b["tax"] if b else 0), 2),
			"status": status,
			"remarks": remarks,
			"packet": (b or {}).get("packet"),
		}

	# pass 1: same GSTIN and invoice number
	for t in twob:
		cands = [b for b in book_index.get(t["key"], []) if not b["used"]]
		if not cands:
			continue
		b = cands[0]
		b["used"] = t["used"] = True
		ok = abs(t["tax"] - b["tax"]) <= tol and abs(t["taxable"] - b["taxable"]) <= tol
		remarks = "" if ok else "Amounts differ: check rate, credit note or partial booking."
		if t.get("itc_available") == "N":
			remarks = (remarks + " ITC not available as per 2B.").strip()
		results.append(row(t, b, "Matched" if ok else "Mismatch", remarks))

	# pass 2: same GSTIN, same amounts, date close: invoice number typed differently
	for t in twob:
		if t["used"]:
			continue
		for b in books:
			if b["used"] or b["gstin"] != t["gstin"]:
				continue
			if abs(t["tax"] - b["tax"]) <= tol and abs(t["taxable"] - b["taxable"]) <= tol:
				if t.get("invoice_date") and b.get("invoice_date") and abs(date_diff(t["invoice_date"], b["invoice_date"])) > 30:
					continue
				b["used"] = t["used"] = True
				results.append(row(t, b, "Probable Match", f"Invoice no differs: books {b['invoice_no']}, 2B {t['invoice_no']}."))
				break

	for t in twob:
		if not t["used"]:
			results.append(row(t, None, "Missing in Books", "In 2B but not booked. Chase the document or book it."))
	for b in books:
		if not b["used"]:
			results.append(row(None, b, "Missing in 2B", "Booked but supplier has not filed. Hold ITC and follow up."))
	order = {"Mismatch": 0, "Probable Match": 1, "Missing in Books": 2, "Missing in 2B": 3, "Matched": 4}
	results.sort(key=lambda r: (order[r["status"]], r["supplier_gstin"] or "", r["invoice_no"] or ""))
	return results
