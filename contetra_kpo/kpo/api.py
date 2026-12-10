"""API for the KPO Workbench (the /kpo single page app).

Every endpoint goes through normal Frappe permissions plus the client scoping
in permissions.py, so the workbench can never show more than the desk would.
"""
import json

import frappe
from frappe.utils import cint, flt, now_datetime, nowdate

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
	from contetra_kpo.kpo.coa import client_modules

	for c in clients:
		c["modules"] = client_modules(c.name)
		c["setup_status"] = frappe.db.get_value("KPO Client", c.name, "setup_status")
		c["is_lead"] = frappe.db.get_value("KPO Client", c.name, "project_owner") == user
	full_name = frappe.db.get_value("User", user, "full_name") or user
	role = (
		"Vertical Head" if "Vertical Head" in roles else
		"Project Owner" if "Project Owner" in roles else
		"KPO Admin" if "KPO Admin" in roles else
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
		"is_kpo_admin": bool({"KPO Admin", "System Manager"}.intersection(roles)),
		"is_vh": bool({"Vertical Head", "System Manager"}.intersection(roles)),
		"is_maker": bool({"Junior Accountant", "Project Owner", "System Manager"}.intersection(roles)),
		"simple_status": role == "Junior Accountant",
		"demo_loaded": bool(frappe.db.exists("KPO Client", "ACME")),
		"clients": clients,
		"packet_types": ["Purchase Invoice", "Sales Invoice", "Debit Note", "Credit Note", "Expense Claim", "Payroll JV", "Journal", "Payment"],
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
	elif view == "ready":
		filters.append(["status", "in", ["Draft", "Checked"]])
	elif view == "fix":
		filters.append(["status", "in", ["Exceptions", "Returned"]])
	elif view == "done":
		filters.append(["status", "in", ["Approved", "Exported"]])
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
		"ready": c([["status", "in", ["Draft", "Checked"]]]),
		"fix": c([["status", "in", ["Exceptions", "Returned"]]]),
		"inbox": len(frappe.get_list("KPO Inbox Item", filters=base + [["status", "in", ["New", "Processing", "Needs Keying", "Failed"]]], pluck="name", limit=0)),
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
	party = frappe.db.get_value("KPO Party", doc.party, ["party_name", "gstin", "pan", "party_type", "tds_section", "msme_registered", "erp_status", "confirmed_by"], as_dict=True) if doc.party else None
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
		"dimensions": _dims_for(doc.client),
		"new_party": _new_party(doc),
	}


def _new_party(doc):
	if doc.party or doc.packet_type in ("Payroll JV", "Journal", "Payment") or not (doc.get("doc_party_name") or doc.party_gstin):
		return None
	from contetra_kpo.kpo import parties

	return parties.details_to_create(doc)


def _dims_for(client):
	if not client:
		return []
	from contetra_kpo.kpo.quality import client_dimensions

	return [{"name": d.dimension_name, "required_for": d.required_for, "values": d["values"]} for d in client_dimensions(client)]


@frappe.whitelist()
def get_packet(name):
	doc = frappe.get_doc("KPO Packet", name)
	doc.check_permission("read")
	return packet_payload(doc)


EDITABLE_FIELDS = [
	"client", "packet_type", "party", "doc_party_name", "party_gstin", "place_of_supply", "reverse_charge", "document_no",
	"document_date", "posting_date", "narration", "document_total", "tds_section", "attachment", "received_on", "po_no",
]
ITEM_FIELDS = ["description", "hsn_sac", "qty", "rate", "taxable_value", "gst_rate", "cgst", "sgst", "igst", "ledger", "cost_centre", "coding_source", "dims", "po_no", "item_code"]
LINE_FIELDS = ["ledger", "debit", "credit", "party", "cost_centre", "narration", "dims"]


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
	if "lines" in data and doc.packet_type in ("Payroll JV", "Journal", "Payment"):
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
	rows = frappe.get_list(
		"KPO Ledger", filters=filters, or_filters=or_filters,
		fields=["name", "ledger_name", "ledger_code", "ledger_type", "restricted"], order_by="ledger_name", limit=25,
	)
	for r in rows:
		if r.restricted:
			r.ledger_type = f"{r.ledger_type or ''} · restricted".strip(" ·")
	return rows


@frappe.whitelist()
def tds_sections():
	return frappe.get_all("KPO TDS Section", fields=["name", "nature", "rate_individual", "rate_company"], order_by="name")


