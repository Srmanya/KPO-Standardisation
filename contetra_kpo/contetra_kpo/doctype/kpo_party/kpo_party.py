import frappe
from frappe.model.document import Document

from contetra_kpo.kpo import gst


class KPOParty(Document):
	def validate(self):
		if self.gstin:
			self.gstin = gst.normalise_gstin(self.gstin)
			if not gst.is_valid_gstin(self.gstin):
				frappe.throw(f"GSTIN {self.gstin} is not valid (format or checksum).")
			self.state_code = gst.state_from_gstin(self.gstin)
			self.pan = self.pan or gst.pan_from_gstin(self.gstin)
		if self.pan:
			self.pan = self.pan.strip().upper()
			if not gst.PAN_RE.match(self.pan):
				frappe.throw(f"PAN {self.pan} is not valid.")
		for f in ("party_ledger", "default_ledger"):
			led = self.get(f)
			if led and frappe.db.get_value("KPO Ledger", led, "client") != self.client:
				frappe.throw(f"{self.meta.get_label(f)} must belong to the same client.")
		dup = frappe.db.get_value(
			"KPO Party",
			{"client": self.client, "party_type": self.party_type, "party_name": self.party_name, "name": ["!=", self.name]},
		)
		if dup:
			frappe.throw(f"{self.party_type} {self.party_name} already exists for this client.")
