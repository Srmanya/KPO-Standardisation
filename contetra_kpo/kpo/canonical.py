"""The Contetra standard field catalogue.

Every packet, whatever the client's ERP, exposes these fields. Export
templates are just an ordered pick list of these keys with the client ERP's
column names, so a new ERP format never needs code.
"""
from frappe.utils import flt

HEADER = "Document"
ITEM = "Item"
LINE = "Journal Line"
PAYMENT = "Bank Payment"

# key: (label, level, kind)   kind: text | date | amount | number
FIELDS = {
	# document level (available in every row level)
	"packet_id": ("Packet ID", HEADER, "text"),
	"packet_type": ("Packet Type", HEADER, "text"),
	"client_code": ("Client Code", HEADER, "text"),
	"party_name": ("Party Name", HEADER, "text"),
	"party_code": ("Party Code", HEADER, "text"),
	"party_gstin": ("Party GSTIN", HEADER, "text"),
	"party_pan": ("Party PAN", HEADER, "text"),
	"party_ledger": ("Party Ledger Name", HEADER, "text"),
	"party_ledger_code": ("Party Ledger Code", HEADER, "text"),
	"document_no": ("Document No", HEADER, "text"),
	"document_date": ("Document Date", HEADER, "date"),
	"posting_date": ("Posting Date", HEADER, "date"),
	"place_of_supply": ("Place of Supply Code", HEADER, "text"),
	"place_of_supply_name": ("Place of Supply Name", HEADER, "text"),
	"reverse_charge": ("Reverse Charge (Y/N)", HEADER, "text"),
	"narration": ("Narration", HEADER, "text"),
	"taxable_total": ("Taxable Total", HEADER, "amount"),
	"cgst_total": ("CGST Total", HEADER, "amount"),
	"sgst_total": ("SGST Total", HEADER, "amount"),
	"igst_total": ("IGST Total", HEADER, "amount"),
	"tax_total": ("Tax Total", HEADER, "amount"),
	"round_off": ("Round Off", HEADER, "amount"),
	"document_total": ("Document Total", HEADER, "amount"),
	"tds_section": ("TDS Section", HEADER, "text"),
	"tds_rate": ("TDS Rate", HEADER, "number"),
	"tds_amount": ("TDS Amount", HEADER, "amount"),
	"net_payable": ("Net Payable", HEADER, "amount"),
	"maker": ("Prepared By", HEADER, "text"),
	"checker": ("Approved By", HEADER, "text"),
	# item level
	"item_no": ("Item Row No", ITEM, "number"),
	"item_description": ("Item Description", ITEM, "text"),
	"item_hsn_sac": ("HSN / SAC", ITEM, "text"),
	"item_qty": ("Quantity", ITEM, "number"),
	"item_rate": ("Rate", ITEM, "amount"),
	"item_taxable_value": ("Item Taxable Value", ITEM, "amount"),
	"item_gst_rate": ("GST Rate %", ITEM, "number"),
	"item_cgst": ("Item CGST", ITEM, "amount"),
	"item_sgst": ("Item SGST", ITEM, "amount"),
	"item_igst": ("Item IGST", ITEM, "amount"),
	"item_tax": ("Item Total Tax", ITEM, "amount"),
	"item_total": ("Item Total incl. Tax", ITEM, "amount"),
	"item_ledger": ("Item Ledger Name", ITEM, "text"),
	"item_ledger_code": ("Item Ledger Code", ITEM, "text"),
	"item_cost_centre": ("Item Cost Centre", ITEM, "text"),
	# journal line level
	"line_no": ("Line No", LINE, "number"),
	"line_ledger": ("Ledger Name", LINE, "text"),
	"line_ledger_code": ("Ledger Code", LINE, "text"),
	"line_debit": ("Debit", LINE, "amount"),
	"line_credit": ("Credit", LINE, "amount"),
	"line_amount": ("Amount (always positive)", LINE, "amount"),
	"line_signed_amount": ("Signed Amount (Dr +, Cr -)", LINE, "amount"),
	"line_dr_cr": ("Dr / Cr", LINE, "text"),
	"line_party": ("Line Party", LINE, "text"),
	"line_cost_centre": ("Line Cost Centre", LINE, "text"),
	"line_narration": ("Line Narration", LINE, "text"),
	# bank payment files (one row per payment line of a payment batch)
	"pay_batch_id": ("Payment Batch ID", PAYMENT, "text"),
	"pay_reference": ("Payment Reference", PAYMENT, "text"),
	"pay_mode": ("Payment Mode (NEFT / RTGS / IMPS / IFT)", PAYMENT, "text"),
	"pay_date": ("Payment Date", PAYMENT, "date"),
	"pay_amount": ("Payment Amount", PAYMENT, "amount"),
	"pay_debit_account": ("Debit Account No", PAYMENT, "text"),
	"pay_beneficiary": ("Beneficiary Name", PAYMENT, "text"),
	"pay_account": ("Beneficiary Account No", PAYMENT, "text"),
	"pay_ifsc": ("Beneficiary IFSC", PAYMENT, "text"),
	"pay_party_code": ("Vendor Code", PAYMENT, "text"),
	"pay_party_name": ("Vendor Name", PAYMENT, "text"),
	"pay_bills": ("Bill Numbers", PAYMENT, "text"),
	"pay_narration": ("Payment Narration", PAYMENT, "text"),
	"pay_client_code": ("Client Code", PAYMENT, "text"),
}

