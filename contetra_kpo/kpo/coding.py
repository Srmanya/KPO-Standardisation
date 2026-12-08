"""Ledger coding: playbook rules first, learned rules next, party default last.

Every approval feeds back into KPO Coding Rule. A party plus ledger pair that
has been approved N times (client setting) becomes an active learned rule, so
the same coding never needs a person or an AI call again.
"""
import frappe
from frappe.utils import nowdate


def _rules(client):
	key = f"kpo_rules::{client}"
	cache = frappe.flags.setdefault("kpo_cache", {})
	if key not in cache:
		cache[key] = frappe.get_all(
			"KPO Coding Rule",
			filters={"client": client, "active": 1},
			fields=["name", "party", "keyword", "ledger", "source", "hits"],
			order_by="hits desc",
			ignore_permissions=True,
		)
	return cache[key]


def suggest_ledger(client, party=None, text=None):
	"""Returns (ledger, source) or (None, None)."""
	rules = _rules(client)
	text_l = (text or "").lower()
	# 1. party + keyword
	for r in rules:
		if r.party and r.party == party and r.keyword and r.keyword.lower() in text_l:
			return r.ledger, f"Rule: party + keyword ({r.source})"
	# 2. party only, highest hits
	for r in rules:
		if r.party and r.party == party and not r.keyword:
			return r.ledger, f"Rule: party ({r.source})"
	# 3. keyword only
	for r in rules:
		if not r.party and r.keyword and r.keyword.lower() in text_l:
			return r.ledger, f"Rule: keyword ({r.source})"
	# 4. party master default
	if party:
		default = frappe.db.get_value("KPO Party", party, "default_ledger")
		if default:
			return default, "Party default"
	return None, None


def learn_from_packet(packet):
	"""Called on approval. Counts party + ledger pairs; activates at threshold."""
	if not packet.party:
		return
	threshold = frappe.db.get_value("KPO Client", packet.client, "learn_after") or 3
	seen = set()
	for item in packet.get("items") or []:
		if not item.ledger or item.ledger in seen:
			continue
		seen.add(item.ledger)
		existing = frappe.db.get_value(
			"KPO Coding Rule",
			{"client": packet.client, "party": packet.party, "ledger": item.ledger, "keyword": ["is", "not set"]},
			["name", "hits", "source", "active"],
			as_dict=True,
		)
		if existing:
			hits = (existing.hits or 0) + 1
			updates = {"hits": hits, "last_used": nowdate()}
			if existing.source == "Learned" and not existing.active and hits >= threshold:
				updates["active"] = 1
			frappe.db.set_value("KPO Coding Rule", existing.name, updates, update_modified=False)
		else:
			frappe.get_doc(
				{
					"doctype": "KPO Coding Rule",
					"client": packet.client,
					"party": packet.party,
					"ledger": item.ledger,
					"source": "Learned",
					"hits": 1,
					"active": 1 if threshold <= 1 else 0,
					"last_used": nowdate(),
				}
			).insert(ignore_permissions=True)
	frappe.flags.get("kpo_cache", {}).pop(f"kpo_rules::{packet.client}", None)
