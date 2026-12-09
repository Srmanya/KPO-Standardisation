import frappe
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime, nowdate

from contetra_kpo.kpo import payments
from contetra_kpo.kpo.permissions import assert_checker

LOCKED = {"Ready for Review", "Approved", "Uploaded to Bank", "Partly Paid", "Paid", "Cancelled"}


class KPOPaymentBatch(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if before and before.status in LOCKED and not self.flags.workflow_action:
			frappe.throw(f"This batch is {before.status} and cannot be edited. Ask the reviewer to return it.")
		if not self.prepared_by:
			self.prepared_by = frappe.session.user
		if self.status in payments.EDITABLE or self.flags.rerun:
			payments.refresh_lines(self)
			payments.run_checks(self)

	def _move(self, status, **values):
		self.flags.workflow_action = True
		self.status = status
		for k, v in values.items():
			self.set(k, v)
		try:
			self.save()
		finally:
			self.flags.workflow_action = False
		return status

	@frappe.whitelist()
	def submit_for_review(self):
		self.check_permission("write")
		if self.status not in payments.EDITABLE:
			frappe.throw(f"Cannot submit from {self.status}.")
		self.save()
		if self.error_count:
			frappe.throw(f"{self.error_count} open error(s) in this batch. Fix them before review.")
		return self._move("Ready for Review", prepared_by=frappe.session.user)

	@frappe.whitelist()
	def approve(self):
		if self.status != "Ready for Review":
			frappe.throw("Only a batch in Ready for Review can be approved.")
		assert_checker(frappe._dict(maker=self.prepared_by))
		# re run every check at approval time: masters may have changed since submission
		self.flags.rerun = True
		self.flags.workflow_action = True
		self.status = "Checked"
		try:
			self.save()
		finally:
			self.flags.workflow_action = False
			self.flags.rerun = False
		if self.error_count:
			self._move("Exceptions")
			frappe.throw(f"{self.error_count} error(s) came up on recheck. Batch sent back to the maker.")
		self._move("Approved", approved_by=frappe.session.user, approved_on=now_datetime())
		self.bank_file = payments.write_bank_file(self)
		self.db_set("bank_file", self.bank_file)
		return self.status

	@frappe.whitelist()
	def return_to_maker(self, reason=None):
		if self.status not in ("Ready for Review", "Approved"):
			frappe.throw("Only a batch in review, or approved but not uploaded, can be returned.")
		assert_checker(frappe._dict(maker=self.prepared_by))
		if reason:
			self.add_comment("Comment", f"Returned: {reason}")
		return self._move("Draft", approved_by=None, approved_on=None, bank_file=None)

	@frappe.whitelist()
	def mark_uploaded(self, bank_reference=None):
		if self.status != "Approved":
			frappe.throw("Upload the bank file only after the batch is approved.")
		return self._move("Uploaded to Bank", uploaded_by=frappe.session.user, uploaded_on=now_datetime(), bank_reference=bank_reference or self.bank_reference)

	@frappe.whitelist()
	def record_result(self, response_file=None, all_paid=0, paid_on=None, utrs=None):
		"""After the client approves in the bank portal: record what was paid and book the payments."""
		if self.status not in ("Uploaded to Bank", "Partly Paid"):
			frappe.throw("Record the bank result after the file is uploaded to the bank.")
		if response_file:
			self.response_file = response_file
		payments.apply_response(self, response_file, all_paid=int(all_paid or 0), utrs=frappe.parse_json(utrs) if utrs else None)
		self.paid_on = getdate(paid_on) if paid_on else min(getdate(self.payment_date or nowdate()), getdate(nowdate()))
		made = payments.book_payments(self)
		open_lines = [l for l in self.lines if l.line_status == "Proposed"]
		paid = [l for l in self.lines if l.line_status == "Paid"]
		failed = [l for l in self.lines if l.line_status == "Failed"]
		status = "Paid" if paid and not open_lines and not failed else "Partly Paid" if paid else self.status
		self._move(status)
		return {"status": status, "entries": made}

	@frappe.whitelist()
	def cancel_batch(self, reason=None):
		if self.status in ("Paid", "Partly Paid"):
			frappe.throw("Payments are already recorded. Reverse them in the ERP instead.")
		if self.status == "Uploaded to Bank" and not frappe.has_permission(self.doctype, "delete"):
			frappe.throw("The file is already with the bank. Only a Vertical Head can cancel, after the bank batch is rejected.")
		if reason:
			self.add_comment("Comment", f"Cancelled: {reason}")
		return self._move("Cancelled")
