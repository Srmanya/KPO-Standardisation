"""Dummy data for two fictional clients. Run:
bench --site <site> execute contetra_kpo.kpo.demo.create_demo

Every name, GSTIN and PAN here is invented. GSTINs are generated to pass the
checksum so the validation rules can be exercised realistically.
"""
import csv
import io
import json
import random

import frappe
from frappe.utils import add_days, getdate, nowdate

from contetra_kpo.kpo.files import save_file
from contetra_kpo.kpo.gst import make_gstin

PASSWORD = "Demo@12345"

USERS = [
	("ja1@contetra.test", "Asha", "Junior Accountant"),
	("ja2@contetra.test", "Rohan", "Junior Accountant"),
	("po1@contetra.test", "Priya", "Project Owner"),
	("vh@contetra.test", "Vikram", "Vertical Head"),
	("admin@contetra.test", "Kavya", "KPO Admin"),
]

CLIENTS = [
	{
		"client_code": "ACME",
		"client_name": "Acme Foods Private Limited (demo)",
		"erp_system": "Tally Prime",
		"gstin": make_gstin("27", "AAACA1234A"),
		"team": [("ja1@contetra.test", 60)],
	},
	{
		"client_code": "BLUE",
		"client_name": "Bluestone Retail LLP (demo)",
		"erp_system": "Zoho Books",
		"gstin": make_gstin("29", "AAFFB5678B"),
		"team": [("ja2@contetra.test", 100), ("ja1@contetra.test", 40)],
	},
]

LEDGERS = [
	("Purchases: Raw Material", "5001", "Expense"),
	("Packing Material", "5002", "Expense"),
	("Professional Fees", "5101", "Expense"),
	("Freight Inward", "5102", "Expense"),
	("Rent", "5103", "Expense"),
	("Repairs and Maintenance", "5104", "Expense"),
	("Travel and Conveyance", "5105", "Expense"),
	("Bank Charges", "5106", "Expense"),
	("Salaries and Wages", "5201", "Expense"),
	("Sales: Domestic", "4001", "Income"),
	("Interest Income", "4101", "Income"),
	("Input CGST", "1301", "Duties and Taxes"),
	("Input SGST", "1302", "Duties and Taxes"),
	("Input IGST", "1303", "Duties and Taxes"),
	("Output CGST", "2301", "Duties and Taxes"),
	("Output SGST", "2302", "Duties and Taxes"),
	("Output IGST", "2303", "Duties and Taxes"),
	("TDS Payable", "2310", "Duties and Taxes"),
	("PF Payable", "2311", "Liability"),
	("Salary Payable", "2312", "Liability"),
	("Round Off", "5999", "Expense"),
	("Employee Reimbursement Payable", "2320", "Liability"),
	("HDFC Bank Current A/c", "1101", "Bank"),
	("Sundry Creditors", "2001", "Party"),
	("Sundry Debtors", "1201", "Party"),
	("Capital Account", "3001", "Equity"),
	("Loan from Director", "2401", "Liability"),
	("Provision for Expenses", "2330", "Liability"),
]

# name, type, state, pan, default ledger, tds, msme
PARTIES = [
	("Shree Ganesh Packaging", "Supplier", "27", "AABFS1111C", "Packing Material", None, 1),
	("Deccan Agro Traders", "Supplier", "27", "AAGFD2222D", "Purchases: Raw Material", None, 0),
	("Kaveri Logistics", "Supplier", "29", "AAHCK3333E", "Freight Inward", "194C", 0),
	("Mehta and Associates CA", "Supplier", "27", "AAJFM4444F", "Professional Fees", "194J", 0),
	("Sunrise Estates", "Supplier", "27", "ABCPS5555G", "Rent", "194I(b)", 0),
	("Coolair Services", "Supplier", "24", "AAKCC6666H", "Repairs and Maintenance", "194C", 1),
	("Metro Supermarkets", "Customer", "27", "AALCM7777J", "Sales: Domestic", None, 0),
	("Southern Hypermart", "Customer", "33", "AAMCS8888K", "Sales: Domestic", None, 0),
	("Asha Field Staff", "Employee", None, None, "Travel and Conveyance", None, 0),
]


