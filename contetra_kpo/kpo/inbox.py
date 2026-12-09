"""Inbox: documents dropped into a client's folder become draft entries.

No one keys an invoice from scratch. Files land in the client's inbox (upload a
batch or a zip today; a central mailbox later). Every 5 minutes, or on demand:
1. Duplicate check on the file's hash.
2. Claude reads the document (within the monthly cap) when AI is on.
3. The module is detected: seller GSTIN = client means a sale, buyer GSTIN =
   client means a purchase, a supplier's credit note is a Debit Note entry.
4. A draft entry is created and the rules engine checks it. Without AI the
   entry is created with the file attached, marked Needs Keying.
"""
import hashlib
import io
import zipfile

import frappe
from frappe.utils import flt, now_datetime

from contetra_kpo.kpo import gst

ACCEPT = (".pdf", ".png", ".jpg", ".jpeg", ".webp")


def add_files(client, file_urls):
	"""Registers uploaded files (zips are expanded) as inbox items."""
	from contetra_kpo.kpo.files import save_file

	created = []
	for url in file_urls:
		f = frappe.get_doc("File", {"file_url": url})
		name = f.file_name or url.rsplit("/", 1)[-1]
		if name.lower().endswith(".zip"):
			with zipfile.ZipFile(io.BytesIO(f.get_content())) as z:
				for member in z.namelist():
					base = member.rsplit("/", 1)[-1]
					if not base or base.startswith(".") or not base.lower().endswith(ACCEPT):
						continue
					item = _new_item(client, base)
					item.file = save_file("KPO Inbox Item", item.name, base, z.read(member), "file")
					item.save()
					created.append(item.name)
			continue
		if not name.lower().endswith(ACCEPT):
			continue
		item = _new_item(client, name)
		item.file = url
		item.save()
		frappe.db.set_value("File", f.name, {"attached_to_doctype": "KPO Inbox Item", "attached_to_name": item.name, "attached_to_field": "file"})
		created.append(item.name)
	return created


def _new_item(client, file_name):
	item = frappe.new_doc("KPO Inbox Item")
	item.client = client
	item.file_name = file_name
	item.file = "/private/files/placeholder"
	item.status = "New"
	item.flags.ignore_mandatory = True
	item.insert()
	return item


def process_pending(limit=40, client=None):
	filters = {"status": "New"}
	if client:
		filters["client"] = client
	names = frappe.get_all("KPO Inbox Item", filters=filters, pluck="name", order_by="creation asc", limit=limit)
	done = 0
	for n in names:
		try:
			process_one(n)
			done += 1
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.db.set_value("KPO Inbox Item", n, {"status": "Failed", "message": frappe.get_traceback()[-500:]})
			frappe.db.commit()
	return done


def process_one(name):
	from contetra_kpo.kpo import ai

	item = frappe.get_doc("KPO Inbox Item", name)
	item.db_set("status", "Processing")
	f = frappe.get_doc("File", {"file_url": item.file})
	digest = hashlib.sha256(f.get_content() or b"").hexdigest()
	item.db_set("file_hash", digest)
	prior = frappe.db.get_value("KPO Inbox Item", {"client": item.client, "file_hash": digest, "name": ["!=", item.name], "status": ["!=", "Failed"]}, ["file_name", "packet"], as_dict=True)
	pkt = (prior and prior.packet) or frappe.db.get_value("KPO Packet", {"client": item.client, "document_hash": digest}, "name")
	if prior or pkt:
		what = f"as {prior.file_name}" if prior and prior.file_name else ""
		item.db_set({"status": "Duplicate", "message": " ".join(x for x in ("Same file already received", what, f"(entry {pkt})" if pkt else "") if x) + "."})
		return

	data, note = None, None
	if ai.is_enabled():
		try:
			data = ai.extract_document(item.file, client=item.client)
			item.db_set("ai_used", 1)
		except ai.AIDisabled as e:
			note = str(e)
		except Exception as e:
			note = f"Could not read the document automatically: {str(e)[:150]}"
	else:
		note = "AI is off, so the document was not read. Key it in."

	client = frappe.get_cached_doc("KPO Client", item.client)
	module = detect_module(client, data)
	p = frappe.new_doc("KPO Packet")
	p.client = item.client
	p.packet_type = module
	p.source = "Inbox"
	p.attachment = item.file
	p.inbox_item = item.name
	p.received_on = item.creation
	if data:
		apply_extraction(p, data)
	p.insert()
	frappe.db.set_value("File", f.name, {"attached_to_doctype": "KPO Packet", "attached_to_name": p.name}, update_modified=False)
	status = "Created" if data else "Needs Keying"
	item.db_set({"status": status, "packet": p.name, "module": module, "message": note or f"{module} {p.document_no or ''} created as {p.name} ({p.status})."})


def detect_module(client, data):
	if not data:
		return "Purchase Invoice"
	me = gst.normalise_gstin(client.gstin)
	seller = gst.normalise_gstin(data.get("seller_gstin"))
	buyer = gst.normalise_gstin(data.get("buyer_gstin"))
	dtype = (data.get("document_type") or "").lower()
	we_sold = bool(me) and seller == me
	if dtype == "credit note":
		return "Credit Note" if we_sold else "Debit Note"
	if dtype == "debit note":
		return "Sales Invoice" if we_sold else "Purchase Invoice"
	if we_sold:
		return "Sales Invoice"
	if dtype == "receipt" and not seller:
		return "Expense Claim"
	return "Purchase Invoice"


def apply_extraction(doc, data):
	"""Fills an entry from extracted JSON. The party is matched by GSTIN, else created as a draft master."""
	sale = doc.packet_type in ("Sales Invoice", "Credit Note")
	party_gstin = gst.normalise_gstin(data.get("buyer_gstin") if sale else data.get("seller_gstin"))
	party_name = (data.get("buyer_name") if sale else data.get("seller_name")) or ""
	party_type = "Customer" if sale else ("Employee" if doc.packet_type == "Expense Claim" else "Supplier")
	party = None
	if party_gstin:
		party = frappe.db.get_value("KPO Party", {"client": doc.client, "gstin": party_gstin, "party_type": party_type})
	if not party and party_name:
		party = frappe.db.get_value("KPO Party", {"client": doc.client, "party_name": party_name.strip(), "party_type": party_type})
	if not party and party_name and party_type != "Employee":
		from contetra_kpo.kpo.api import quick_party

		try:
			party = quick_party(doc.client, party_type, party_name.strip()[:140], party_gstin if gst.is_valid_gstin(party_gstin) else None)["name"]
		except Exception:
			frappe.clear_last_message()
			party = None
	if party:
		doc.party = party
	if party_gstin:
		doc.party_gstin = party_gstin
	for k in ("document_no", "document_date", "place_of_supply", "po_no"):
		if data.get(k) and not doc.get(k):
			doc.set(k, str(data[k])[:140] if k != "document_date" else data[k])
	if data.get("document_total"):
		doc.document_total = flt(data["document_total"])
	if data.get("reverse_charge"):
		doc.reverse_charge = 1
	if not doc.get("items"):
		for it in data.get("items") or []:
			doc.append("items", {k: it.get(k) for k in ("description", "hsn_sac", "qty", "rate", "taxable_value", "gst_rate", "cgst", "sgst", "igst")})
