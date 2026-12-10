"""End to end tests. Run:
bench --site <site> set-config allow_tests true
bench --site <site> run-tests --module contetra_kpo.kpo.tests.test_kpo
Requires demo data: bench --site <site> execute contetra_kpo.kpo.demo.create_demo
"""
import io

import frappe
try:
	from frappe.tests import IntegrationTestCase as FrappeTestCase
except ImportError:  # version 15
	from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, nowdate

from contetra_kpo.kpo import gst
from contetra_kpo.kpo.gst_reco import match as gst_match


DIMS = '{"Cost Centre": "Head Office"}'


def as_user(u):
	frappe.set_user(u)
	frappe.flags.pop("kpo_cache", None)


class TestGST(FrappeTestCase):
	def test_gstin_checksum(self):
		g = gst.make_gstin("27", "AAACA1234A")
		self.assertTrue(gst.is_valid_gstin(g))
		bad = g[:-1] + ("A" if g[-1] != "A" else "B")
		self.assertFalse(gst.is_valid_gstin(bad))
		self.assertFalse(gst.is_valid_gstin("27AAACA1234A1Z"))

	def test_invoice_normalisation(self):
		n = gst.normalise_invoice_no
		self.assertEqual(n("SGP/0101"), n("sgp-101"))
		self.assertEqual(n("INV 00045"), "INV45")
		self.assertNotEqual(n("A/101"), n("A/1010"))

	def test_2b_matching(self):
		g1 = gst.make_gstin("27", "AABFS1111C")
		twob = [
			{"gstin": g1, "name": "S", "invoice_no": "S/1", "invoice_date": None, "taxable": 100, "tax": 18},
			{"gstin": g1, "name": "S", "invoice_no": "X-9", "invoice_date": None, "taxable": 200, "tax": 36},
			{"gstin": g1, "name": "S", "invoice_no": "ONLY2B", "invoice_date": None, "taxable": 50, "tax": 9},
		]
		books = [
			{"gstin": g1, "name": "S", "invoice_no": "S-01", "invoice_date": None, "taxable": 100, "tax": 18},
			{"gstin": g1, "name": "S", "invoice_no": "X9-A", "invoice_date": None, "taxable": 200, "tax": 36},
			{"gstin": g1, "name": "S", "invoice_no": "ONLYBOOKS", "invoice_date": None, "taxable": 70, "tax": 12.6},
		]
		res = {r["invoice_no"]: r["status"] for r in gst_match(twob, books)}
		self.assertEqual(res["S/1"], "Matched")
		self.assertEqual(res["X-9"], "Probable Match")
		self.assertEqual(res["ONLY2B"], "Missing in Books")
		self.assertEqual(res["ONLYBOOKS"], "Missing in 2B")