@frappe.whitelist()
def created_in_erp(packet, party_name=None, gstin=None):
	from contetra_kpo.kpo import parties

	return parties.created_in_erp(packet, party_name, gstin)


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
def load_demo(reset=0):
	"""Admin / Vertical Head only: load, or reload from scratch, the two fictional demo clients and tester logins."""
	if not {"System Manager", "Vertical Head"}.intersection(frappe.get_roles()):
		frappe.throw("Only an admin or the Vertical Head can load demo data.", frappe.PermissionError)
	if int(reset):
		frappe.enqueue("contetra_kpo.kpo.demo.create_demo", queue="long", timeout=900, job_id="kpo_demo_load", deduplicate=True, reset=1)
		return {"queued": True}
	if frappe.db.exists("KPO Client", "ACME"):
		frappe.throw("Demo data is already loaded.")
	# runs in a background worker so the demo's maker / checker switching never
	# touches this browser session
	frappe.enqueue("contetra_kpo.kpo.demo.create_demo", queue="long", timeout=900, job_id="kpo_demo_load", deduplicate=True)
	return {"queued": True}


# ------------------------------------------------------------------ resources (KPO Admin)

KPO_ROLES = ["Junior Accountant", "Project Owner", "Vertical Head", "KPO Admin"]


def _assert_admin():
	if not {"KPO Admin", "System Manager", "Vertical Head"}.intersection(frappe.get_roles()):
		frappe.throw("Only the KPO Admin can allocate resources.", frappe.PermissionError)


@frappe.whitelist()
def resources():
	_assert_admin()
	holders = frappe.get_all("Has Role", filters={"role": ["in", KPO_ROLES], "parenttype": "User"}, fields=["parent", "role"])
	people = {}
	for h in holders:
		if h.parent in ("Administrator", "Guest"):
			continue
		people.setdefault(h.parent, {"user": h.parent, "roles": []})["roles"].append(h.role)
	for u in frappe.get_all("User", filters={"name": ["in", list(people) or [""]]}, fields=["name", "full_name", "enabled"]):
		people[u.name].update({"full_name": u.full_name, "enabled": u.enabled})
	clients = frappe.get_all("KPO Client", fields=["name", "client_name", "erp_system", "status", "project_owner", "vertical_head", "setup_status"], order_by="client_name")
	members = frappe.get_all("KPO Client Member", filters={"parenttype": "KPO Client"}, fields=["parent", "user", "member_role", "allocation_pct"])
	alloc = []
	for c in clients:
		if c.project_owner:
			m = next((x for x in members if x.parent == c.name and x.user == c.project_owner), None)
			alloc.append({"client": c.name, "user": c.project_owner, "role": "Project Owner", "pct": m.allocation_pct if m else None, "lead": 1})
	for m in members:
		if any(a["client"] == m.parent and a["user"] == m.user for a in alloc):
			continue
		alloc.append({"client": m.parent, "user": m.user, "role": m.member_role, "pct": m.allocation_pct, "lead": 0})
	for p in people.values():
		mine = [a for a in alloc if a["user"] == p["user"]]
		p["clients"] = len(mine)
		p["load"] = sum(flt(a["pct"]) for a in mine)
		p["open_work"] = frappe.db.count("KPO Packet", {"owner": p["user"], "status": ["in", ["Draft", "Exceptions", "Checked", "Returned"]]})
	return {"people": sorted(people.values(), key=lambda x: (x.get("full_name") or x["user"])), "clients": clients, "alloc": alloc}


@frappe.whitelist()
def allocate(client, user, role, pct=100):
	"""Assigns a person to a client (or changes role / allocation). Project Owner becomes the client's lead."""
	_assert_admin()
	c = frappe.get_doc("KPO Client", client)
	pct = flt(pct)
	if role == "Project Owner":
		if c.project_owner and c.project_owner != user:
			c.set("team", [m for m in c.team if m.user != c.project_owner])
		c.project_owner = user
		if "Project Owner" not in frappe.get_roles(user):
			frappe.get_doc("User", user).add_roles("Project Owner")
	if role == "Junior Accountant" and "Junior Accountant" not in frappe.get_roles(user):
		frappe.get_doc("User", user).add_roles("Junior Accountant")
	row = next((m for m in c.team if m.user == user), None)
	if row:
		row.member_role, row.allocation_pct = role, pct
	else:
		c.append("team", {"user": user, "member_role": role, "allocation_pct": pct})
	c.flags.ignore_permissions = True
	c.save()
	return resources()


@frappe.whitelist()
def deallocate(client, user):
	_assert_admin()
	c = frappe.get_doc("KPO Client", client)
	if c.project_owner == user:
		frappe.throw("This person is the project lead. Assign another lead first.")
	c.set("team", [m for m in c.team if m.user != user])
	c.flags.ignore_permissions = True
	c.save()
	return resources()


@frappe.whitelist()
def add_person(email, full_name, role):
	_assert_admin()
	if role not in KPO_ROLES:
		frappe.throw("Unknown role")
	if not frappe.db.exists("User", email):
		first, _, last = full_name.partition(" ")
		u = frappe.get_doc({"doctype": "User", "email": email, "first_name": first, "last_name": last, "user_type": "System User", "send_welcome_email": 1})
		u.insert(ignore_permissions=True)
	frappe.get_doc("User", email).add_roles(role)
	return resources()


