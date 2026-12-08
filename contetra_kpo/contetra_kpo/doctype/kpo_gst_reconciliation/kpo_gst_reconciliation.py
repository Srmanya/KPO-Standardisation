import frappe
from frappe.model.document import Document

from contetra_kpo.kpo import gst_reco, review


class KPOGSTReconciliation(Document):
	def validate(self):
		review.on_validate(self)
		p = (self.return_period or "").strip()
		if len(p) != 6 or not p.isdigit() or not 1 <= int(p[:2]) <= 12:
			frappe.throw("Return period must be MMYYYY, for example 112026.")

	@frappe.whitelist()
	def run_reconciliation(self):
		self.check_permission("write")
		if self.status in review.LOCKED:
			frappe.throw("Already under review.")
		gst_reco.reconcile(self)
		self.status = "Reconciled"
		self.save()
		return {
			"matched": self.matched_count,
			"mismatch": self.mismatch_count,
			"missing_in_2b": self.missing_in_2b_count,
			"missing_in_books": self.missing_in_books_count,
		}

	@frappe.whitelist()
	def submit_for_review(self):
		return review.submit(self, lambda d: None)

	@frappe.whitelist()
	def approve(self):
		return review.approve(self)

	@frappe.whitelist()
	def return_to_maker(self, reason):
		return review.send_back(self, reason)
