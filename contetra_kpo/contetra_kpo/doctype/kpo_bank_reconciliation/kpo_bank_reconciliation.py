import frappe
from frappe.model.document import Document
from frappe.utils import flt

from contetra_kpo.kpo import bank_reco, review


class KPOBankReconciliation(Document):
	def validate(self):
		review.on_validate(self)
		if self.bank_ledger and frappe.db.get_value("KPO Ledger", self.bank_ledger, "client") != self.client:
			frappe.throw("Bank ledger must belong to the selected client.")
		if self.bank_lines or self.book_lines:
			bank_reco.summarise(self)

	@frappe.whitelist()
	def load_and_match(self):
		self.check_permission("write")
		if self.status in review.LOCKED:
			frappe.throw("Already under review.")
		bank_reco.load_lines(self)
		bank_reco.match(self)
		self.status = "Reconciled"
		self.save()
		return {"matched": self.matched_count, "bank_open": self.unmatched_bank_count, "book_open": self.unmatched_book_count}

	@frappe.whitelist()
	def rematch(self):
		self.check_permission("write")
		bank_reco.match(self)
		self.status = "Reconciled"
		self.save()

	@frappe.whitelist()
	def create_packets(self):
		self.check_permission("write")
		created = bank_reco.create_packets_for_bank_items(self)
		self.save()
		return created

	@frappe.whitelist()
	def submit_for_review(self):
		def ready(doc):
			if abs(flt(doc.difference)) > 0.99:
				frappe.throw(f"Unexplained difference of {doc.difference:,.2f}. Resolve before review.")

		return review.submit(self, ready)

	@frappe.whitelist()
	def approve(self):
		return review.approve(self)

	@frappe.whitelist()
	def return_to_maker(self, reason):
		return review.send_back(self, reason)