@frappe.whitelist()
def create_client(data):
	_assert_admin()
	data = _load(data)
	c = frappe.get_doc(dict(doctype="KPO Client", status="Onboarding", setup_status="Setup in progress",
		**{k: data.get(k) for k in ("client_name", "client_code", "erp_system", "gstin", "project_owner", "vertical_head", "email_alias")}))
	c.insert()
	return c.name


# ------------------------------------------------------------------ client setup (project lead, one time)

def _assert_lead(client):
	roles = set(frappe.get_roles())
	if roles.intersection({"KPO Admin", "System Manager", "Vertical Head"}):
		return
	if frappe.db.get_value("KPO Client", client, "project_owner") != frappe.session.user:
		frappe.throw("Only this client's project lead can change its setup.", frappe.PermissionError)


@frappe.whitelist()
def setup_get(client):
	c = frappe.get_doc("KPO Client", client)
	c.check_permission("read")
	led = frappe.get_all("KPO Ledger", filters={"client": client}, fields=["name", "ledger_name", "ledger_code", "ledger_group", "ledger_type", "reporting_head", "mapping_source", "is_active", "restricted", "restricted_reason"], order_by="ledger_name", limit=0)
	controls = {}
	for f in ("input_cgst_ledger", "input_sgst_ledger", "input_igst_ledger", "output_cgst_ledger", "output_sgst_ledger", "output_igst_ledger", "tds_payable_ledger", "round_off_ledger", "employee_payable_ledger"):
		v = c.get(f)
		controls[f] = {"value": v, "label": frappe.db.get_value("KPO Ledger", v, "ledger_name") if v else None}
	return {
		"client": {k: c.get(k) for k in ("name", "client_name", "client_code", "erp_system", "gstin", "state_code", "pan", "status", "setup_status",
			"project_owner", "vertical_head", "books_locked_till", "email_alias", "amount_tolerance", "learn_after", "po_required", "po_rate_tolerance", "po_qty_tolerance",
			"sla_purchase_days", "sla_sales_days", "sla_expense_days", "sla_payroll_days", "sla_bank_days", "sla_gst_days", "parties_as_of", "po_as_of", "ap_as_of", "snapshot_max_days")},
		"ledgers": led,
		"unmapped": sum(1 for l in led if not l.reporting_head),
		"controls": controls,
		"dimensions": [{"name": d.name, "dimension_name": d.dimension_name, "required_for": d.required_for,
			"values": [v.value for v in frappe.get_doc("KPO Dimension", d.name).values]}
			for d in frappe.get_all("KPO Dimension", filters={"client": client}, fields=["name", "dimension_name", "required_for"], order_by="sequence, creation")],
		"parties": frappe.db.count("KPO Party", {"client": client}),
		"po_lines": frappe.db.count("KPO PO Line", {"client": client}),
		"modules": [{"module": m.module, "detected_from": m.detected_from} for m in c.modules],
		"heads": [h.name for h in frappe.get_all("KPO Reporting Head", order_by="sequence")],
		"can_edit": c.setup_status != "Live" or bool({"KPO Admin", "System Manager", "Vertical Head"}.intersection(frappe.get_roles())),
	}


@frappe.whitelist()
def setup_update(client, data):
	_assert_lead(client)
	data = _load(data)
	c = frappe.get_doc("KPO Client", client)
	allowed = {"client_name", "erp_system", "gstin", "pan", "email_alias", "amount_tolerance", "learn_after", "po_required", "po_rate_tolerance", "po_qty_tolerance",
		"sla_purchase_days", "sla_sales_days", "sla_expense_days", "sla_payroll_days", "sla_bank_days", "sla_gst_days", "input_cgst_ledger", "input_sgst_ledger",
		"input_igst_ledger", "output_cgst_ledger", "output_sgst_ledger", "output_igst_ledger", "tds_payable_ledger", "round_off_ledger", "employee_payable_ledger"}
	for k, v in data.items():
		if k in allowed:
			c.set(k, v)
	c.flags.ignore_permissions = True
	c.save()
	from contetra_kpo.kpo.coa import detect_modules

	detect_modules(client)
	return setup_get(client)


@frappe.whitelist()
def coa_propose(client, file_url, use_ai=1):
	_assert_lead(client)
	from contetra_kpo.kpo import coa

	return coa.propose(client, file_url, use_ai=cint(use_ai))


@frappe.whitelist()
def coa_save(client, rows):
	_assert_lead(client)
	from contetra_kpo.kpo import coa

	res = coa.save(client, rows)
	res["setup"] = setup_get(client)
	return res


