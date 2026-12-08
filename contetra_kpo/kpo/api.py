"""API for the KPO Workbench (the /kpo single page app).

Every endpoint goes through normal Frappe permissions plus the client scoping
in permissions.py, so the workbench can never show more than the desk would.
"""
import json

import frappe
from frappe.utils import cint, flt, now_datetime

from contetra_kpo.kpo.permissions import allowed_clients, is_unrestricted

OPEN = ["Draft", "Exceptions", "Checked", "Returned"]
CHECKER_ROLES = {"Project Owner", "Vertical Head", "System Manager"}


def _load(v):
	return json.loads(v) if isinstance(v, str) else v


def _is_checker():
	return bool(CHECKER_ROLES.intersection(frappe.get_roles()))


# ------------------------------------------------------------------ boot

@frappe.whitelist()
def boot():
	user = frappe.session.user
	if user == "Guest":
		frappe.throw("Login required", frappe.PermissionError)
	roles = frappe.get_roles()
	if is_unrestricted():
		clients = frappe.get_all("KPO Client", fields=["name", "client_name", "erp_system", "status"], order_by="client_name")
	else:
		names = allowed_clients()
		clients = frappe.get_all(
			"KPO Client", filters={"name": ["in", names or [""]]}, fields=["name", "client_name", "erp_system", "status"], order_by="client_name"
		)
	full_name = frappe.db.get_value("User", user, "full_name") or user
	role = (
		"Vertical Head" if "Vertical Head" in roles else
		"Project Owner" if "Project Owner" in roles else
		"Junior Accountant" if "Junior Accountant" in roles else
		"Admin" if "System Manager" in roles else "User"
	)
	kpo_users = frappe.get_all(
		"Has Role", filters={"role": ["in", ["Junior Accountant", "Project Owner", "Vertical Head"]], "parenttype": "User"}, pluck="parent", distinct=True
	)
	users = {u.name: u.full_name for u in frappe.get_all("User", filters={"name": ["in", list(set(kpo_users)) or [""]]}, fields=["name", "full_name"])}
	return {
		"user": user,
		"users": users,
		"full_name": full_name,
		"initials": "".join(p[0] for p in full_name.split()[:2]).upper(),
		"role": role,
		"is_checker": _is_checker(),
		"is_lead": bool({"Vertical Head", "System Manager"}.intersection(roles)),
		"is_admin": "System Manager" in roles,
		"clients": clients,
		"packet_types": ["Purchase Invoice", "Sales Invoice", "Debit Note", "Credit Note", "Expense Claim", "Payroll JV", "Journal"],
		"ai_enabled": cint(frappe.db.get_single_value("KPO AI Settings", "enabled")),
		"csrf_token": frappe.sessions.get_csrf_token(),
	}


# ------------------------------------------------------------------ queue

QUEUE_FIELDS = [
	"name", "client", "packet_type", "status", "party_name", "document_no", "document_date",
	"document_total", "net_payable", "error_count", "warning_count", "sla_due", "received_on",
	"owner", "maker", "checker", "return_reason", "return_count", "modified", "source",
]


@frappe.whitelist()
def queue(view="todo", client=None, packet_type=None, search=None, limit=200):
	user = frappe.session.user
	filters = []
	if client:
		filters.append(["client", "=", client])
	if packet_type:
		filters.append(["packet_type", "=", packet_type])
	if view == "todo":
		filters.append(["status", "in", ["Draft", "Exceptions", "Checked"]])
	elif view == "returned":
		filters.append(["status", "=", "Returned"])
	elif view == "review":
		filters.append(["status", "=", "Ready for Review"])
	elif view == "submitted":
		filters.append(["status", "=", "Ready for Review"])
		filters.append(["maker", "=", user])
	elif view == "approved":
		filters.append(["status", "=", "Approved"])
	elif view == "exported":
		filters.append(["status", "=", "Exported"])
	elif view == "overdue":
		filters.append(["status", "not in", ["Approved", "Exported"]])
		filters.append(["sla_due", "<", now_datetime()])
	or_filters = None
	if search:
		like = f"%{search}%"
		or_filters = [["party_name", "like", like], ["document_no", "like", like], ["name", "like", like]]
	rows = frappe.get_list(
		"KPO Packet",
		filters=filters,
		or_filters=or_filters,
		fields=QUEUE_FIELDS,
		order_by="sla_due asc, modified desc" if view in ("todo", "returned", "review", "overdue", "submitted") else "modified desc",
		limit=cint(limit),
	)
	now = now_datetime()
	for r in rows:
		r["overdue"] = bool(r.sla_due and r.sla_due < now and r.status not in ("Approved", "Exported"))
		r["hours_left"] = round((r.sla_due - now).total_seconds() / 3600, 1) if r.sla_due else None
	return rows