def create_demo(reset=0):
	frappe.flags.in_demo = True
	if int(reset):
		_reset()
	_users()
	for c in CLIENTS:
		_client(c)
	frappe.db.commit()
	for c in CLIENTS:
		_packets(c["client_code"])
	frappe.db.commit()
	_bank_reco("ACME")
	_gst_reco("ACME")
	_payables("ACME")
	_month_close("ACME")
	frappe.db.commit()
	print("Demo ready. Users (password Demo@12345):", ", ".join(u[0] for u in USERS))


def _reset():
	for dt in [
		"KPO Export Batch", "KPO Bank Reconciliation", "KPO GST Reconciliation", "KPO Bulk Upload",
		"KPO Packet", "KPO Coding Rule", "KPO Token Ledger", "KPO Month Close", "KPO Inbox Item",
		"KPO Payment Batch", "KPO Vendor Reconciliation", "KPO AP Item",
	]:
		frappe.db.delete(dt)
	for c in CLIENTS:
		frappe.db.delete("KPO Party", {"client": c["client_code"]})
		frappe.db.delete("KPO PO Line", {"client": c["client_code"]})
		for d in frappe.get_all("KPO Dimension", filters={"client": c["client_code"]}, pluck="name"):
			frappe.delete_doc("KPO Dimension", d, force=True, ignore_permissions=True)
		if frappe.db.exists("KPO Client", c["client_code"]):
			frappe.db.set_value("KPO Client", c["client_code"], {f: None for f in (
				"input_cgst_ledger", "input_sgst_ledger", "input_igst_ledger", "output_cgst_ledger", "output_sgst_ledger",
				"output_igst_ledger", "tds_payable_ledger", "round_off_ledger", "employee_payable_ledger")})
		frappe.db.delete("KPO Ledger", {"client": c["client_code"]})
		frappe.db.delete("KPO Client Member", {"parent": c["client_code"]})
		frappe.db.delete("KPO Client", {"name": c["client_code"]})


def _users():
	for email, first, role in USERS:
		if not frappe.db.exists("User", email):
			u = frappe.get_doc({"doctype": "User", "email": email, "first_name": first, "send_welcome_email": 0, "user_type": "System User"})
			u.insert(ignore_permissions=True)
			u.new_password = PASSWORD
			u.save(ignore_permissions=True)
		u = frappe.get_doc("User", email)
		if role not in [r.role for r in u.roles]:
			u.add_roles(role)


