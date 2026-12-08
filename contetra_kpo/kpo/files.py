"""Reading uploaded xlsx / csv files with tolerant header detection."""
import csv
import io
import re
from datetime import date, datetime

import frappe
from frappe.utils import flt, getdate


def read_attachment(file_url):
	if not file_url:
		frappe.throw("Attach a file first.")
	f = frappe.get_doc("File", {"file_url": file_url})
	return f.file_name or file_url, f.get_content()


def rows_from_attachment(file_url):
	name, content = read_attachment(file_url)
	return rows_from_bytes(name, content)


def rows_from_bytes(name, content):
	name = (name or "").lower()
	if name.endswith(".csv") or name.endswith(".txt"):
		text = content.decode("utf-8-sig") if isinstance(content, bytes) else content
		return [list(r) for r in csv.reader(io.StringIO(text))]
	from openpyxl import load_workbook

	wb = load_workbook(io.BytesIO(content), data_only=True, read_only=True)
	ws = wb.worksheets[0]
	return [list(r) for r in ws.iter_rows(values_only=True)]


def _key(v):
	return re.sub(r"[^a-z0-9]", "", str(v or "").lower())


def find_header(rows, synonyms, required, max_scan=30):
	"""synonyms: {canonical: [possible header names]}. Returns (header_row_index, {canonical: col})."""
	syn = {canon: {_key(s) for s in names} for canon, names in synonyms.items()}
	for idx, row in enumerate(rows[:max_scan]):
		mapping = {}
		for col, cell in enumerate(row):
			k = _key(cell)
			if not k:
				continue
			for canon, keys in syn.items():
				if canon not in mapping and k in keys:
					mapping[canon] = col
		if all(r in mapping for r in required):
			return idx, mapping
	frappe.throw(
		"Could not find the header row. Expected columns like: "
		+ ", ".join(synonyms[r][0] for r in required)
	)


def records(rows, synonyms, required):
	h, mapping = find_header(rows, synonyms, required)
	out = []
	for row in rows[h + 1 :]:
		if not row or all(c in (None, "") for c in row):
			continue
		rec = {canon: (row[col] if col < len(row) else None) for canon, col in mapping.items()}
		out.append(rec)
	return out


def to_date(v):
	if v in (None, ""):
		return None
	if isinstance(v, datetime):
		return v.date()
	if isinstance(v, date):
		return v
	s = str(v).strip()
	for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d-%b-%Y", "%d %b %Y", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"):
		try:
			return datetime.strptime(s, fmt).date()
		except ValueError:
			pass
	return getdate(s)


def to_amount(v):
	if v in (None, ""):
		return 0.0
	if isinstance(v, (int, float)):
		return float(v)
	s = str(v).replace(",", "").replace("₹", "").strip()
	neg = s.startswith("(") and s.endswith(")")
	s = s.strip("()")
	if s.upper().endswith("DR") or s.upper().endswith("CR"):
		s = s[:-2].strip()
	return -flt(s) if neg else flt(s)


def save_file(doctype, name, filename, content, fieldname=None):
	f = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": filename,
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"attached_to_field": fieldname,
			"is_private": 1,
			"content": content,
		}
	)
	f.save(ignore_permissions=True)
	return f.file_url