SPECIAL = {
	"__fixed__": ("Fixed Value", "Any", "text"),
	"__blank__": ("Blank Column", "Any", "text"),
}

LEVEL_FOR_ROW = {"Document": {HEADER}, "Item": {HEADER, ITEM}, "Journal Line": {HEADER, LINE}, "Bank Payment": {PAYMENT}}


def catalogue(row_level=None):
	allowed = LEVEL_FOR_ROW.get(row_level, {HEADER, ITEM, LINE, PAYMENT})
	return [
		{"key": k, "label": v[0], "level": v[1], "kind": v[2]}
		for k, v in FIELDS.items()
		if v[1] in allowed
	] + [{"key": k, "label": v[0], "level": v[1], "kind": v[2]} for k, v in SPECIAL.items()]


def kind_of(key):
	return (FIELDS.get(key) or SPECIAL.get(key) or ("", "", "text"))[2]


def label_of(key):
	return (FIELDS.get(key) or SPECIAL.get(key) or (key,))[0]


class Resolver:
	"""Turns a packet into flat rows of standard fields."""

	def __init__(self, frappe):
		self.frappe = frappe
		self._ledgers = {}
		self._parties = {}

	def ledger(self, name):
		if not name:
			return {}
		if name not in self._ledgers:
			self._ledgers[name] = self.frappe.db.get_value(
				"KPO Ledger", name, ["ledger_name", "ledger_code"], as_dict=True
			) or {}
		return self._ledgers[name]

	def party(self, name):
		if not name:
			return {}
		if name not in self._parties:
			self._parties[name] = self.frappe.db.get_value(
				"KPO Party", name, ["party_name", "party_code", "pan", "party_ledger"], as_dict=True
			) or {}
		return self._parties[name]

	def header(self, p):
		from contetra_kpo.kpo.gst import STATE_CODES

		party = self.party(p.party)
		pl = self.ledger(party.get("party_ledger"))
		return {
			"packet_id": p.name,
			"packet_type": p.packet_type,
			"client_code": p.client,
			"party_name": p.party_name or party.get("party_name"),
			"party_code": party.get("party_code"),
			"party_gstin": p.party_gstin,
			"party_pan": party.get("pan"),
			"party_ledger": pl.get("ledger_name"),
			"party_ledger_code": pl.get("ledger_code"),
			"document_no": p.document_no,
			"document_date": p.document_date,
			"posting_date": p.posting_date,
			"place_of_supply": p.place_of_supply,
			"place_of_supply_name": STATE_CODES.get(p.place_of_supply or ""),
			"reverse_charge": "Y" if p.reverse_charge else "N",
			"narration": p.narration,
			"taxable_total": p.taxable_total,
			"cgst_total": p.cgst_total,
			"sgst_total": p.sgst_total,
			"igst_total": p.igst_total,
			"tax_total": p.tax_total,
			"round_off": p.round_off,
			"document_total": p.document_total,
			"tds_section": p.tds_section,
			"tds_rate": p.tds_rate,
			"tds_amount": p.tds_amount,
			"net_payable": p.net_payable,
			"maker": p.maker,
			"checker": p.checker,
		}

	def rows(self, p, row_level):
		head = self.header(p)
		if row_level == "Document":
			return [head]
		out = []
		if row_level == "Item":
			for i, it in enumerate(p.get("items") or [], start=1):
				led = self.ledger(it.ledger)
				tax = flt(it.cgst) + flt(it.sgst) + flt(it.igst)
				r = dict(head)
				r.update(
					{
						"item_no": i,
						"item_description": it.description,
						"item_hsn_sac": it.hsn_sac,
						"item_qty": it.qty,
						"item_rate": it.rate,
						"item_taxable_value": it.taxable_value,
						"item_gst_rate": it.gst_rate,
						"item_cgst": it.cgst,
						"item_sgst": it.sgst,
						"item_igst": it.igst,
						"item_tax": tax,
						"item_total": flt(it.taxable_value) + tax,
						"item_ledger": led.get("ledger_name"),
						"item_ledger_code": led.get("ledger_code"),
						"item_cost_centre": it.cost_centre,
					}
				)
				out.append(r)
			return out
		for i, ln in enumerate(p.get("lines") or [], start=1):
			led = self.ledger(ln.ledger)
			dr, cr = flt(ln.debit), flt(ln.credit)
			r = dict(head)
			r.update(
				{
					"line_no": i,
					"line_ledger": led.get("ledger_name"),
					"line_ledger_code": led.get("ledger_code"),
					"line_debit": dr,
					"line_credit": cr,
					"line_amount": dr or cr,
					"line_signed_amount": dr - cr,
					"line_dr_cr": "Dr" if dr else "Cr",
					"line_party": self.party(ln.party).get("party_name"),
					"line_cost_centre": ln.cost_centre,
					"line_narration": ln.narration,
				}
			)
			out.append(r)
		return out