def _client(c):
	code = c["client_code"]
	if not frappe.db.exists("KPO Client", code):
		frappe.get_doc(
			{
				"doctype": "KPO Client",
				"client_code": code,
				"client_name": c["client_name"],
				"erp_system": c["erp_system"],
				"status": "Active",
				"gstin": c["gstin"],
				"project_owner": "po1@contetra.test",
				"vertical_head": "vh@contetra.test",
				"team": [{"user": u, "member_role": "Junior Accountant", "allocation_pct": pct} for u, pct in c["team"]],
			}
		).insert(ignore_permissions=True)
	led = {}
	for name, code_, typ in LEDGERS:
		existing = frappe.db.get_value("KPO Ledger", {"client": code, "ledger_name": name})
		if not existing:
			existing = frappe.get_doc(
				{"doctype": "KPO Ledger", "client": code, "ledger_name": name, "ledger_code": code_, "ledger_type": typ}
			).insert(ignore_permissions=True).name
		led[name] = existing
	cl = frappe.get_doc("KPO Client", code)
	cl.update(
		{
			"input_cgst_ledger": led["Input CGST"], "input_sgst_ledger": led["Input SGST"], "input_igst_ledger": led["Input IGST"],
			"output_cgst_ledger": led["Output CGST"], "output_sgst_ledger": led["Output SGST"], "output_igst_ledger": led["Output IGST"],
			"tds_payable_ledger": led["TDS Payable"], "round_off_ledger": led["Round Off"],
			"employee_payable_ledger": led["Employee Reimbursement Payable"],
			"books_locked_till": add_days(nowdate(), -75),
		}
	)
	cl.save(ignore_permissions=True)
	for pname, ptype, state, pan, default, tds, msme in PARTIES:
		if frappe.db.get_value("KPO Party", {"client": code, "party_name": pname}):
			continue
		frappe.get_doc(
			{
				"doctype": "KPO Party",
				"client": code,
				"party_type": ptype,
				"party_name": pname,
				"party_code": pname[:4].upper(),
				"gstin": make_gstin(state, pan) if state else None,
				"pan": pan,
				"party_ledger": led["Sundry Debtors"] if ptype == "Customer" else (None if ptype == "Employee" else led["Sundry Creditors"]),
				"default_ledger": led[default] if ptype != "Supplier" or pname != "Deccan Agro Traders" else None,
				"tds_section": tds,
				"msme_registered": msme,
				"credit_days": 30 if msme else 60,
			}
		).insert(ignore_permissions=True)
	# chart classification, dimensions, PO register, modules
	from contetra_kpo.kpo import coa

	for l in frappe.get_all("KPO Ledger", filters={"client": code}, fields=["name", "ledger_name"]):
		head, _t, _c = coa.classify(l.ledger_name)
		if head:
			frappe.db.set_value("KPO Ledger", l.name, {"reporting_head": head, "mapping_source": "Rule"})
	coa.apply_restricted(code)
	if not frappe.db.exists("KPO Dimension", {"client": code}):
		if code == "ACME":
			frappe.get_doc({"doctype": "KPO Dimension", "client": code, "dimension_name": "Cost Centre", "required_for": "Expense ledgers",
				"values": [{"value": v} for v in ("Head Office", "Pune Plant", "Mumbai Depot")]}).insert(ignore_permissions=True)
		else:
			frappe.get_doc({"doctype": "KPO Dimension", "client": code, "dimension_name": "Profit Centre", "required_for": "Not mandatory",
				"values": [{"value": v} for v in ("Retail", "Online")]}).insert(ignore_permissions=True)
	if code == "ACME" and not frappe.db.exists("KPO PO Line", {"client": code}):
		deccan = frappe.db.get_value("KPO Party", {"client": code, "party_name": "Deccan Agro Traders"})
		for po, desc, qty, rate, rec in (("PO-1001", "Wheat flour 50kg", 2400, 50, 2400), ("PO-1002", "Sugar 50kg", 2000, 43, 1500)):
			frappe.get_doc({"doctype": "KPO PO Line", "client": code, "po_no": po, "po_date": add_days(nowdate(), -40), "party": deccan,
				"supplier_name": "Deccan Agro Traders", "description": desc, "qty": qty, "rate": rate, "amount": qty * rate, "received_qty": rec}).insert(ignore_permissions=True)
	coa.detect_modules(code)
	cl.reload()
	cl.email_alias = f"{code.lower()}.kpo@contetra.com"
	cl.setup_status = "Live"
	cl.save(ignore_permissions=True)

	# keyword rules the bank reco uses for bank only items
	for kw, ledger in (("CHRG", "Bank Charges"), ("INT CR", "Interest Income"), ("CHARGES", "Bank Charges")):
		if not frappe.db.exists("KPO Coding Rule", {"client": code, "keyword": kw}):
			frappe.get_doc(
				{"doctype": "KPO Coding Rule", "client": code, "keyword": kw, "ledger": led[ledger], "source": "Manual", "active": 1}
			).insert(ignore_permissions=True)


def _party(code, name):
	return frappe.db.get_value("KPO Party", {"client": code, "party_name": name})


def _ledger(code, name):
	return frappe.db.get_value("KPO Ledger", {"client": code, "ledger_name": name})


def _as(user):
	frappe.set_user(user)
	frappe.flags.pop("kpo_cache", None)


