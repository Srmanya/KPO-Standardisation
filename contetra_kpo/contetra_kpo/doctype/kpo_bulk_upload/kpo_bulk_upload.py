import frappe
from frappe.model.document import Document

from contetra_kpo.kpo import bulk_upload


class KPOBulkUpload(Document):
	@frappe.whitelist()
	def process(self):
		self.check_permission("write")
		if self.status != "Draft":
			frappe.throw("Already processed. Create a new upload for another file.")
		if not self.upload_file:
			frappe.throw("Attach the file first.")
		created = bulk_upload.process(self)
		self.save()
		return created
