"""Standard upload format: one row per invoice line. Rows sharing Party + Document No
become one packet. This is how staff key or paste invoices in volume while AI is off."""
import io

import frappe
from frappe.utils import flt

from contetra_kpo.kpo.files import records, rows_from_attachment, to_amount, to_date

COLUMNS = [
	("party_name", "Party Name", True),
	("party_gstin", "Party GSTIN", False),
	("document_no", "Document No", True),
	("document_date", "Document Date", True),
	("posting_date", "Posting Date", False),
	("place_of_supply", "Place of Supply Code", False),
	("description", "Description", False),
	("hsn_sac", "HSN SAC", False),
	("qty", "Qty", False),
	("rate", "Rate", False),
	("taxable_value", "Taxable Value", True),
	("gst_rate", "GST Rate", False),
	("cgst", "CGST", False),
	("sgst", "SGST", False),
	("igst", "IGST", False),
	("ledger", "Ledger Name", False),
	("cost_centre", "Cost Centre", False),
	("document_total", "Document Total", False),
	("tds_section", "TDS Section", False),
	("reverse_charge", "Reverse Charge Y/N", False),
	("narration", "Narration", False),
]
SYNONYMS = {k: [label] for k, label, _ in COLUMNS}
SYNONYMS["party_name"] += ["Supplier Name", "Vendor Name", "Customer Name", "Party"]
SYNONYMS["document_no"] += ["Invoice No", "Bill No", "Invoice Number"]
SYNONYMS["document_date"] += ["Invoice Date", "Bill Date", "Date"]
SYNONYMS["party_gstin"] += ["GSTIN", "Supplier GSTIN"]
SYNONYMS["hsn_sac"] += ["HSN/SAC", "HSN"]
SYNONYMS["gst_rate"] += ["GST %", "Tax Rate"]
SYNONYMS["ledger"] += ["Ledger", "Account"]


@frappe.whitelist()
def download_format():
	from openpyxl import Workbook
	from openpyxl.styles import Font, PatternFill

	wb = Workbook()
	ws = wb.active
	ws.title = "Upload"
	ws.append([label for _, label, _ in COLUMNS])
	for i, (_, _, req) in enumerate(COLUMNS, start=1):
		cell = ws.cell(row=1, column=i)
		cell.font = Font(bold=True)
		if req:
			cell.fill = PatternFill("solid", fgColor="FFC000")
		ws.column_dimensions[cell.column_letter].width = 18
	notes = wb.create_sheet("Notes")
	for line in [
		"Gold columns are mandatory.",
		"One row per invoice line. Rows with the same Party Name and Document No become one packet.",
		"Party Name must match the party master for the client exactly (or use Party GSTIN).",
		"Ledger Name is optional: if blank the rules engine codes it from playbook rules.",
		"Leave CGST/SGST/IGST blank to let the engine compute tax from GST Rate.",
		"Dates: dd-mm-yyyy, dd/mm/yyyy or yyyy-mm-dd.",
	]:
		notes.append([line])
	buf = io.BytesIO()
	wb.save(buf)
	frappe.response["filename"] = "KPO Standard Upload Format.xlsx"
	frappe.response["filecontent"] = buf.getvalue()
	frappe.response["type"] = "binary"


def process(doc):
	required = [k for k, _, req in COLUMNS if req]
	recs = records(rows_from_attachment(doc.upload_file), SYNONYMS, required)
	log, groups, skipped = [], {}, 0
	party_type = "Customer" if doc.packet_type in ("Sales Invoice", "Credit Note") else (
		"Employee" if doc.packet_type == "Expense Claim" else "Supplier"
	)
	ledgers = {
		r.ledger_name.lower(): r.name
		for r in frappe.get_all("KPO Ledger", filters={"client": doc.client}, fields=["name", "ledger_name"])
	}
	parties = frappe.get_all("KPO Party", filters={"client": doc.client, "party_type": party_type}, fields=["name", "party_name", "gstin"])
	by_name = {p.party_name.lower(): p.name for p in parties}
	by_gstin = {(p.gstin or "").upper(): p.name for p in parties if p.gstin}

	for n, r in enumerate(recs, start=2):
		pname = str(r.get("party_name") or "").strip()
		gstin = str(r.get("party_gstin") or "").strip().upper()
		party = by_gstin.get(gstin) or by_name.get(pname.lower())
		if not party:
			log.append(f"Row {n}: party '{pname}' not found in {party_type} master. Skipped.")
			skipped += 1
			continue
		key = (party, str(r.get("document_no")).strip())
		groups.setdefault(key, []).append((n, r))

	created = []
	for (party, docno), rows in groups.items():
		first = rows[0][1]
		items = []
		for n, r in rows:
			ledger = None
			if r.get("ledger"):
				ledger = ledgers.get(str(r["ledger"]).strip().lower())
				if not ledger:
					log.append(f"Row {n}: ledger '{r['ledger']}' not in client chart; left for rules engine.")
			items.append(
				{
					"description": r.get("description"),
					"hsn_sac": str(r.get("hsn_sac") or "") or None,
					"qty": flt(r.get("qty")) or 1,
					"rate": to_amount(r.get("rate")),
					"taxable_value": to_amount(r.get("taxable_value")),
					"gst_rate": flt(r.get("gst_rate")),
					"cgst": to_amount(r.get("cgst")),
					"sgst": to_amount(r.get("sgst")),
					"igst": to_amount(r.get("igst")),
					"ledger": ledger,
					"cost_centre": r.get("cost_centre"),
				}
			)
		total = sum(to_amount(r.get("document_total")) for _, r in rows[:1])
		try:
			p = frappe.get_doc(
				{
					"doctype": "KPO Packet",
					"client": doc.client,
					"packet_type": doc.packet_type,
					"source": "Bulk Upload",
					"party": party,
					"party_gstin": str(first.get("party_gstin") or "").strip() or None,
					"document_no": docno,
					"document_date": to_date(first.get("document_date")),
					"posting_date": to_date(first.get("posting_date")) or to_date(first.get("document_date")),
					"place_of_supply": str(first.get("place_of_supply") or "").strip().zfill(2) if first.get("place_of_supply") else None,
					"document_total": total or None,
					"tds_section": first.get("tds_section") or None,
					"reverse_charge": 1 if str(first.get("reverse_charge") or "").upper().startswith("Y") else 0,
					"narration": first.get("narration"),
					"items": items,
				}
			)
			p.insert()
			created.append(p.name)
			log.append(f"{p.name}: {docno} ({p.status}, {p.error_count} error(s))")
		except Exception as e:
			frappe.clear_last_message()
			skipped += len(rows)
			log.append(f"Document {docno}: not created: {frappe.utils.strip_html(str(e))}")

	doc.created_count = len(created)
	doc.skipped_count = skipped
	doc.log = "\n".join(log)
	doc.status = "Processed with Errors" if skipped else "Processed"
	return created