def _packets(code):
	random.seed(7 if code == "ACME" else 11)
	today = getdate(nowdate())
	base = add_days(today, -20)
	maker = "ja1@contetra.test" if code == "ACME" else "ja2@contetra.test"
	_as(maker)

	def pkt(ptype, party, docno, days, items, total=None, **kw):
		p = frappe.get_doc(
			{
				"doctype": "KPO Packet",
				"client": code,
				"packet_type": ptype,
				"party": _party(code, party) if party else None,
				"document_no": docno,
				"document_date": add_days(base, days),
				"received_on": add_days(base, days + 1),
				"items": items,
				"document_total": total,
				**kw,
			}
		)
		p.insert()
		return p

	def it(desc, tv, gst_rate, ledger=None, **kw):
		row = {"description": desc, "taxable_value": tv, "gst_rate": gst_rate, "ledger": _ledger(code, ledger) if ledger else None,
			"hsn_sac": "9965" if gst_rate else None}
		if code == "ACME":
			row["dims"] = json.dumps({"Cost Centre": "Pune Plant"})
		row.update(kw)
		return row

	created = []
	# clean intrastate purchases (tax computed by the engine from the rate)
	created.append(pkt("Purchase Invoice", "Shree Ganesh Packaging", "SGP/101", 1, [it("Corrugated boxes", 42000, 18)], 49560))
	created.append(pkt("Purchase Invoice", "Shree Ganesh Packaging", "SGP/117", 6, [it("Shrink wrap rolls", 18500, 18)], 21830))
	po = (lambda n: {"po_no": n}) if code == "ACME" else (lambda n: {})
	created.append(pkt("Purchase Invoice", "Deccan Agro Traders", "DAT-2291", 2, [it("Wheat flour 50kg", 120000, 5, "Purchases: Raw Material", qty=2400, rate=50, **po("PO-1001"))], 126000))
	# ACME: invoiced 2,000 bags but only 1,500 received against PO-1002
	created.append(pkt("Purchase Invoice", "Deccan Agro Traders", "DAT-2304", 9, [it("Sugar 50kg", 86000, 5, "Purchases: Raw Material", qty=2000, rate=43, **po("PO-1002"))], 90300))
	# interstate freight with TDS 194C over the single payment threshold
	created.append(pkt("Purchase Invoice", "Kaveri Logistics", "KL/8812", 3, [it("Freight Bengaluru to Pune", 64000, 18)], 75520))
	# professional fees with TDS 194J
	created.append(pkt("Purchase Invoice", "Mehta and Associates CA", "MA/26-27/044", 4, [it("Statutory audit fee", 75000, 18)], 88500))
	# rent: individual landlord, 194I(b)
	created.append(pkt("Purchase Invoice", "Sunrise Estates", "RENT-NOV", 5, [it("Office rent November", 85000, 18)], 100300))
	# EXCEPTION: interstate supplier billed CGST/SGST (wrong tax type)
	created.append(
		pkt(
			"Purchase Invoice", "Coolair Services", "CA/551", 7,
			[{"description": "AC servicing", "taxable_value": 12000, "gst_rate": 18, "cgst": 1080, "sgst": 1080}], 14160,
		)
	)
	# EXCEPTION: total on document does not tie
	created.append(pkt("Purchase Invoice", "Shree Ganesh Packaging", "SGP/122", 10, [it("Labels", 9000, 18)], 10820))
	# EXCEPTION: duplicate of SGP/101 typed differently
	created.append(pkt("Purchase Invoice", "Shree Ganesh Packaging", "SGP-0101", 11, [it("Corrugated boxes", 42000, 18)], 49560))
	# sales
	created.append(pkt("Sales Invoice", "Metro Supermarkets", f"{code}/S/0451", 8, [it("Biscuits assorted", 210000, 18)], 247800))
	created.append(pkt("Sales Invoice", "Southern Hypermart", f"{code}/S/0452", 12, [it("Biscuits assorted", 150000, 18)], 177000))
	# expense claim
	created.append(pkt("Expense Claim", "Asha Field Staff", "EXP-ASHA-11", 13, [it("Client visit travel", 4200, 0)], 4200))
	# payroll JV
	sal = frappe.get_doc(
		{
			"doctype": "KPO Packet",
			"client": code,
			"packet_type": "Payroll JV",
			"document_no": "PAYROLL-NOV",
			"document_date": add_days(base, 15),
			"received_on": add_days(base, 15),
			"narration": "Salary for November",
			"lines": [
				{"ledger": _ledger(code, "Salaries and Wages"), "debit": 640000, "dims": json.dumps({"Cost Centre": "Head Office"}) if code == "ACME" else None},
				{"ledger": _ledger(code, "PF Payable"), "credit": 46080},
				{"ledger": _ledger(code, "TDS Payable"), "credit": 38500},
				{"ledger": _ledger(code, "Salary Payable"), "credit": 555420},
			],
		}
	)
	sal.insert()
	created.append(sal)

	# move clean ones through the workflow: maker submits, checker approves
	clean = [p for p in created if p.status == "Checked"]
	for p in clean:
		p.reload()
		p.submit_for_review()
	_as("po1@contetra.test")
	for i, p in enumerate(clean):
		p.reload()
		if i == 1:
			p.return_to_maker("Attach the signed delivery challan before approval.")
		elif i < len(clean) - 2:
			p.approve()
	_as("Administrator")


