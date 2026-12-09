"""Party lookup and the "Created in ERP" confirmation.

The client ERP is the master for suppliers and customers. The Workbench never
creates a party on its own: GSTIN is the key; a party not in the uploaded list
blocks the entry until the maker creates it in the ERP and confirms here. The
next supplier list upload then verifies the confirmation.
"""
import frappe
from frappe.utils import now_datetime

from contetra_kpo.kpo import gst


def party_type_for(packet_type):
	if packet_type in ("Sales Invoice", "Credit Note"):
		return "Customer"
	return "Employee" if packet_type == "Expense Claim" else "Supplier"


def match(client, party_type, gstin=None, name=None):
	"""GSTIN first. Without a GSTIN: PAN carried in the GSTIN is not available, so exact name (any case)."""
	g = gst.normalise_gstin(gstin)
	if g and gst.is_valid_gstin(g):
		return frappe.db.get_value("KPO Party", {"client": client, "party_type": party_type, "gstin": g})
	if name and name.strip():
		rows = frappe.db.sql(
			"select name from `tabKPO Party` where client=%s and party_type=%s and lower(trim(party_name))=%s limit 1",
			(client, party_type, name.strip().lower()),
		)
		return rows[0][0] if rows else None
	return None


def details_to_create(doc):
	"""What the maker needs to create the party in the ERP, from the document."""
	g = gst.normalise_gstin(doc.party_gstin)
	valid = bool(g and gst.is_valid_gstin(g))
	return {
		"party_type": party_type_for(doc.packet_type),
		"name": (doc.doc_party_name or "").strip(),
		"gstin": g if valid else None,
		"pan": g[2:12] if valid else None,
		"state_code": g[:2] if valid else None,
		"state": gst.STATE_CODES.get(g[:2]) if valid else None,
	}


@frappe.whitelist()
def created_in_erp(packet, party_name=None, gstin=None):
	"""Maker confirms the party now exists in the client ERP. Adds it to the Workbench list, links the entry
	and rechecks. The next supplier list upload confirms it; if it is not there the entry is flagged."""
	doc = frappe.get_doc("KPO Packet", packet)
	doc.check_permission("write")
	if doc.party:
		frappe.throw("This entry already has a party.")
	name = (party_name or doc.doc_party_name or "").strip()
	if not name:
		frappe.throw("Enter the party name exactly as created in the ERP.")
	ptype = party_type_for(doc.packet_type)
	g = gst.normalise_gstin(gstin or doc.party_gstin)
	if g and not gst.is_valid_gstin(g):
		frappe.throw(f"GSTIN {g} is not valid. Check it against the invoice.")
	existing = match(doc.client, ptype, g, name)
	if existing:
		party = existing
	else:
		ledger = frappe.db.get_value("KPO Ledger", {"client": doc.client, "reporting_head": "Trade receivables" if ptype == "Customer" else "Trade payables", "is_active": 1})
		p = frappe.get_doc({
			"doctype": "KPO Party", "client": doc.client, "party_type": ptype, "party_name": name, "gstin": g or None,
			"pan": g[2:12] if g else None, "party_ledger": ledger, "erp_status": "Confirmed by maker",
			"confirmed_by": frappe.session.user, "confirmed_on": now_datetime(),
		})
		p.insert()
		party = p.name
	doc.party = party
	doc.doc_party_name = name
	if g:
		doc.party_gstin = g
	doc.save()
	return {"party": party, "status": doc.status}