class TestWorkflow(FrappeTestCase):
	def setUp(self):
		as_user("Administrator")

	def tearDown(self):
		as_user("Administrator")

	def _new(self, user="ja1@contetra.test", **kw):
		as_user(user)
		party = frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Shree Ganesh Packaging"})
		doc = {
			"doctype": "KPO Packet",
			"client": "ACME",
			"packet_type": "Purchase Invoice",
			"party": party,
			"document_no": frappe.generate_hash(length=8),
			"document_date": add_days(nowdate(), -2),
			"items": [{"description": "Boxes", "taxable_value": 1000, "gst_rate": 18, "hsn_sac": "4819", "dims": DIMS}],
			"document_total": 1180,
		}
		doc.update(kw)
		for it in doc.get("items") or []:
			it.setdefault("dims", DIMS)
			it.setdefault("hsn_sac", "4819")
		return frappe.get_doc(doc).insert()

	def test_engine_builds_balanced_journal(self):
		p = self._new()
		self.assertEqual(p.status, "Checked")
		self.assertEqual(p.cgst_total, 90)
		self.assertEqual(p.total_debit, p.total_credit)
		self.assertEqual(p.items[0].coding_source, "Party default")

	def test_maker_cannot_approve_own_work(self):
		p = self._new(user="po1@contetra.test")
		p.submit_for_review()
		self.assertRaises(frappe.PermissionError, p.approve)

	def test_junior_cannot_approve(self):
		p = self._new()
		p.submit_for_review()
		as_user("ja2@contetra.test")
		p.reload()
		self.assertRaises(frappe.PermissionError, p.approve)

	def test_locked_after_submit(self):
		p = self._new()
		p.submit_for_review()
		p.reload()
		p.narration = "edit after submit"
		self.assertRaises(frappe.ValidationError, p.save)

	def test_errors_block_submit_until_override(self):
		p = self._new(document_total=5000)
		self.assertEqual(p.status, "Exceptions")
		self.assertRaises(frappe.ValidationError, p.submit_for_review)
		as_user("po1@contetra.test")
		p.reload()
		for c in p.checks:
			if c.severity == "Error":
				c.overridden = 1
				c.override_note = "Client confirmed freight added on invoice"
		p.save()
		self.assertEqual(p.error_count, 0)

	def test_junior_cannot_override(self):
		p = self._new(document_total=5000)
		for c in p.checks:
			if c.severity == "Error":
				c.overridden = 1
				c.override_note = "x"
		self.assertRaises(frappe.ValidationError, p.save)

	def test_client_isolation(self):
		# ja2 is only on BLUE
		as_user("ja2@contetra.test")
		clients = {p.client for p in frappe.get_list("KPO Packet", fields=["client"], limit=500)}
		self.assertEqual(clients, {"BLUE"})
		acme = frappe.get_all("KPO Packet", filters={"client": "ACME"}, pluck="name", limit=1)[0]
		self.assertFalse(frappe.has_permission("KPO Packet", doc=acme))

	def test_learning(self):
		frappe.db.set_value("KPO Client", "ACME", "learn_after", 2)
		party = frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Deccan Agro Traders"})
		ledger = frappe.db.get_value("KPO Ledger", {"client": "ACME", "ledger_name": "Packing Material"})
		frappe.db.delete("KPO Coding Rule", {"client": "ACME", "party": party})
		for _ in range(2):
			p = self._new(party=party, items=[{"description": "Bags", "taxable_value": 1000, "gst_rate": 18, "ledger": ledger}], document_total=1180)
			p.submit_for_review()
			as_user("po1@contetra.test")
			p.reload()
			p.approve()
		p = self._new(party=party, items=[{"description": "Bags", "taxable_value": 500, "gst_rate": 18}], document_total=590)
		self.assertEqual(p.items[0].ledger, ledger)
		self.assertIn("Learned", p.items[0].coding_source)
		frappe.db.set_value("KPO Client", "ACME", "learn_after", 3)