def _bank_reco(code):
	_as("ja1@contetra.test")
	today = getdate(nowdate())
	d = lambda n: add_days(today, -30 + n)
	stmt = [
		("Date", "Narration", "Chq./Ref.No.", "Withdrawal Amt.", "Deposit Amt.", "Closing Balance"),
	]
	books = [("Date", "Vch No.", "Particulars", "Cheque No", "Debit", "Credit")]
	bal = 500000.0
	rows = [
		(1, "NEFT METRO SUPERMARKETS", "N123456", 0, 247800, "RCPT/001", "Metro Supermarkets", 1),
		(2, "CHQ PAID SHREE GANESH", "000451", 49560, 0, "PYMT/001", "Shree Ganesh Packaging", 1),
		(4, "RTGS DECCAN AGRO", "R998877", 126000, 0, "PYMT/002", "Deccan Agro Traders", 2),
		(6, "NEFT KAVERI LOGISTICS", "N445566", 74240, 0, "PYMT/003", "Kaveri Logistics", 1),
		(8, "SMS CHRG QTR", "", 236, 0, None, None, 0),
		(9, "INT CR SWEEP", "", 0, 1180, None, None, 0),
		(11, "IMPS SOUTHERN HYPERMART", "I778899", 0, 177000, "RCPT/002", "Southern Hypermart", 5),
	]
	for n, narr, ref, wd, dep, vch, part, lag in rows:
		bal += dep - wd
		stmt.append((d(n).strftime("%d/%m/%Y"), narr, ref, wd or "", dep or "", bal))
		if vch:
			books.append((d(n - lag).strftime("%d-%m-%Y"), vch, part, ref, dep or "", wd or ""))
	# issued in books, not yet presented
	books.append((d(12).strftime("%d-%m-%Y"), "PYMT/004", "Mehta and Associates CA", "000452", "", 81000))
	book_bal = 500000 + sum(float(r[4] or 0) - float(r[5] or 0) for r in books[1:])

	reco = frappe.get_doc(
		{
			"doctype": "KPO Bank Reconciliation",
			"client": code,
			"bank_ledger": _ledger(code, "HDFC Bank Current A/c"),
			"from_date": d(0),
			"to_date": d(14),
			"balance_as_per_books": book_bal,
		}
	).insert()
	reco.statement_file = save_file(reco.doctype, reco.name, "Demo HDFC statement.csv", _csv(stmt), "statement_file")
	reco.books_file = save_file(reco.doctype, reco.name, "Demo bank book from Tally.csv", _csv(books), "books_file")
	reco.save()
	reco.load_and_match()
	_as("Administrator")


def _gst_reco(code):
	_as("ja1@contetra.test")
	today = getdate(nowdate())
	approved = frappe.get_all(
		"KPO Packet",
		filters={"client": code, "packet_type": "Purchase Invoice", "status": ["in", ["Approved", "Exported"]]},
		fields=["party_gstin", "party_name", "document_no", "document_date", "taxable_total", "cgst_total", "sgst_total", "igst_total"],
	)
	b2b = {}
	for i, p in enumerate(approved):
		inv = {
			"inum": p.document_no if i != 0 else p.document_no.replace("/", "-"),  # typed differently
			"dt": p.document_date.strftime("%d-%m-%Y"),
			"val": 0,
			"pos": "27",
			"rev": "N",
			"itcavl": "Y",
			"items": [{"txval": float(p.taxable_total), "igst": float(p.igst_total), "cgst": float(p.cgst_total),
				"sgst": float(p.sgst_total) - (50 if i == 1 else 0)}],
		}
		b2b.setdefault(p.party_gstin, {"ctin": p.party_gstin, "trdnm": p.party_name, "inv": []})["inv"].append(inv)
	extra = make_gstin("27", "AAPCZ9999L")
	b2b[extra] = {"ctin": extra, "trdnm": "Zenith Stationers (not booked)", "inv": [
		{"inum": "ZS/77", "dt": add_days(today, -12).strftime("%d-%m-%Y"), "items": [{"txval": 3500, "cgst": 315, "sgst": 315, "igst": 0}]}
	]}
	data = {"data": {"gstin": frappe.db.get_value("KPO Client", code, "gstin"), "rtnprd": today.strftime("%m%Y"),
		"docdata": {"b2b": list(b2b.values())}}}
	reco = frappe.get_doc(
		{
			"doctype": "KPO GST Reconciliation",
			"client": code,
			"return_period": today.strftime("%m%Y"),
			"from_date": add_days(today, -40),
			"to_date": today,
		}
	).insert()
	reco.gstr2b_file = save_file(reco.doctype, reco.name, "Demo GSTR2B.json", json.dumps(data).encode(), "gstr2b_file")
	reco.save()
	reco.run_reconciliation()
	_as("Administrator")


