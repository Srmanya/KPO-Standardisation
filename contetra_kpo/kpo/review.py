"""Maker checker for reconciliation documents (same rules as packets)."""
import frappe
from frappe.utils import now_datetime

from contetra_kpo.kpo.permissions import assert_checker
from contetra_kpo.kpo.sla import sla_due

LOCKED = {"Ready for Review", "Approved"}


def on_validate(doc):
	before = doc.get_doc_before_save()
	if before and before.status in LOCKED and not doc.flags.workflow_action:
		frappe.throw(f"This document is {before.status} and cannot be edited.")
	if not doc.received_on:
		doc.received_on = now_datetime()
	if not doc.sla_due:
		doc.sla_due = sla_due(doc.client, doc.doctype, doc.received_on)


def _move(doc, status, **values):
	doc.flags.workflow_action = True
	doc.status = status
	for k, v in values.items():
		doc.set(k, v)
	try:
		doc.save()
	finally:
		doc.flags.workflow_action = False
	return status


def submit(doc, ready_check):
	doc.check_permission("write")
	if doc.status not in ("Reconciled", "Returned"):
		frappe.throw("Run the reconciliation first.")
	ready_check(doc)
	return _move(doc, "Ready for Review", maker=frappe.session.user)


def approve(doc):
	if doc.status != "Ready for Review":
		frappe.throw("Only documents in Ready for Review can be approved.")
	assert_checker(doc)
	return _move(doc, "Approved", checker=frappe.session.user, approved_on=now_datetime())


def send_back(doc, reason):
	if doc.status != "Ready for Review":
		frappe.throw("Only documents in Ready for Review can be returned.")
	if not reason:
		frappe.throw("Give a reason.")
	assert_checker(doc)
	return _move(doc, "Returned", checker=frappe.session.user, return_reason=reason)