class TestExport(FrappeTestCase):
	def test_export_batch_and_template(self):
		as_user("Administrator")
		from contetra_kpo.contetra_kpo.doctype.kpo_export_template.kpo_export_template import preview, save_from_designer

		name = save_from_designer(
			"Test ACME Tally",
			{"erp_system": "Tally Prime", "packet_type": "All Packet Types", "row_level": "Journal Line", "file_format": "xlsx", "date_format": "dd-mm-yyyy", "include_header": 1},
			[
				{"source_field": "posting_date", "column_header": "Date"},
				{"source_field": "__fixed__", "column_header": "Voucher Type", "fixed_value": "Journal"},
				{"source_field": "line_ledger", "column_header": "Ledger"},
				{"source_field": "line_signed_amount", "column_header": "Amount", "transform": "Negate"},
			],
		)
		pv = preview(name, client="ACME")
		self.assertEqual(pv["header"], ["Date", "Voucher Type", "Ledger", "Amount"])
		self.assertTrue(pv["rows"])
		self.assertEqual(pv["rows"][0][1], "Journal")

		# a row level change that drops line fields must be refused
		t = frappe.get_doc("KPO Export Template", name)
		t.row_level = "Document"
		self.assertRaises(frappe.ValidationError, t.save)

		as_user("ja1@contetra.test")
		approved = frappe.get_all("KPO Packet", filters={"client": "ACME", "status": "Approved", "packet_type": "Purchase Invoice"}, pluck="name")
		if not approved:
			return
		b = frappe.get_doc(
			{"doctype": "KPO Export Batch", "client": "ACME", "template": name, "packet_type": "Purchase Invoice",
			 "from_date": add_days(nowdate(), -90), "to_date": nowdate()}
		).insert()
		url = b.generate()
		b.reload()
		self.assertEqual(b.status, "Generated")
		self.assertEqual(b.packet_count, len(approved))
		self.assertEqual(frappe.db.get_value("KPO Packet", approved[0], "status"), "Exported")
		from openpyxl import load_workbook

		content = frappe.get_doc("File", {"file_url": url}).get_content()
		ws = load_workbook(io.BytesIO(content)).active
		self.assertEqual([c.value for c in ws[1]], ["Date", "Voucher Type", "Ledger", "Amount"])
		# exported packets cannot be picked again
		b2 = frappe.get_doc(
			{"doctype": "KPO Export Batch", "client": "ACME", "template": name, "packet_type": "Purchase Invoice",
			 "from_date": add_days(nowdate(), -90), "to_date": nowdate()}
		).insert()
		self.assertRaises(frappe.ValidationError, b2.generate)
		as_user("vh@contetra.test")
		b.reload()
		b.cancel_batch()
		self.assertEqual(frappe.db.get_value("KPO Packet", approved[0], "status"), "Approved")
		as_user("Administrator")


class TestAI(FrappeTestCase):
	def test_ai_off_by_default(self):
		from contetra_kpo.kpo import ai

		self.assertFalse(ai.is_enabled())
		self.assertRaises(ai.AIDisabled, ai.call, "x", "s", "u")


class TestWorkbenchAPI(FrappeTestCase):
	def tearDown(self):
		as_user("Administrator")

	def test_maker_flow_through_api(self):
		from contetra_kpo.kpo import api

		as_user("ja1@contetra.test")
		b = api.boot()
		self.assertEqual(b["role"], "Junior Accountant")
		self.assertFalse(b["is_checker"])
		party = api.search_party("ACME", "kaveri")[0]["name"]
		res = api.save_packet({
			"client": "ACME", "packet_type": "Purchase Invoice", "party": party, "document_no": frappe.generate_hash(length=6),
			"document_date": add_days(nowdate(), -1), "items": [{"description": "Freight", "taxable_value": 40000, "gst_rate": 18, "hsn_sac": "9965", "dims": DIMS}],
			"document_total": 47200,
		})
		self.assertEqual(res["doc"]["status"], "Checked")
		self.assertEqual(res["doc"]["igst_total"], 7200)
		self.assertIn("submit", res["actions"])
		name = res["doc"]["name"]
		self.assertIn(name, [r.name for r in api.queue("todo", client="ACME")])
		res = api.packet_action(name, "submit")
		self.assertEqual(res["doc"]["status"], "Ready for Review")
		self.assertNotIn("approve", res["actions"])
		as_user("po1@contetra.test")
		self.assertIn(name, [r.name for r in api.queue("review")])
		res = api.get_packet(name)
		self.assertIn("approve", res["actions"])
		res = api.packet_action(name, "approve")
		self.assertEqual(res["doc"]["status"], "Approved")

	def test_scoping_in_api(self):
		from contetra_kpo.kpo import api

		as_user("ja2@contetra.test")
		self.assertEqual({c.name for c in api.boot()["clients"]}, {"BLUE"})
		self.assertEqual({r.client for r in api.queue("approved")}, {"BLUE"} if api.queue("approved") else set())
		self.assertFalse(api.search_party("ACME", ""))