@frappe.whitelist()
def ledger_update(client, name, reporting_head=None, ledger_type=None, is_active=None, restricted=None, restricted_reason=None):
	_assert_lead(client)
	vals = {}
	if restricted is not None:
		vals["restricted"] = cint(restricted)
		vals["restricted_reason"] = (restricted_reason or ("Set by " if cint(restricted) else "Cleared by ") + frappe.session.user)[:140]
	if reporting_head is not None:
		vals.update({"reporting_head": reporting_head or None, "mapping_source": "Manual"})
		if not ledger_type and reporting_head:
			vals["ledger_type"] = frappe.db.get_value("KPO Reporting Head", reporting_head, "ledger_type")
	if ledger_type:
		vals["ledger_type"] = ledger_type
	if is_active is not None:
		vals["is_active"] = cint(is_active)
	if frappe.db.get_value("KPO Ledger", name, "client") != client:
		frappe.throw("Ledger not found for this client")
	frappe.db.set_value("KPO Ledger", name, vals)
	return True


@frappe.whitelist()
def dims_save(client, dims):
	"""Replaces the client's dimension setup. Values in use stay valid; removing a dimension only stops new checks."""
	_assert_lead(client)
	dims = _load(dims)
	keep = set()
	for i, d in enumerate(dims):
		name = d.get("name")
		doc = frappe.get_doc("KPO Dimension", name) if name and frappe.db.exists("KPO Dimension", name) else frappe.new_doc("KPO Dimension")
		doc.client = client
		doc.dimension_name = d.get("dimension_name")
		doc.required_for = d.get("required_for") or "Not mandatory"
		doc.sequence = i
		doc.set("values", [{"value": v.strip(), "is_active": 1} for v in d.get("values") or [] if str(v).strip()])
		doc.save() if not doc.is_new() else doc.insert()
		keep.add(doc.name)
	for n in frappe.get_all("KPO Dimension", filters={"client": client}, pluck="name"):
		if n not in keep:
			frappe.delete_doc("KPO Dimension", n)
	return setup_get(client)


PARTY_SYNONYMS = {
	"name": ["Name", "Party", "Party Name", "Ledger", "Ledger Name", "Vendor Name", "Supplier Name", "Customer Name", "Particulars"],
	"type": ["Type", "Party Type", "Group", "Under"],
	"gstin": ["GSTIN", "GSTIN/UIN", "GST No", "GST Number"],
	"pan": ["PAN", "PAN No", "Income Tax Number"],
	"code": ["Code", "Party Code", "Vendor Code", "Customer Code"],
	"beneficiary": ["Beneficiary Name", "Account Holder Name", "Bank Account Name", "Payee Name"],
	"account": ["Bank Account No", "Account No", "Account Number", "Bank Account Number", "A/c No"],
	"ifsc": ["IFSC", "IFSC Code", "IFS Code"],
	"msme": ["MSME", "MSME Registered", "MSME Type", "MSME Category", "Type of Enterprise", "Enterprise Type"],
	"udyam": ["Udyam No", "Udyam Registration No", "MSME No", "MSME Registration No", "Udyam Number"],
	"credit_days": ["Credit Days", "Credit Period", "Default Credit Period", "Payment Terms Days"],
}


def _msme(v):
	t = str(v or "").strip().lower()
	for cat in ("Micro", "Small", "Medium"):
		if cat.lower() in t:
			return 1, cat
	return (1, None) if t in ("yes", "y", "true", "1", "registered") else (0, None)


