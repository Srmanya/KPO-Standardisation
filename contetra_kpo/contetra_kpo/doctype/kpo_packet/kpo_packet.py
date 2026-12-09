import hashlib

import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime

from contetra_kpo.kpo import engine
from contetra_kpo.kpo.coding import learn_from_packet
from contetra_kpo.kpo.permissions import assert_checker
from contetra_kpo.kpo.sla import sla_due

LOCKED = {"Ready for Review", "Approved", "Exported"}


class KPOPacket(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status in LOCKED and not self.flags.workflow_action:
			frappe.throw(f"This packet is {before.status} and cannot be edited. Ask the checker to return it.")
		if not self.received_on:
			self.received_on = now_datetime()
		if not self.sla_due or (before and before.received_on != self.received_on):
			self.sla_due = sla_due(self.client, self.packet_type, self.received_on)
		self._set_hash()
		returning = self.flags.workflow_action and self.status == "Returned"
		if self.status in engine.EDITABLE_STATES and not returning:
			self._apply_overrides()
			engine.run(self)
		self.title = " | ".join(filter(None, [self.party_name or self.packet_type, self.document_no]))

	def _set_hash(self):
		if not self.attachment:
			self.document_hash = None
			return
		if self.has_value_changed("attachment") or not self.document_hash:
			try:
				f = frappe.get_doc("File", {"file_url": self.attachment})
				self.document_hash = hashlib.sha256(f.get_content() or b"").hexdigest()
			except Exception:
				self.document_hash = None

	def _apply_overrides(self):
		"""Only Project Owner / Vertical Head can override an Error."""
		roles = set(frappe.get_roles())
		can_override = bool(roles.intersection({"Project Owner", "Vertical Head", "System Manager"}))
		for c in self.get("checks") or []:
			if c.overridden and not c.overridden_by:
				if not can_override:
					frappe.throw("Only a Project Owner or Vertical Head can override a check.")
				if c.severity != "Error":
					continue
				if not c.override_note:
					frappe.throw(f"Add an override note for check {c.check_code}.")
				c.overridden_by = frappe.session.user

	# ------------------------------------------------------------ workflow

	def _transition(self, status, **values):
		self.flags.workflow_action = True
		self.status = status
		for k, v in values.items():
			self.set(k, v)
		try:
			self.save()
		finally:
			self.flags.workflow_action = False
		return self.status

	@frappe.whitelist()
	def submit_for_review(self):
		self.check_permission("write")
		if self.status not in ("Checked", "Exceptions", "Returned", "Draft"):
			frappe.throw(f"Cannot submit from status {self.status}.")
		self.flags.workflow_action = True
		try:
			self.save()  # rerun checks on latest data
		finally:
			self.flags.workflow_action = False
		if self.error_count:
			frappe.throw(f"{self.error_count} open error(s). Fix them, or ask the Project Owner to override.")
		return self._transition("Ready for Review", maker=frappe.session.user, submitted_on=now_datetime())

	@frappe.whitelist()
	def approve(self):
		if self.status != "Ready for Review":
			frappe.throw("Only packets in Ready for Review can be approved.")
		assert_checker(self)
		learn_from_packet(self)
		from contetra_kpo.kpo.quality import record_invoiced

		record_invoiced(self)
		return self._transition("Approved", checker=frappe.session.user, approved_on=now_datetime(), is_overdue=0)

	@frappe.whitelist()
	def return_to_maker(self, reason):
		if self.status != "Ready for Review":
			frappe.throw("Only packets in Ready for Review can be returned.")
		if not reason:
			frappe.throw("Give a reason so the maker knows what to fix.")
		assert_checker(self)
		return self._transition(
			"Returned", checker=frappe.session.user, return_reason=reason, return_count=(self.return_count or 0) + 1
		)

	@frappe.whitelist()
	def reopen(self):
		"""Vertical Head can reopen an Approved packet that has not been exported."""
		if "Vertical Head" not in frappe.get_roles() and "System Manager" not in frappe.get_roles():
			frappe.throw("Only the Vertical Head can reopen an approved packet.")
		if self.status != "Approved":
			frappe.throw("Only Approved packets can be reopened.")
		return self._transition("Returned", return_reason="Reopened by Vertical Head")

	def on_trash(self):
		if self.status in ("Approved", "Exported"):
			frappe.throw("Approved or exported packets cannot be deleted.")


@frappe.whitelist()
def bulk_action(names, action, reason=None):
	"""List view bulk approve / submit. Each packet still goes through the same rules."""
	import json

	if isinstance(names, str):
		names = json.loads(names)
	done, failed = [], []
	for name in names:
		doc = frappe.get_doc("KPO Packet", name)
		try:
			if action == "approve":
				doc.approve()
			elif action == "submit":
				doc.submit_for_review()
			elif action == "return":
				doc.return_to_maker(reason)
			else:
				frappe.throw("Unknown action")
			done.append(name)
		except Exception as e:
			frappe.clear_last_message()
			failed.append(f"{name}: {frappe.utils.strip_html(str(e))}")
	return {"done": done, "failed": failed}
