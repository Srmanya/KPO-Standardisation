import re

import frappe
from frappe.model.document import Document

IFSC_RE = re.compile(r"^[A-Z]{4}0[A-Z0-9]{6}$")
BANK_FIELDS = ("beneficiary_name", "bank_account_no", "ifsc")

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
		self._validate_bank()
		dup = frappe.db.get_value(
			"KPO Party",
			{"client": self.client, "party_type": self.party_type, "party_name": self.party_name, "name": ["!=", self.name]},
		)
		if dup:
			frappe.throw(f"{self.party_type} {self.party_name} already exists for this client.")

	def _validate_bank(self):
		if self.ifsc:
			self.ifsc = self.ifsc.strip().upper()
			if not IFSC_RE.match(self.ifsc):
				frappe.throw(f"IFSC {self.ifsc} is not valid. It is 11 characters: 4 letters, a zero, then 6 letters or digits.")
		if self.bank_account_no:
			self.bank_account_no = re.sub(r"[\s-]", "", str(self.bank_account_no))
			if not re.match(r"^[0-9A-Za-z]{6,20}$", self.bank_account_no):
				frappe.throw("Bank account number should be 6 to 20 letters or digits.")
		before = self.get_doc_before_save()
		changed = before and any((before.get(f) or "") != (self.get(f) or "") for f in BANK_FIELDS)
		if changed and not self.flags.verifying_bank:
			# any change to where money goes needs a fresh check by a Project Owner
			self.bank_verified, self.bank_verified_by, self.bank_verified_on = 0, None, None

	@frappe.whitelist()
	def verify_bank(self):
		roles = set(frappe.get_roles())
		if not roles & {"Project Owner", "Vertical Head", "KPO Admin", "System Manager"}:
			frappe.throw("Only a Project Owner can verify bank details.")
		if not (self.bank_account_no and self.ifsc and self.beneficiary_name):
			frappe.throw("Enter beneficiary name, account number and IFSC first.")
		if frappe.session.user != "Administrator" and before_bank_editor(self) == frappe.session.user:
			frappe.throw("Bank details must be verified by someone other than the person who entered them.")
		self.flags.verifying_bank = True
		self.bank_verified, self.bank_verified_by, self.bank_verified_on = 1, frappe.session.user, frappe.utils.now_datetime()
		self.save()
		return self.bank_verified


def before_bank_editor(doc):
	"""User who last changed a bank field, from the version log."""
	import json

	for v in frappe.get_all("Version", filters={"ref_doctype": doc.doctype, "docname": doc.name}, fields=["owner", "data"], order_by="creation desc", limit=20):
		try:
			changed = {c[0] for c in json.loads(v.data).get("changed", [])}
		except Exception:
			continue
		if changed & set(BANK_FIELDS):
			return v.owner
	return doc.owner