class TestOnboardingAndClose(FrappeTestCase):
	def tearDown(self):
		as_user("Administrator")

	def test_coa_rules(self):
		from contetra_kpo.kpo.coa import classify

		self.assertEqual(classify("HDFC Bank", "Bank Accounts")[0], "Cash and bank")
		self.assertEqual(classify("Axis OD", "Bank Accounts")[0], "Borrowings")
		self.assertEqual(classify("Raw material purchase", None)[0], "Cost of materials")
		self.assertEqual(classify("ABC Traders", "Sundry Creditors")[0], "Trade payables")
		self.assertEqual(classify("Audit fee", "Indirect Expenses")[0], "Administrative expenses")
		self.assertEqual(classify("Zxqv", None)[0], None)

	def test_modules_detected(self):
		from contetra_kpo.kpo.coa import client_modules

		mods = client_modules("ACME")
		for m in ("Purchase Invoice", "Sales Invoice", "Bank Reconciliation", "GST Reconciliation", "PO and GRN Matching", "Month Close"):
			self.assertIn(m, mods)

	def test_dimension_mandatory(self):
		as_user("ja1@contetra.test")
		party = frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Shree Ganesh Packaging"})
		p = frappe.get_doc({"doctype": "KPO Packet", "client": "ACME", "packet_type": "Purchase Invoice", "party": party,
			"document_no": frappe.generate_hash(length=6), "document_date": add_days(nowdate(), -1), "document_total": 1180,
			"items": [{"description": "Boxes", "taxable_value": 1000, "gst_rate": 18, "hsn_sac": "4819"}]}).insert()
		self.assertIn("DIM_MISSING", [c.check_code for c in p.checks])
		p.items[0].dims = '{"Cost Centre": "Nowhere"}'
		p.save()
		self.assertIn("DIM_VALUE", [c.check_code for c in p.checks])

	def test_ledger_nature(self):
		as_user("ja1@contetra.test")
		party = frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Shree Ganesh Packaging"})
		income = frappe.db.get_value("KPO Ledger", {"client": "ACME", "ledger_name": "Sales: Domestic"})
		p = frappe.get_doc({"doctype": "KPO Packet", "client": "ACME", "packet_type": "Purchase Invoice", "party": party,
			"document_no": frappe.generate_hash(length=6), "document_date": add_days(nowdate(), -1), "document_total": 1180,
			"items": [{"description": "Boxes", "taxable_value": 1000, "gst_rate": 18, "hsn_sac": "4819", "ledger": income, "dims": DIMS}]}).insert()
		self.assertIn("LEDGER_NATURE", [c.check_code for c in p.checks])

	def test_three_way_match(self):
		p = frappe.get_doc("KPO Packet", {"client": "ACME", "document_no": "DAT-2304"})
		self.assertIn("QTY_OVER_GRN", [c.check_code for c in p.checks])

	def test_month_close_pack(self):
		import json

		mc = frappe.get_doc("KPO Month Close", {"client": "ACME"})
		s = json.loads(mc.summary_json)
		self.assertEqual(s["tb_debit"], s["tb_credit"])
		self.assertAlmostEqual(s["gross_profit"], s["revenue"] - s["direct_costs"])
		self.assertIn("Cost Centre", s["by_dimension"])
		names = [c.check_name for c in mc.checklist]
		self.assertIn("Trial balance tallies", names)

	def test_inbox_without_ai(self):
		from contetra_kpo.kpo import inbox
		from contetra_kpo.kpo.files import save_file

		as_user("ja1@contetra.test")
		item = inbox._new_item("ACME", "test bill.pdf")
		import io

		from pypdf import PdfWriter

		w = PdfWriter()
		w.add_blank_page(width=200, height=200)
		w.add_metadata({"/Title": frappe.generate_hash()})
		buf = io.BytesIO()
		w.write(buf)
		item.file = save_file("KPO Inbox Item", item.name, "test bill.pdf", buf.getvalue(), "file")
		item.save()
		inbox.process_one(item.name)
		item.reload()
		self.assertEqual(item.status, "Needs Keying")
		self.assertTrue(item.packet)
		inbox2 = inbox._new_item("ACME", "same bill.pdf")
		inbox2.file = item.file
		inbox2.save()
		inbox.process_one(inbox2.name)
		inbox2.reload()
		self.assertEqual(inbox2.status, "Duplicate")

	def test_resource_allocation(self):
		from contetra_kpo.kpo import api

		as_user("vh@contetra.test")
		r = api.allocate("BLUE", "ja1@contetra.test", "Junior Accountant", 40)
		a = [x for x in r["alloc"] if x["client"] == "BLUE" and x["user"] == "ja1@contetra.test"][0]
		self.assertEqual(a["pct"], 40)
		as_user("ja1@contetra.test")
		self.assertRaises(frappe.PermissionError, api.resources)