@frappe.whitelist()
def parties_import(client, file_url):
	"""Supplier / customer list from the ERP. The ERP is the master: new names are added, existing ones are
	refreshed (GSTIN, PAN, code, bank details, MSME, credit days). A party added in the Workbench that now
	appears in the list becomes In ERP. Bank detail changes clear the verification."""
	_assert_lead(client)
	from contetra_kpo.kpo import gst as g
	from contetra_kpo.kpo.files import records, rows_from_attachment

	recs = records(rows_from_attachment(file_url), PARTY_SYNONYMS, ["name"])
	creditors = frappe.db.get_value("KPO Ledger", {"client": client, "reporting_head": "Trade payables"})
	debtors = frappe.db.get_value("KPO Ledger", {"client": client, "reporting_head": "Trade receivables"})
	made = updated = skipped = bank_changed = 0
	log, no_gstin, seen, touched = [], [], set(), set()
	for r in recs:
		name = str(r.get("name") or "").strip()
		t = str(r.get("type") or "").lower()
		ptype = "Customer" if ("debtor" in t or "customer" in t) else "Employee" if "employee" in t else "Supplier"
		if not name:
			skipped += 1
			continue
		gstin = g.normalise_gstin(r.get("gstin"))
		values = {
			"party_code": str(r.get("code") or "").strip() or None,
			"gstin": gstin if g.is_valid_gstin(gstin) else None,
			"pan": str(r.get("pan") or "").strip().upper() or None,
			"erp_status": "In ERP",
		}
		if r.get("account") or r.get("ifsc"):
			values.update(beneficiary_name=str(r.get("beneficiary") or name).strip(), bank_account_no=str(r.get("account") or "").strip() or None,
				ifsc=str(r.get("ifsc") or "").strip().upper() or None)
		if r.get("msme") not in (None, ""):
			values["msme_registered"], values["msme_category"] = _msme(r.get("msme"))
		if r.get("udyam"):
			values["udyam_no"] = str(r.get("udyam")).strip()
		if r.get("credit_days") not in (None, ""):
			values["credit_days"] = frappe.utils.cint(frappe.utils.flt(r.get("credit_days")))
		seen.add((ptype, name.lower()))
		if not gstin and ptype in ("Supplier", "Customer"):
			no_gstin.append(name)
		existing = frappe.db.get_value("KPO Party", {"client": client, "party_name": name, "party_type": ptype})
		if not existing and gstin and g.is_valid_gstin(gstin):
			existing = frappe.db.get_value("KPO Party", {"client": client, "gstin": gstin, "party_type": ptype})
		try:
			if existing:
				doc = frappe.get_doc("KPO Party", existing)
				was_verified = doc.bank_verified
				if doc.party_name != name:
					doc.party_name = name  # the ERP's spelling wins
				doc.update({k: v for k, v in values.items() if v is not None or k in ("gstin",)})
				doc.save()
				touched.add(doc.name)
				updated += 1
				if was_verified and not doc.bank_verified:
					bank_changed += 1
					log.append(f"{name}: bank details changed in the ERP, verification cleared")
			else:
				touched.add(frappe.get_doc({"doctype": "KPO Party", "client": client, "party_type": ptype, "party_name": name,
					"party_ledger": debtors if ptype == "Customer" else creditors if ptype == "Supplier" else None, **values}).insert().name)
				made += 1
			if gstin and not g.is_valid_gstin(gstin):
				log.append(f"{name}: GSTIN {gstin} invalid, left blank")
		except Exception as e:
			frappe.clear_last_message()
			skipped += 1
			log.append(f"{name}: {frappe.utils.strip_html(str(e))[:120]}")
	frappe.db.set_value("KPO Client", client, "parties_as_of", nowdate())
	# parties a maker confirmed as created in the ERP must now be in the list
	types_in_file = {t for t, _ in seen}
	missing = []
	for p in frappe.get_all("KPO Party", filters={"client": client, "erp_status": ["in", ["Confirmed by maker", "Not found in last upload"]]}, fields=["name", "party_name", "party_type"]):
		if p.party_type in types_in_file and p.name not in touched:
			frappe.db.set_value("KPO Party", p.name, "erp_status", "Not found in last upload")
			missing.append(p.party_name)
	if missing:
		log.insert(0, f"Marked created in the ERP but not in this list: {', '.join(missing[:10])}. Their entries are blocked until fixed.")
	return {"created": made, "updated": updated, "bank_changed": bank_changed, "skipped": skipped, "no_gstin": no_gstin[:200],
		"not_found": missing, "log": log[:50], "setup": setup_get(client)}


PO_SYNONYMS = {
	"po_no": ["PO No", "PO Number", "Purchase Order", "Order No", "Voucher No", "Document No", "PO"],
	"po_date": ["PO Date", "Order Date", "Date"],
	"supplier": ["Supplier", "Vendor", "Supplier Name", "Party", "Party Name", "Vendor Name"],
	"item_code": ["Item Code", "Item", "Material Code", "Stock Item"],
	"description": ["Description", "Item Name", "Item Description", "Particulars"],
	"qty": ["Qty", "Quantity", "Ordered Qty", "Order Qty"],
	"rate": ["Rate", "Price", "Unit Price"],
	"amount": ["Amount", "Value", "Net Amount"],
}
GRN_SYNONYMS = {
	"po_no": ["PO No", "PO Number", "Purchase Order", "Order No", "Against PO", "Order Reference"],
	"item_code": ["Item Code", "Item", "Material Code", "Stock Item"],
	"description": ["Description", "Item Name", "Item Description", "Particulars"],
	"qty": ["Received Qty", "Qty", "Quantity", "Accepted Qty", "GRN Qty"],
}