def _csv(rows):
	buf = io.StringIO()
	csv.writer(buf).writerows(rows)
	return buf.getvalue().encode()


def _month_close(code):
	"""Last month's close with a demo trial balance carrying the Cost Centre column."""
	import calendar

	from contetra_kpo.kpo import close

	_as("po1@contetra.test")
	t = getdate(nowdate())
	y, m = (t.year, t.month - 1) if t.month > 1 else (t.year - 1, 12)
	period = f"{m:02d}{y}"
	if frappe.db.exists("KPO Month Close", {"client": code, "period": period}):
		_as("Administrator")
		return
	tb = [
		("Sales: Domestic", "Pune Plant", 0, 1850000), ("Sales: Domestic", "Mumbai Depot", 0, 1240000),
		("Purchases: Raw Material", "Pune Plant", 1210000, 0), ("Purchases: Raw Material", "Mumbai Depot", 640000, 0),
		("Packing Material", "Pune Plant", 96000, 0), ("Freight Inward", "Mumbai Depot", 74000, 0),
		("Salaries and Wages", "Head Office", 640000, 0), ("Rent", "Head Office", 85000, 0),
		("Professional Fees", "Head Office", 75000, 0), ("Bank Charges", "Head Office", 236, 0), ("Interest Income", "", 0, 1180),
		("HDFC Bank Current A/c", "", 594000, 0), ("Sundry Debtors", "", 1420000, 0), ("Sundry Creditors", "", 0, 1342000),
		("Input CGST", "", 41200, 0), ("Input SGST", "", 41200, 0), ("Output CGST", "", 0, 138600), ("Output SGST", "", 0, 138600),
		("TDS Payable", "", 0, 38500), ("Salary Payable", "", 0, 555420), ("PF Payable", "", 0, 46080),
	]
	diff = sum(r[3] - r[2] for r in tb)
	tb.append(("Capital Account", "", diff, 0) if diff > 0 else ("Capital Account", "", 0, -diff))
	rows = [("Ledger", "Cost Centre", "Debit", "Credit")] + tb
	doc = frappe.get_doc({"doctype": "KPO Month Close", "client": code, "period": period,
		"from_date": f"{y}-{m:02d}-01", "to_date": f"{y}-{m:02d}-{calendar.monthrange(y, m)[1]:02d}"}).insert()
	doc.tb_file = save_file(doc.doctype, doc.name, f"Demo trial balance {period}.csv", _csv(rows), "tb_file")
	close.refresh(doc)
	doc.save()
	_as("Administrator")


