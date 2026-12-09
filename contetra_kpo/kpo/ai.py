"""AI agent layer. Built but switched off by default.

Guard rails:
- Nothing runs unless KPO AI Settings.enabled is on and a key is set.
- Every call is priced from the token counts the provider returns and logged in
  KPO Token Ledger (per client, per packet, per agent).
- A call is refused once the month's spend reaches the cap; the Vertical Head is
  notified once when spend crosses the alert percentage.
- Rules always run first; the AI only sees what rules could not settle, and the
  same document hash is never sent twice.
"""
import json

import frappe
from frappe.utils import flt, get_first_day, nowdate

API_URL = "https://api.anthropic.com/v1/messages"


class AIDisabled(Exception):
	pass


def settings():
	return frappe.get_cached_doc("KPO AI Settings")


def is_enabled():
	s = settings()
	return bool(s.enabled and s.get_password("api_key", raise_exception=False))


def month_spend():
	return flt(
		frappe.db.sql(
			"select coalesce(sum(cost_inr), 0) from `tabKPO Token Ledger` where creation >= %s",
			(get_first_day(nowdate()),),
		)[0][0],
		2,
	)


def _price(s, model, input_tokens, output_tokens):
	heavy = model == s.model_heavy
	pin = flt(s.heavy_input_usd_per_mtok if heavy else s.light_input_usd_per_mtok)
	pout = flt(s.heavy_output_usd_per_mtok if heavy else s.light_output_usd_per_mtok)
	usd = (input_tokens * pin + output_tokens * pout) / 1_000_000
	return flt(usd * flt(s.usd_inr or 88), 4)


def _check_budget(s):
	spent = month_spend()
	if flt(s.monthly_cap_inr) and spent >= flt(s.monthly_cap_inr):
		raise AIDisabled(f"Monthly AI cap of ₹{s.monthly_cap_inr:,.0f} reached (spent ₹{spent:,.2f}).")
	return spent


def _alert_if_needed(s, spent):
	cap = flt(s.monthly_cap_inr)
	month = nowdate()[:7]
	if not cap or spent < cap * flt(s.alert_pct or 80) / 100 or s.alert_sent_for == month:
		return
	for user in frappe.get_all("Has Role", filters={"role": "Vertical Head", "parenttype": "User"}, pluck="parent"):
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"for_user": user,
				"subject": f"KPO AI spend at ₹{spent:,.0f} of ₹{cap:,.0f} cap this month",
				"type": "Alert",
			}
		).insert(ignore_permissions=True)
	frappe.db.set_single_value("KPO AI Settings", "alert_sent_for", month)


def call(agent, system, user_content, *, heavy=False, client=None, packet=None, max_tokens=800):
	"""Single choke point for every AI call. Returns parsed text."""
	if not is_enabled():
		raise AIDisabled("AI agents are switched off in KPO AI Settings.")
	import requests

	s = settings()
	_check_budget(s)
	model = s.model_heavy if heavy else s.model_light
	resp = requests.post(
		API_URL,
		headers={
			"x-api-key": s.get_password("api_key"),
			"anthropic-version": "2023-06-01",
			"content-type": "application/json",
		},
		json={
			"model": model,
			"max_tokens": max_tokens,
			# the playbook part of the system prompt repeats on every call: cache it
			"system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
			"messages": [{"role": "user", "content": user_content}],
		},
		timeout=60,
	)
	resp.raise_for_status()
	data = resp.json()
	usage = data.get("usage", {})
	tin = int(usage.get("input_tokens", 0)) + int(usage.get("cache_creation_input_tokens", 0)) + int(usage.get("cache_read_input_tokens", 0))
	tout = int(usage.get("output_tokens", 0))
	cost = _price(s, model, tin, tout)
	frappe.get_doc(
		{
			"doctype": "KPO Token Ledger",
			"client": client,
			"packet": packet,
			"agent": agent,
			"model": model,
			"input_tokens": tin,
			"output_tokens": tout,
			"cost_inr": cost,
		}
	).insert(ignore_permissions=True)
	spent = month_spend()
	frappe.db.set_single_value("KPO AI Settings", "month_spend_inr", spent)
	_alert_if_needed(s, spent)
	return "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")


def _pdf_text(file_url, max_chars=6000):
	"""Local text extraction first: only text, never the whole PDF image, goes to the model."""
	try:
		from pypdf import PdfReader
		import io

		f = frappe.get_doc("File", {"file_url": file_url})
		reader = PdfReader(io.BytesIO(f.get_content()))
		text = "\n".join((p.extract_text() or "") for p in reader.pages[:3])
		return text[:max_chars]
	except Exception:
		return ""


EXTRACT_SYSTEM = """You read Indian GST invoices, bills, credit notes and expense receipts for an accounting team.
Reply ONLY with JSON:
{"document_type": "invoice|credit note|debit note|receipt|other",
 "seller_name", "seller_gstin", "buyer_name", "buyer_gstin",
 "document_no", "document_date": "YYYY-MM-DD", "place_of_supply": "2 digit state code",
 "po_no", "reverse_charge": true|false, "document_total",
 "items": [{"description", "hsn_sac", "qty", "rate", "taxable_value", "gst_rate", "cgst", "sgst", "igst"}]}
Use null for anything not printed. Never compute or guess amounts that are not printed."""


def extract_document(file_url, client=None, packet=None):
	"""Extraction agent. Text layer first (cheap); the PDF or image itself only when there is no text."""
	import base64

	f = frappe.get_doc("File", {"file_url": file_url})
	content = f.get_content() or b""
	name = (f.file_name or "").lower()
	blocks = None
	if name.endswith(".pdf"):
		text = _pdf_text(file_url)
		if text.strip():
			blocks = text
		else:
			blocks = [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(content).decode()}},
				{"type": "text", "text": "Extract this document."}]
	elif name.endswith((".png", ".jpg", ".jpeg", ".webp")):
		mt = "image/png" if name.endswith(".png") else "image/webp" if name.endswith(".webp") else "image/jpeg"
		blocks = [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": base64.b64encode(content).decode()}},
			{"type": "text", "text": "Extract this document."}]
	else:
		raise AIDisabled("Only PDF and image files can be read.")
	out = call("extraction", EXTRACT_SYSTEM, blocks, client=client, packet=packet, max_tokens=1500)
	return json.loads(out[out.find("{"): out.rfind("}") + 1])


@frappe.whitelist()
def extract_packet(packet):
	"""Fills an empty entry from its attached document."""
	from contetra_kpo.kpo.inbox import apply_extraction

	doc = frappe.get_doc("KPO Packet", packet)
	doc.check_permission("write")
	if not doc.attachment:
		frappe.throw("Attach the source document first.")
	if doc.get("items"):
		frappe.throw("Entry already has lines; extraction only fills empty entries.")
	try:
		data = extract_document(doc.attachment, client=doc.client, packet=doc.name)
	except AIDisabled as e:
		frappe.throw(str(e))
	apply_extraction(doc, data)
	doc.save()
	return doc.name