@frappe.whitelist()
def po_upload(client, po_file=None, grn_file=None):
	"""PO register replaces open PO lines; GRN register sets received quantity. Invoiced quantity is kept."""
	frappe.has_permission("KPO PO Line", "create", throw=True)
	from contetra_kpo.kpo.files import records, rows_from_attachment, to_amount, to_date
	from contetra_kpo.kpo.quality import _match_po_line

	made = 0
	if po_file:
		invoiced = {(l.po_no, (l.item_code or l.description or "").lower()): l.invoiced_qty for l in frappe.get_all("KPO PO Line", filters={"client": client}, fields=["po_no", "item_code", "description", "invoiced_qty"])}
		frappe.db.delete("KPO PO Line", {"client": client})
		for r in records(rows_from_attachment(po_file), PO_SYNONYMS, ["po_no"]):
			po = str(r.get("po_no") or "").strip()
			if not po:
				continue
			sup = str(r.get("supplier") or "").strip()
			party = frappe.db.get_value("KPO Party", {"client": client, "party_name": sup, "party_type": "Supplier"}) if sup else None
			key = (po, (str(r.get("item_code") or "") or str(r.get("description") or "")).lower())
			frappe.get_doc({"doctype": "KPO PO Line", "client": client, "po_no": po, "po_date": to_date(r.get("po_date")), "party": party, "supplier_name": sup,
				"item_code": str(r.get("item_code") or "") or None, "description": str(r.get("description") or "")[:140] or None,
				"qty": flt(r.get("qty")), "rate": to_amount(r.get("rate")), "amount": to_amount(r.get("amount")) or flt(r.get("qty")) * to_amount(r.get("rate")),
				"invoiced_qty": flt(invoiced.get(key))}).insert()
			made += 1
	if po_file or grn_file:
		frappe.db.set_value("KPO Client", client, "po_as_of", nowdate())
	received = 0
	if grn_file:
		frappe.db.sql("update `tabKPO PO Line` set received_qty = 0 where client=%s", client)
		for r in records(rows_from_attachment(grn_file), GRN_SYNONYMS, ["po_no", "qty"]):
			po = str(r.get("po_no") or "").strip()
			lines = frappe.get_all("KPO PO Line", filters={"client": client, "po_no": po}, fields=["name", "item_code", "description", "received_qty"])
			line = _match_po_line(lines, frappe._dict(item_code=str(r.get("item_code") or ""), description=str(r.get("description") or "")))
			if line:
				frappe.db.set_value("KPO PO Line", line.name, "received_qty", flt(line.received_qty) + flt(r.get("qty")))
				received += 1
	from contetra_kpo.kpo.coa import detect_modules

	detect_modules(client)
	return {"po_lines": made, "grn_lines": received}


@frappe.whitelist()
def complete_setup(client):
	_assert_lead(client)
	s = setup_get(client)
	missing = []
	if not s["ledgers"]:
		missing.append("chart of accounts")
	if s["unmapped"]:
		missing.append(f"{s['unmapped']} ledger(s) without a reporting head")
	if s["client"]["gstin"] and not (s["controls"]["input_cgst_ledger"]["value"] or s["controls"]["input_igst_ledger"]["value"]):
		missing.append("input GST ledgers")
	if missing:
		frappe.throw("Setup is not complete: " + "; ".join(missing) + ".")
	frappe.db.set_value("KPO Client", client, {"setup_status": "Live", "status": "Active", "setup_completed_by": frappe.session.user, "setup_completed_on": now_datetime()})
	return setup_get(client)


# ------------------------------------------------------------------ inbox

@frappe.whitelist()
def inbox_list(client=None, status=None):
	f = {}
	if client:
		f["client"] = client
	if status:
		f["status"] = status
	rows = frappe.get_list("KPO Inbox Item", filters=f, fields=["name", "client", "file", "file_name", "status", "module", "packet", "message", "ai_used", "creation"], order_by="creation desc", limit=300)
	return {"rows": rows, "ai_enabled": cint(frappe.db.get_single_value("KPO AI Settings", "enabled"))}


@frappe.whitelist()
def inbox_add(client, file_urls, process=1):
	frappe.has_permission("KPO Inbox Item", "create", throw=True)
	from contetra_kpo.kpo import inbox

	created = inbox.add_files(client, _load(file_urls))
	if cint(process):
		frappe.enqueue("contetra_kpo.kpo.inbox.process_pending", queue="long", client=client, limit=200, enqueue_after_commit=True)
	return {"added": len(created)}


@frappe.whitelist()
def inbox_process(client=None):
	frappe.has_permission("KPO Inbox Item", "write", throw=True)
	frappe.enqueue("contetra_kpo.kpo.inbox.process_pending", queue="long", client=client, limit=200)
	return True


# ------------------------------------------------------------------ month close

@frappe.whitelist()
def close_list(client=None):
	f = {"client": client} if client else {}
	return frappe.get_list("KPO Month Close", filters=f, fields=["name", "client", "period", "status", "pass_count", "warn_count", "fail_count", "signed_off_by", "modified"], order_by="period desc", limit=100)


def _close_payload(doc):
	d = doc.as_dict()
	d["summary"] = json.loads(doc.summary_json) if doc.summary_json else None
	return {"doc": d, "can_sign": bool({"Project Owner", "Vertical Head", "System Manager", "KPO Admin"}.intersection(frappe.get_roles())) and doc.status != "Closed"}


@frappe.whitelist()
def close_get(name):
	doc = frappe.get_doc("KPO Month Close", name)
	doc.check_permission("read")
	return _close_payload(doc)