@frappe.whitelist()
def counts(client=None):
	user = frappe.session.user
	base = [["client", "=", client]] if client else []

	def c(extra):
		return len(frappe.get_list("KPO Packet", filters=base + extra, pluck="name", limit=0))

	return {
		"todo": c([["status", "in", ["Draft", "Exceptions", "Checked"]]]),
		"exceptions": c([["status", "=", "Exceptions"]]),
		"returned": c([["status", "=", "Returned"]]),
		"review": c([["status", "=", "Ready for Review"]]),
		"submitted": c([["status", "=", "Ready for Review"], ["maker", "=", user]]),
		"approved": c([["status", "=", "Approved"]]),
		"overdue": c([["status", "not in", ["Approved", "Exported"]], ["sla_due", "<", now_datetime()]]),
	}


# ------------------------------------------------------------------ packet

def _ledger_names(names):
	names = [n for n in set(names) if n]
	if not names:
		return {}
	return {
		r.name: {"label": r.ledger_name, "code": r.ledger_code}
		for r in frappe.get_all("KPO Ledger", filters={"name": ["in", names]}, fields=["name", "ledger_name", "ledger_code"])
	}


def packet_payload(doc):
	d = doc.as_dict(no_default_fields=False)
	ledgers = _ledger_names([i.ledger for i in doc.items] + [l.ledger for l in doc.lines])
	party = frappe.db.get_value("KPO Party", doc.party, ["party_name", "gstin", "pan", "party_type", "tds_section", "msme_registered"], as_dict=True) if doc.party else None
	user = frappe.session.user
	editable = doc.status in OPEN and doc.has_permission("write")
	actions = []
	if editable and not doc.is_new():
		actions.append("submit")
	if doc.status == "Ready for Review" and _is_checker() and (doc.maker != user or user == "Administrator"):
		actions += ["approve", "return"]
	if doc.status == "Approved" and {"Vertical Head", "System Manager"}.intersection(frappe.get_roles()):
		actions.append("reopen")
	attachment = None
	if doc.attachment:
		attachment = {"url": doc.attachment, "name": doc.attachment.rsplit("/", 1)[-1]}
	timeline = frappe.get_all(
		"Version",
		filters={"ref_doctype": "KPO Packet", "docname": doc.name},
		fields=["owner", "creation", "data"],
		order_by="creation desc",
		limit=15,
	) if not doc.is_new() else []
	events = []
	for v in timeline:
		try:
			data = json.loads(v.data)
		except Exception:
			continue
		for ch in data.get("changed", []):
			if ch[0] == "status":
				events.append({"user": v.owner, "at": v.creation, "text": f"{ch[1] or 'New'} → {ch[2]}"})
	return {
		"doc": d,
		"ledgers": ledgers,
		"party": party,
		"editable": editable,
		"can_override": bool(CHECKER_ROLES.intersection(frappe.get_roles())) and doc.status in OPEN,
		"actions": actions,
		"attachment": attachment,
		"events": events,
		"client": frappe.db.get_value("KPO Client", doc.client, ["client_name", "state_code", "erp_system"], as_dict=True) if doc.client else None,
	}


@frappe.whitelist()
def get_packet(name):
	doc = frappe.get_doc("KPO Packet", name)
	doc.check_permission("read")
	return packet_payload(doc)