def _payables(code):
	"""Fictitious bank details, open payables, a proposed payment batch and a vendor reconciliation."""
	from contetra_kpo.kpo import payments, vendor_reco

	frappe.db.set_value("KPO Ledger", _ledger(code, "HDFC Bank Current A/c"), "bank_account_no", "000111222333")
	frappe.db.set_value("KPO Client", code, {"parties_as_of": nowdate(), "po_as_of": nowdate()})
	today = getdate(nowdate())
	bank = {
		"Shree Ganesh Packaging": ("SHREE GANESH PACKAGING", "000900100201", "DEMO0000101", "Micro", 1),
		"Deccan Agro Traders": ("DECCAN AGRO TRADERS", "000900100202", "DEMO0000102", None, 1),
		"Kaveri Logistics": ("KAVERI LOGISTICS PVT LTD", "000900100203", "DEMO0000103", None, 1),
		"Mehta and Associates CA": ("MEHTA AND ASSOCIATES", "000900100204", "DEMO0000104", None, 0),
		"Sunrise Estates": ("SUNRISE ESTATES", "000900100205", "DEMO0000105", None, 1),
		"Coolair Services": ("COOLAIR SERVICES", "", "", "Small", 0),
	}
	for name, (ben, acct, ifsc, cat, verified) in bank.items():
		p = frappe.get_doc("KPO Party", _party(code, name))
		p.beneficiary_name, p.bank_account_no, p.ifsc = ben, acct or None, ifsc or None
		if cat:
			p.msme_registered, p.msme_category = 1, cat
		p.save(ignore_permissions=True)
		if verified:
			p.db_set({"bank_verified": 1, "bank_verified_by": "po1@contetra.test", "bank_verified_on": frappe.utils.now_datetime()})
	d = lambda n: add_days(today, -n).strftime("%d-%m-%Y")
	rows = [["Party", "Bill No", "Bill Date", "Due Date", "Bill Amount", "Pending Amount"],
		["Shree Ganesh Packaging", "SGP/0088", d(52), "", 84960, "84,960.00 Cr"],
		["Shree Ganesh Packaging", "SGP/0101", d(20), "", 49560, "49,560.00 Cr"],
		["Deccan Agro Traders", "DAT-2291", d(70), d(35), 236000, "1,36,000.00 Cr"],
		["Deccan Agro Traders", "DAT-2304", d(12), d(-48), 90300, "90,300.00 Cr"],
		["Kaveri Logistics", "KL/556", d(80), d(50), 41300, "41,300.00 Cr"],
		["Kaveri Logistics", "Advance", d(15), "", 15000, "15,000.00 Dr"],
		["Mehta and Associates CA", "MA/2026/77", d(35), d(5), 59000, "59,000.00 Cr"],
		["Sunrise Estates", "SE/RENT/11", d(8), d(1), 225000, "2,25,000.00 Cr"],
		["Coolair Services", "CA/540", d(25), "", 14160, "14,160.00 Cr"],
		["Ramesh Hardware", "RH/17", d(130), "", 8260, "8,260.00 Cr"],
	]
	payments.load_open_items(code, save_file("KPO Client", code, "Demo open payables.csv", _csv(rows)), today)
	hold = frappe.db.get_value("KPO AP Item", {"client": code, "bill_no": "MA/2026/77"})
	frappe.db.set_value("KPO AP Item", hold, {"on_hold": 1, "hold_reason": "Fee dispute with client"})

	frappe.set_user("ja1@contetra.test")
	b = payments.propose(code, _ledger(code, "HDFC Bank Current A/c"), add_days(today, 1), add_days(today, 3), bank_balance=500000)
	b.save()
	frappe.set_user("Administrator")

	# vendor statement for Deccan Agro: one bill they raised that is not booked, our payment in transit
	vend = [["Date", "Invoice No", "Particulars", "Debit", "Credit"],
		[d(70), "DAT-2291", "Sales invoice", 236000, ""],
		[d(55), "NEFT 88213", "Payment received", "", 100000],
		[d(12), "DAT-2304", "Sales invoice", 90300, ""],
		[d(6), "DAT-2311", "Sales invoice", 47200, ""]]
	books = [["Date", "Vch No", "Particulars", "Debit", "Credit"],
		[d(70), "DAT-2291", "Purchase", "", 236000],
		[d(54), "PAY-0091", "HDFC Bank", 100000, ""],
		[d(12), "DAT-2304", "Purchase", "", 90300],
		[d(2), "PAY-0102", "HDFC Bank", 50000, ""]]
	v = frappe.get_doc({"doctype": "KPO Vendor Reconciliation", "client": code, "party": _party(code, "Deccan Agro Traders"), "to_date": today})
	v.insert(ignore_permissions=True)
	v.vendor_file = save_file(v.doctype, v.name, "Deccan Agro statement.csv", _csv(vend), "vendor_file")
	v.books_file = save_file(v.doctype, v.name, "Deccan Agro ledger from Tally.csv", _csv(books), "books_file")
	vendor_reco.load(v)
	vendor_reco.match(v)
	v.save(ignore_permissions=True)