class TestPayments(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")

	def _batch(self):
		from contetra_kpo.kpo import payments

		bank = frappe.db.get_value("KPO Ledger", {"client": "ACME", "ledger_type": "Bank"})
		frappe.db.sql("update `tabKPO Payment Batch` set status='Cancelled' where client='ACME' and status not in ('Paid','Cancelled')")
		as_user("ja1@contetra.test")
		return payments.propose("ACME", bank, frappe.utils.add_days(frappe.utils.nowdate(), 1), frappe.utils.add_days(frappe.utils.nowdate(), 3))

	def test_bank_change_clears_verification(self):
		p = frappe.get_doc("KPO Party", frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Deccan Agro Traders"}))
		self.assertTrue(p.bank_verified)
		p.bank_account_no = "000900199999"
		p.save()
		self.assertFalse(p.bank_verified)
		self.assertRaises(frappe.ValidationError, lambda: setattr(p, "ifsc", "BAD1") or p.save())
		frappe.db.rollback()

	def test_batch_checks_and_flow(self):
		from contetra_kpo.kpo import api, payments

		b = self._batch()
		codes = {c.check_code for c in b.checks}
		self.assertIn("PARTY", codes)  # supplier not in master
		self.assertIn("ADVANCE_OPEN", codes)
		msme_first = b.lines[0]
		self.assertTrue(msme_first.msme)
		self.assertTrue(all(l.payment_mode == ("RTGS" if l.pay_amount >= 200000 else "NEFT") for l in b.lines))
		# a second batch cannot pay the same bills again
		as_user("ja1@contetra.test")
		b2 = payments.propose("ACME", b.bank_ledger, b.payment_date, b.due_by)
		self.assertEqual(len(b2.lines), 0)
		frappe.db.set_value("KPO Payment Batch", b2.name, "status", "Cancelled")
		keep = [{"name": l.name, "pay_amount": l.pay_amount} for l in b.lines if l.party]
		api.pay_save(b.name, {"lines": keep})
		api.pay_action(b.name, "submit")
		self.assertRaises(frappe.PermissionError, api.pay_action, b.name, "approve")  # maker cannot approve
		as_user("po1@contetra.test")
		d = api.pay_action(b.name, "approve")
		self.assertEqual(d["status"], "Approved")
		self.assertTrue(d["bank_file"])
		as_user("ja1@contetra.test")
		api.pay_action(b.name, "uploaded", bank_reference="T1")
		d = api.pay_action(b.name, "result", all_paid=1)
		self.assertEqual(d["status"], "Paid")
		entries = [l["packet"] for l in d["lines"]]
		self.assertTrue(all(entries))
		pk = frappe.get_doc("KPO Packet", entries[0])
		self.assertEqual(pk.packet_type, "Payment")
		self.assertEqual(pk.status, "Approved")
		self.assertAlmostEqual(pk.total_debit, pk.total_credit)
		frappe.db.rollback()

	def test_unverified_bank_blocks(self):
		b = self._batch()
		p = frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Deccan Agro Traders"})
		frappe.db.set_value("KPO Party", p, "bank_verified", 0)
		b.save()
		self.assertIn("BANK_UNVERIFIED", {c.check_code for c in b.checks})
		frappe.db.rollback()

	def test_vendor_reco(self):
		v = frappe.get_last_doc("KPO Vendor Reconciliation")
		res = {(l.side, l.doc_no): l.match_status for l in v.lines}
		self.assertEqual(res[("Vendor", "DAT-2311")], "Missing in books")
		self.assertEqual(res[("Books", "PAY-0102")], "Missing in vendor statement")
		self.assertEqual(res[("Vendor", "NEFT 88213")], "Matched")
		self.assertAlmostEqual(v.unexplained, 0)


class TestSnapshots(FrappeTestCase):
	"""The ERP is the master: data copied from it is dated, refreshed by upload, and never trusted when stale."""

	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def test_stale_payables_block_batch(self):
		from contetra_kpo.kpo import payments

		frappe.db.set_value("KPO Client", "ACME", "ap_as_of", frappe.utils.add_days(frappe.utils.nowdate(), -5))
		b = frappe.get_last_doc("KPO Payment Batch", filters={"client": "ACME"})
		payments.run_checks(b)
		self.assertIn("STALE_PAYABLES", {c.check_code for c in b.checks if c.severity == "Error"})

	def test_supplier_list_refresh_from_erp(self):
		from contetra_kpo.kpo import api
		from contetra_kpo.kpo.files import save_file

		csv_ = "Name,Group,Bank Account No,IFSC,MSME\nDeccan Agro Traders,Sundry Creditors,000900188888,DEMO0000102,\n"
		r = api.parties_import("ACME", save_file("KPO Client", "ACME", "suppliers.csv", csv_.encode()))
		self.assertEqual(r["bank_changed"], 1)
		deccan = frappe.get_doc("KPO Party", frappe.db.get_value("KPO Party", {"client": "ACME", "party_name": "Deccan Agro Traders"}))
		self.assertFalse(deccan.bank_verified)
		self.assertTrue(deccan.bank_changed_on)
		self.assertIn("Deccan Agro Traders", r["no_gstin"])
		self.assertEqual(frappe.db.get_value("KPO Client", "ACME", "parties_as_of"), frappe.utils.getdate(frappe.utils.nowdate()))

	def test_new_supplier_created_in_erp(self):
		from contetra_kpo.kpo import api, gst, parties
		from contetra_kpo.kpo.files import save_file

		g = gst.make_gstin("27", "AAQCN1234K")
		as_user("ja1@contetra.test")
		pk = frappe.get_doc({"doctype": "KPO Packet", "client": "ACME", "packet_type": "Purchase Invoice", "doc_party_name": "Navkar Polymers",
			"party_gstin": g, "document_no": "NP/1", "document_date": frappe.utils.nowdate(),
			"items": [{"description": "Granules", "taxable_value": 1000, "gst_rate": 18, "ledger": frappe.db.get_value("KPO Ledger", {"client": "ACME", "ledger_type": "Expense"}), "hsn_sac": "3901", "dims": DIMS}]}).insert()
		self.assertIn("PARTY_NOT_IN_ERP", {c.check_code for c in pk.checks})
		self.assertFalse(frappe.db.exists("KPO Party", {"client": "ACME", "gstin": g}))  # nothing created on its own
		api.created_in_erp(pk.name)
		pk.reload()
		p = frappe.get_doc("KPO Party", pk.party)
		self.assertEqual((p.erp_status, p.gstin, p.pan), ("Confirmed by maker", g, "AAQCN1234K"))
		self.assertNotIn("PARTY_NOT_IN_ERP", {c.check_code for c in pk.checks})
		frappe.set_user("Administrator")
		# upload without it: flagged and the entry is blocked
		api.parties_import("ACME", save_file("KPO Client", "ACME", "s1.csv", b"Name,Group\nDeccan Agro Traders,Sundry Creditors\n"))
		self.assertEqual(frappe.db.get_value("KPO Party", p.name, "erp_status"), "Not found in last upload")
		pk.reload(); pk.save()
		self.assertIn("PARTY_NOT_FOUND_IN_ERP", {c.check_code for c in pk.checks})
		# created in the ERP under a slightly different name: GSTIN finds it
		api.parties_import("ACME", save_file("KPO Client", "ACME", "s2.csv", f"Name,Group,GSTIN\nNavkar Polymers Pvt Ltd,Sundry Creditors,{g}\n".encode()))
		self.assertEqual(frappe.db.get_value("KPO Party", p.name, "erp_status"), "In ERP")
		# a second invoice links by GSTIN alone
		self.assertEqual(parties.match("ACME", "Supplier", g, "Navkar Polymers Private Limited"), p.name)

	def test_payments_only_without_erp_payment_run(self):
		from contetra_kpo.kpo.coa import client_modules

		self.assertIn("Payments", client_modules("ACME"))  # Tally
		self.assertNotIn("Payments", client_modules("BLUE"))  # Zoho Books


class TestLedgerControls(FrappeTestCase):
	def tearDown(self):
		frappe.set_user("Administrator")
		frappe.db.rollback()

	def _led(self, name):
		return frappe.db.get_value("KPO Ledger", {"client": "ACME", "ledger_name": name})

	def _jv(self, user, dr, cr, source="Upload"):
		as_user(user)
		return frappe.get_doc({"doctype": "KPO Packet", "client": "ACME", "packet_type": "Journal", "source": source, "document_no": "JV-T1",
			"document_date": frappe.utils.nowdate(), "narration": "test",
			"lines": [{"ledger": dr, "debit": 1000, "dims": DIMS}, {"ledger": cr, "credit": 1000, "dims": DIMS}]}).insert()

	def test_default_restriction(self):
		self.assertTrue(frappe.db.get_value("KPO Ledger", self._led("Capital Account"), "restricted"))
		self.assertTrue(frappe.db.get_value("KPO Ledger", self._led("Loan from Director"), "restricted"))
		self.assertTrue(frappe.db.get_value("KPO Ledger", self._led("Provision for Expenses"), "restricted"))
		self.assertFalse(frappe.db.get_value("KPO Ledger", self._led("Rent"), "restricted"))

	def test_restricted_needs_project_owner(self):
		jv = self._jv("ja1@contetra.test", self._led("Rent"), self._led("Provision for Expenses"))
		self.assertIn("RESTRICTED_LEDGER", {c.check_code for c in jv.checks if c.severity == "Error"})
		jv2 = self._jv("po1@contetra.test", self._led("Rent"), self._led("Provision for Expenses"))
		self.assertIn("RESTRICTED_LEDGER", {c.check_code for c in jv2.checks if c.severity == "Info"})
		self.assertNotIn("RESTRICTED_LEDGER", {c.check_code for c in jv2.checks if c.severity == "Error"})

	def test_manual_override_kept_on_reupload(self):
		from contetra_kpo.kpo import api, coa

		api.ledger_update("ACME", self._led("Capital Account"), restricted=0)
		coa.apply_restricted("ACME")
		self.assertFalse(frappe.db.get_value("KPO Ledger", self._led("Capital Account"), "restricted"))

	def test_control_account_in_journal(self):
		jv = self._jv("ja1@contetra.test", self._led("Rent"), self._led("Sundry Creditors"))
		self.assertIn("CONTROL_IN_JV", {c.check_code for c in jv.checks if c.severity == "Error"})
		jv = self._jv("ja1@contetra.test", self._led("Bank Charges"), self._led("HDFC Bank Current A/c"))
		self.assertIn("CONTROL_IN_JV", {c.check_code for c in jv.checks})
		jv = self._jv("ja1@contetra.test", self._led("Bank Charges"), self._led("HDFC Bank Current A/c"), source="Bank Reconciliation")
		self.assertNotIn("CONTROL_IN_JV", {c.check_code for c in jv.checks})
		jv = self._jv("ja1@contetra.test", self._led("Travel and Conveyance"), self._led("Rent"))
		self.assertNotIn("CONTROL_IN_JV", {c.check_code for c in jv.checks})