EDITABLE_FIELDS = [
	"client", "packet_type", "party", "party_gstin", "place_of_supply", "reverse_charge", "document_no",
	"document_date", "posting_date", "narration", "document_total", "tds_section", "attachment", "received_on",
]
ITEM_FIELDS = ["description", "hsn_sac", "qty", "rate", "taxable_value", "gst_rate", "cgst", "sgst", "igst", "ledger", "cost_centre", "coding_source"]
LINE_FIELDS = ["ledger", "debit", "credit", "party", "cost_centre", "narration"]


@frappe.whitelist()
def save_packet(data):
	data = _load(data)
	if data.get("name"):
		doc = frappe.get_doc("KPO Packet", data["name"])
		doc.check_permission("write")
	else:
		doc = frappe.new_doc("KPO Packet")
	for f in EDITABLE_FIELDS:
		if f in data:
			doc.set(f, data[f] if data[f] != "" else None)
	if "items" in data:
		doc.set("items", [])
		for it in data["items"] or []:
			row = {k: it.get(k) for k in ITEM_FIELDS}
			if not row.get("ledger"):
				row["coding_source"] = None
			doc.append("items", row)
	if "lines" in data and doc.packet_type in ("Payroll JV", "Journal"):
		doc.set("lines", [])
		for ln in data["lines"] or []:
			doc.append("lines", {k: ln.get(k) for k in LINE_FIELDS})
	if "overrides" in data:
		by_key = {(o["check_code"], o["message"]): o for o in data["overrides"] or []}
		for c in doc.checks:
			o = by_key.get((c.check_code, c.message))
			if o and not c.overridden:
				c.overridden = 1
				c.override_note = o.get("note")
	if doc.is_new():
		doc.insert()
	else:
		doc.save()
	return packet_payload(doc)


@frappe.whitelist()
def packet_action(name, action, reason=None):
	doc = frappe.get_doc("KPO Packet", name)
	if action == "submit":
		doc.submit_for_review()
	elif action == "approve":
		doc.approve()
	elif action == "return":
		doc.return_to_maker(reason)
	elif action == "reopen":
		doc.reopen()
	elif action == "delete":
		doc.check_permission("delete")
		if doc.status not in ("Draft", "Exceptions", "Checked", "Returned"):
			frappe.throw("Only open packets can be deleted.")
		frappe.delete_doc("KPO Packet", name)
		return {"deleted": name}
	else:
		frappe.throw("Unknown action")
	doc.reload()
	return packet_payload(doc)


@frappe.whitelist()
def bulk(names, action, reason=None):
	from contetra_kpo.contetra_kpo.doctype.kpo_packet.kpo_packet import bulk_action

	return bulk_action(names, action, reason)


@frappe.whitelist()
def neighbours(name, view="todo", client=None):
	"""Previous and next packet in the same queue, for Save and Next."""
	rows = [r.name for r in queue(view=view, client=client, limit=500)]
	if name not in rows:
		return {"prev": None, "next": rows[0] if rows else None}
	i = rows.index(name)
	return {"prev": rows[i - 1] if i > 0 else None, "next": rows[i + 1] if i + 1 < len(rows) else None}


# ------------------------------------------------------------------ lookups

@frappe.whitelist()
def search_party(client, txt="", party_type=None):
	filters = {"client": client}
	if party_type:
		filters["party_type"] = party_type
	or_filters = None
	if txt:
		or_filters = [["party_name", "like", f"%{txt}%"], ["gstin", "like", f"%{txt}%"], ["party_code", "like", f"%{txt}%"]]
	return frappe.get_list(
		"KPO Party", filters=filters, or_filters=or_filters,
		fields=["name", "party_name", "party_type", "gstin", "state_code", "tds_section"], order_by="party_name", limit=20,
	)


@frappe.whitelist()
def search_ledger(client, txt="", ledger_type=None):
	filters = {"client": client, "is_active": 1}
	if ledger_type:
		filters["ledger_type"] = ["in", ledger_type.split(",")]
	or_filters = None
	if txt:
		or_filters = [["ledger_name", "like", f"%{txt}%"], ["ledger_code", "like", f"%{txt}%"], ["ledger_group", "like", f"%{txt}%"]]
	return frappe.get_list(
		"KPO Ledger", filters=filters, or_filters=or_filters,
		fields=["name", "ledger_name", "ledger_code", "ledger_type"], order_by="ledger_name", limit=25,
	)


