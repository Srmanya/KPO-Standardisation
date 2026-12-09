"""Client level access control.

Rule: System Manager and Vertical Head see every client. Anyone else sees only
clients where they are the Project Owner or listed in the client team.
"""
import frappe

OPEN_ROLES = {"System Manager", "Vertical Head", "KPO Admin", "Administrator"}


def is_unrestricted(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(OPEN_ROLES.intersection(frappe.get_roles(user)))


def allowed_clients(user=None):
	user = user or frappe.session.user
	cache_key = f"kpo_allowed_clients::{user}"
	cached = frappe.flags.setdefault("kpo_cache", {}).get(cache_key)
	if cached is not None:
		return cached
	owned = frappe.get_all("KPO Client", filters={"project_owner": user}, pluck="name", ignore_permissions=True)
	member = frappe.get_all(
		"KPO Client Member", filters={"user": user, "parenttype": "KPO Client"}, pluck="parent", ignore_permissions=True
	)
	result = sorted(set(owned) | set(member))
	frappe.flags.kpo_cache[cache_key] = result
	return result


def _in_clause(values):
	if not values:
		return "('')"
	return "(" + ", ".join(frappe.db.escape(v) for v in values) + ")"


def query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if is_unrestricted(user):
		return ""
	table = f"`tab{doctype}`" if doctype else ""
	col = f"{table}.`client`" if table else "`client`"
	return f"{col} in {_in_clause(allowed_clients(user))}"


def client_query_conditions(user=None, doctype=None):
	user = user or frappe.session.user
	if is_unrestricted(user):
		return ""
	return f"`tabKPO Client`.`name` in {_in_clause(allowed_clients(user))}"


def has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True
	client = doc.get("client")
	if not client:
		return True
	return client in allowed_clients(user)


def client_has_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	if is_unrestricted(user):
		return True
	return doc.name in allowed_clients(user)


def assert_checker(doc, user=None):
	"""Checker must hold Project Owner or Vertical Head role and must not be the maker."""
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if not roles.intersection({"Project Owner", "Vertical Head", "System Manager"}):
		frappe.throw("Only a Project Owner or Vertical Head can approve or return.", frappe.PermissionError)
	if doc.get("maker") and doc.maker == user and user != "Administrator":
		frappe.throw("Maker checker rule: you prepared this item, so another person must review it.", frappe.PermissionError)