@frappe.whitelist()
def close_new(client, month):
	"""month: YYYY-MM"""
	import calendar

	y, m = int(month[:4]), int(month[5:7])
	doc = frappe.get_doc({"doctype": "KPO Month Close", "client": client, "period": f"{m:02d}{y}",
		"from_date": f"{y}-{m:02d}-01", "to_date": f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"})
	doc.insert()
	from contetra_kpo.kpo import close

	close.refresh(doc)
	doc.save()
	return _close_payload(doc)


@frappe.whitelist()
def close_refresh(name, tb_file=None):
	from contetra_kpo.kpo import close

	doc = frappe.get_doc("KPO Month Close", name)
	doc.check_permission("write")
	if tb_file:
		doc.tb_file = tb_file
	close.refresh(doc)
	doc.save()
	return _close_payload(doc)


@frappe.whitelist()
def close_signoff(name, note=None):
	from contetra_kpo.kpo import close

	doc = frappe.get_doc("KPO Month Close", name)
	close.refresh(doc)
	close.sign_off(doc, note)
	doc.save()
	return _close_payload(doc)


@frappe.whitelist()
def client_dims(client):
	frappe.get_doc("KPO Client", client).check_permission("read")
	return _dims_for(client)


# ------------------------------------------------------------------ payables

def _client_read(client):
	frappe.get_doc("KPO Client", client).check_permission("read")


def _banks(client):
	return frappe.get_all("KPO Ledger", filters={"client": client, "ledger_type": "Bank", "is_active": 1}, fields=["name", "ledger_name", "bank_account_no"], order_by="ledger_name")


@frappe.whitelist()
def ap_get(client, as_of=None):
	from contetra_kpo.kpo import payments

	_client_read(client)
	data = payments.ageing(client, as_of)
	c = frappe.db.get_value("KPO Client", client, ["ap_as_of", "snapshot_max_days", "parties_as_of", "erp_system"], as_dict=True)
	data["file_as_of"] = c.ap_as_of
	data["max_days"] = cint(c.snapshot_max_days) or 2
	data["stale"] = not c.ap_as_of or frappe.utils.date_diff(nowdate(), c.ap_as_of) > data["max_days"]
	data["parties_as_of"] = c.parties_as_of
	data["erp_system"] = c.erp_system
	data["banks"] = _banks(client)
	return data


@frappe.whitelist()
def ap_upload(client, file_url, as_of=None):
	from contetra_kpo.kpo import payments

	_client_read(client)
	if not frappe.has_permission("KPO AP Item", "create"):
		frappe.throw("Not permitted to load open payables.", frappe.PermissionError)
	res = payments.load_open_items(client, file_url, as_of)
	return res


@frappe.whitelist()
def ap_hold(name, on_hold, reason=None):
	it = frappe.get_doc("KPO AP Item", name)
	it.check_permission("write")
	it.on_hold = int(on_hold)
	it.hold_reason = reason if it.on_hold else None
	it.save()
	return it.as_dict()


@frappe.whitelist()
def supplier_bank(party, verify=0):
	"""Bank details come from the ERP supplier list and are read only here. A Project Owner records the verification."""
	p = frappe.get_doc("KPO Party", party)
	p.check_permission("read")
	if int(verify or 0):
		p.verify_bank()
	d = {k: p.get(k) for k in ("name", "party_name", "beneficiary_name", "bank_account_no", "ifsc", "bank_verified", "bank_verified_by", "bank_verified_on",
		"bank_changed_on", "msme_registered", "msme_category", "udyam_no", "credit_days", "erp_status")}
	d["parties_as_of"] = frappe.db.get_value("KPO Client", p.client, "parties_as_of")
	d["erp_system"] = frappe.db.get_value("KPO Client", p.client, "erp_system")
	return d


def _batch_payload(b):
	d = b.as_dict()
	d["bank_ledger_name"] = frappe.db.get_value("KPO Ledger", b.bank_ledger, "ledger_name")
	verified = {p.name: p.bank_verified for p in frappe.get_all("KPO Party", filters={"client": b.client}, fields=["name", "bank_verified"])}
	for ln in d["lines"]:
		ln["bank_verified"] = verified.get(ln.party)
	roles = set(frappe.get_roles())
	d["can_review"] = bool(roles & {"Project Owner", "Vertical Head", "System Manager"}) and (b.prepared_by != frappe.session.user or frappe.session.user == "Administrator")
	d["templates"] = frappe.get_all("KPO Export Template", filters={"row_level": "Bank Payment"}, fields=["name", "client"], order_by="name")
	d["banks"] = _banks(b.client)
	return d


@frappe.whitelist()
def pay_list(client=None):
	f = {"client": client} if client else {}
	rows = frappe.get_list("KPO Payment Batch", filters=f, fields=["name", "client", "bank_ledger", "payment_date", "status", "total_amount", "line_count", "error_count", "warning_count", "prepared_by", "approved_by", "modified"], order_by="modified desc", limit=100)
	for r in rows:
		r["bank_ledger_name"] = frappe.db.get_value("KPO Ledger", r.bank_ledger, "ledger_name")
	return rows


@frappe.whitelist()
def pay_new(client, bank_ledger, payment_date, due_by=None, bank_balance=None, include=None):
	from contetra_kpo.kpo import payments

	_client_read(client)
	b = payments.propose(client, bank_ledger, payment_date, due_by, _load(include) if include else None, bank_balance)
	return _batch_payload(b)


@frappe.whitelist()
def pay_get(name):
	b = frappe.get_doc("KPO Payment Batch", name)
	b.check_permission("read")
	return _batch_payload(b)


@frappe.whitelist()
def pay_save(name, data):
	b = frappe.get_doc("KPO Payment Batch", name)
	b.check_permission("write")
	data = _load(data)
	for k in ("payment_date", "bank_balance", "bank_template", "bank_ledger", "debit_account_no"):
		if k in data:
			b.set(k, data[k])
	if "lines" in data:
		keep = {str(l.get("name")): l for l in data["lines"] if l.get("name")}
		rows = []
		for ln in b.lines:
			u = keep.get(ln.name)
			if not u:
				continue
			ln.pay_amount = flt(u.get("pay_amount"))
			if u.get("payment_mode"):
				ln.payment_mode = u["payment_mode"]
			rows.append(ln)
		b.set("lines", rows)
	if data.get("add"):
		from contetra_kpo.kpo import payments

		have = {l.ap_item for l in b.lines}
		flight = payments.in_flight(b.client, exclude=b.name)
		for it in frappe.get_all("KPO AP Item", filters={"name": ["in", data["add"]], "client": b.client}, fields=["*"]):
			if it.name in have:
				continue
			b.append("lines", {"party": it.party, "party_name": it.party_name, "ap_item": it.name, "bill_no": it.bill_no, "bill_date": it.bill_date,
				"due_date": it.due_date, "outstanding": it.outstanding, "pay_amount": flt(it.outstanding) - flt(flight.get(it.name))})
	if "overrides" in data and _is_checker():
		for c in b.checks:
			o = data["overrides"].get(c.name)
			if o and c.severity == "Error":
				c.overridden, c.override_note, c.overridden_by = 1, o, frappe.session.user
	b.save()
	return _batch_payload(b)


@frappe.whitelist()
def pay_action(name, action, reason=None, bank_reference=None, response_file=None, all_paid=0, paid_on=None):
	b = frappe.get_doc("KPO Payment Batch", name)
	b.check_permission("write")
	if action == "submit":
		b.submit_for_review()
	elif action == "approve":
		b.approve()
	elif action == "return":
		b.return_to_maker(reason)
	elif action == "uploaded":
		b.mark_uploaded(bank_reference)
	elif action == "result":
		b.record_result(response_file=response_file, all_paid=all_paid, paid_on=paid_on)
	elif action == "cancel":
		b.cancel_batch(reason)
	else:
		frappe.throw("Unknown action")
	b.reload()
	return _batch_payload(b)


# ------------------------------------------------------------------ vendor reconciliation

@frappe.whitelist()
def vrec_list(client=None):
	f = {"client": client} if client else {}
	return frappe.get_list("KPO Vendor Reconciliation", filters=f, fields=["name", "client", "party", "party_name", "to_date", "status", "vendor_balance", "books_balance", "difference", "unexplained", "matched_count", "missing_in_books_count", "missing_in_vendor_count", "amount_diff_count", "modified"], order_by="modified desc", limit=200)


@frappe.whitelist()
def vrec_new(client, party, to_date, vendor_file, books_file, tolerance=1):
	from contetra_kpo.kpo import vendor_reco

	doc = frappe.get_doc({"doctype": "KPO Vendor Reconciliation", "client": client, "party": party, "to_date": to_date, "vendor_file": vendor_file, "books_file": books_file, "tolerance": tolerance})
	vendor_reco.load(doc)
	vendor_reco.match(doc)
	doc.insert()
	return doc.as_dict()


@frappe.whitelist()
def vrec_get(name):
	doc = frappe.get_doc("KPO Vendor Reconciliation", name)
	doc.check_permission("read")
	return doc.as_dict()


@frappe.whitelist()
def vrec_rerun(name, vendor_file=None, books_file=None, tolerance=None):
	from contetra_kpo.kpo import vendor_reco

	doc = frappe.get_doc("KPO Vendor Reconciliation", name)
	doc.check_permission("write")
	if vendor_file:
		doc.vendor_file = vendor_file
	if books_file:
		doc.books_file = books_file
	if tolerance is not None:
		doc.tolerance = tolerance
	vendor_reco.load(doc)
	vendor_reco.match(doc)
	doc.save()
	return doc.as_dict()


@frappe.whitelist()
def suppliers(client):
	_client_read(client)
	return frappe.get_all("KPO Party", filters={"client": client, "party_type": "Supplier"}, fields=["name", "party_name", "bank_verified", "msme_registered", "beneficiary_name", "bank_account_no", "ifsc"], order_by="party_name", limit=0)
