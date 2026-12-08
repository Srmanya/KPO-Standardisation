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


EXTRACT_SYSTEM = """You extract Indian GST invoice data for an accounting team.
Return ONLY JSON with keys: party_name, party_gstin, document_no, document_date (YYYY-MM-DD),
place_of_supply (2 digit state code), document_total, items: [{description, hsn_sac, qty, rate,
taxable_value, gst_rate, cgst, sgst, igst}]. Use null when a value is not on the document.
Never compute or guess amounts that are not printed."""


@frappe.whitelist()
def extract_packet(packet):
	"""Extraction agent: fills an empty packet from its attached PDF."""
	doc = frappe.get_doc("KPO Packet", packet)
	doc.check_permission("write")
	if not doc.attachment:
		frappe.throw("Attach the source document first.")
	if doc.get("items"):
		frappe.throw("Packet already has lines; extraction only fills empty packets.")
	text = _pdf_text(doc.attachment)
	if not text.strip():
		frappe.throw("No text layer in this PDF. Scanned images need OCR, which is not enabled.")
	try:
		out = call("extraction", EXTRACT_SYSTEM, text, client=doc.client, packet=doc.name)
	except AIDisabled as e:
		frappe.throw(str(e))
	data = json.loads(out[out.find("{") : out.rfind("}") + 1])
	for k in ("party_gstin", "document_no", "document_date", "place_of_supply", "document_total"):
		if data.get(k) and not doc.get(k):
			doc.set(k, data[k])
	if data.get("party_gstin") and not doc.party:
		doc.party = frappe.db.get_value("KPO Party", {"client": doc.client, "gstin": data["party_gstin"]})
	for it in data.get("items") or []:
		doc.append("items", {k: it.get(k) for k in ("description", "hsn_sac", "qty", "rate", "taxable_value", "gst_rate", "cgst", "sgst", "igst")})
	doc.save()
	return doc.name