@frappe.whitelist()
def tds_sections():
	return frappe.get_all("KPO TDS Section", fields=["name", "nature", "rate_individual", "rate_company"], order_by="name")


@frappe.whitelist()
def quick_party(client, party_type, party_name, gstin=None, default_ledger=None):
	"""Maker raises a party master without leaving the packet."""
	ledger_type = "Party"
	party_ledger = frappe.db.get_value(
		"KPO Ledger", {"client": client, "ledger_type": ledger_type,
			"ledger_name": ["like", "%Debtor%" if party_type == "Customer" else "%Creditor%"]}
	)
	doc = frappe.get_doc(
		{
			"doctype": "KPO Party", "client": client, "party_type": party_type, "party_name": party_name,
			"gstin": gstin or None, "party_ledger": party_ledger, "default_ledger": default_ledger or None,
		}
	).insert()
	return {"name": doc.name, "party_name": doc.party_name, "gstin": doc.gstin, "state_code": doc.state_code}


# ------------------------------------------------------------------ overview

@frappe.whitelist()
def overview(client=None):
	from contetra_kpo.kpo.dashboard import get_control_tower

	return get_control_tower(client=client)


# ------------------------------------------------------------------ reconciliations

@frappe.whitelist()
def recon_list(client=None):
	f = {"client": client} if client else {}
	bank = frappe.get_list(
		"KPO Bank Reconciliation", filters=f,
		fields=["name", "client", "bank_ledger", "status", "from_date", "to_date", "difference", "matched_count", "unmatched_bank_count", "unmatched_book_count", "sla_due", "modified"],
		order_by="modified desc", limit=100,
	)
	for b in bank:
		b["kind"] = "bank"
		b["bank_ledger_name"] = frappe.db.get_value("KPO Ledger", b.bank_ledger, "ledger_name")
	gst = frappe.get_list(
		"KPO GST Reconciliation", filters=f,
		fields=["name", "client", "return_period", "status", "itc_as_per_2b", "itc_as_per_books", "itc_matched", "matched_count", "mismatch_count", "missing_in_2b_count", "missing_in_books_count", "sla_due", "modified"],
		order_by="modified desc", limit=100,
	)
	for g in gst:
		g["kind"] = "gst"
	return {"bank": bank, "gst": gst}


def _recon_doctype(kind):
	return "KPO Bank Reconciliation" if kind == "bank" else "KPO GST Reconciliation"


def recon_payload(doc):
	d = doc.as_dict()
	user = frappe.session.user
	actions = []
	if doc.status in ("Draft", "Reconciled", "Returned") and doc.has_permission("write"):
		actions.append("run")
	if doc.status in ("Reconciled", "Returned"):
		actions.append("submit")
	if doc.status == "Ready for Review" and _is_checker() and (doc.maker != user or user == "Administrator"):
		actions += ["approve", "return"]
	extra = {}
	if doc.doctype == "KPO Bank Reconciliation":
		extra["bank_ledger_name"] = frappe.db.get_value("KPO Ledger", doc.bank_ledger, "ledger_name")
	return {"doc": d, "actions": actions, **extra}


@frappe.whitelist()
def get_recon(kind, name):
	doc = frappe.get_doc(_recon_doctype(kind), name)
	doc.check_permission("read")
	return recon_payload(doc)


@frappe.whitelist()
def new_recon(kind, data):
	data = _load(data)
	doc = frappe.new_doc(_recon_doctype(kind))
	for k, v in data.items():
		if k in [f.fieldname for f in doc.meta.fields]:
			doc.set(k, v)
	doc.insert()
	return recon_payload(doc)


@frappe.whitelist()
def update_recon(kind, name, data):
	data = _load(data)
	doc = frappe.get_doc(_recon_doctype(kind), name)
	doc.check_permission("write")
	allowed = {"statement_file", "books_file", "balance_as_per_books", "balance_as_per_bank", "date_window_days",
		"gstr2b_file", "purchase_register_file", "books_source", "tolerance", "from_date", "to_date"}
	for k, v in data.items():
		if k in allowed:
			doc.set(k, v)
	doc.save()
	return recon_payload(doc)


@frappe.whitelist()
def recon_action(kind, name, action, reason=None):
	doc = frappe.get_doc(_recon_doctype(kind), name)
	if action == "run":
		doc.load_and_match() if kind == "bank" else doc.run_reconciliation()
	elif action == "packets" and kind == "bank":
		doc.create_packets()
	elif action == "submit":
		doc.submit_for_review()
	elif action == "approve":
		doc.approve()
	elif action == "return":
		doc.return_to_maker(reason)
	else:
		frappe.throw("Unknown action")
	doc.reload()
	return recon_payload(doc)


# ------------------------------------------------------------------ exports

@frappe.whitelist()
def export_list(client=None):
	f = {"client": client} if client else {}
	batches = frappe.get_list(
		"KPO Export Batch", filters=f,
		fields=["name", "client", "template", "packet_type", "from_date", "to_date", "status", "packet_count", "total_amount", "export_file", "erp_reference", "modified", "owner"],
		order_by="modified desc", limit=100,
	)
	groups = {}
	for p in frappe.get_list(
		"KPO Packet", filters=dict(f, status="Approved"), fields=["client", "packet_type", "document_total", "posting_date"], limit=0
	):
		g = groups.setdefault((p.client, p.packet_type), {"client": p.client, "packet_type": p.packet_type, "n": 0, "amount": 0, "first": None, "last": None})
		g["n"] += 1
		g["amount"] += flt(p.document_total)
		if p.posting_date:
			g["first"] = min(filter(None, [g["first"], p.posting_date]))
			g["last"] = max(filter(None, [g["last"], p.posting_date]))
	ready = sorted(groups.values(), key=lambda g: (g["client"], g["packet_type"]))
	templates = frappe.get_list(
		"KPO Export Template", fields=["name", "erp_system", "client", "packet_type", "row_level", "file_format", "is_starter"], order_by="name", limit=200,
	)
	return {"batches": batches, "ready": ready, "templates": templates}


@frappe.whitelist()
def create_export(data):
	data = _load(data)
	b = frappe.get_doc(dict(doctype="KPO Export Batch", **{k: data.get(k) for k in ("client", "template", "packet_type", "from_date", "to_date")}))
	b.insert()
	b.generate()
	return b.as_dict()


@frappe.whitelist()
def export_action(name, action, erp_reference=None):
	b = frappe.get_doc("KPO Export Batch", name)
	if action == "uploaded":
		b.mark_uploaded(erp_reference)
	elif action == "cancel":
		b.cancel_batch()
	return b.as_dict()


# ------------------------------------------------------------------ bulk upload

@frappe.whitelist()
def bulk_upload(client, packet_type, file_url):
	doc = frappe.get_doc({"doctype": "KPO Bulk Upload", "client": client, "packet_type": packet_type, "upload_file": file_url}).insert()
	doc.process()
	return {"name": doc.name, "status": doc.status, "created": doc.created_count, "skipped": doc.skipped_count, "log": doc.log}


# ------------------------------------------------------------------ onboarding

@frappe.whitelist()
def load_demo():
	"""Admin / Vertical Head only: load the two fictional demo clients from the workbench."""
	if not {"System Manager", "Vertical Head"}.intersection(frappe.get_roles()):
		frappe.throw("Only an admin or the Vertical Head can load demo data.", frappe.PermissionError)
	if frappe.db.exists("KPO Client", "ACME"):
		frappe.throw("Demo data is already loaded.")
	# runs in a background worker so the demo's maker / checker switching never
	# touches this browser session
	frappe.enqueue("contetra_kpo.kpo.demo.create_demo", queue="long", timeout=900, job_id="kpo_demo_load", deduplicate=True)
	return {"queued": True}
