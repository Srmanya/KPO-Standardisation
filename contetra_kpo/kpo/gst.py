"""GST helpers: GSTIN validation, state codes and tax type."""
import re

GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")
_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"

# Current slabs plus legacy slabs, so older invoices still validate.
VALID_GST_RATES = {0.0, 0.1, 0.25, 1.0, 1.5, 3.0, 5.0, 6.0, 7.5, 12.0, 18.0, 28.0, 40.0}

STATE_CODES = {
	"01": "Jammu and Kashmir", "02": "Himachal Pradesh", "03": "Punjab", "04": "Chandigarh",
	"05": "Uttarakhand", "06": "Haryana", "07": "Delhi", "08": "Rajasthan", "09": "Uttar Pradesh",
	"10": "Bihar", "11": "Sikkim", "12": "Arunachal Pradesh", "13": "Nagaland", "14": "Manipur",
	"15": "Mizoram", "16": "Tripura", "17": "Meghalaya", "18": "Assam", "19": "West Bengal",
	"20": "Jharkhand", "21": "Odisha", "22": "Chhattisgarh", "23": "Madhya Pradesh", "24": "Gujarat",
	"26": "Dadra and Nagar Haveli and Daman and Diu", "27": "Maharashtra", "29": "Karnataka",
	"30": "Goa", "31": "Lakshadweep", "32": "Kerala", "33": "Tamil Nadu", "34": "Puducherry",
	"35": "Andaman and Nicobar Islands", "36": "Telangana", "37": "Andhra Pradesh", "38": "Ladakh",
	"97": "Other Territory",
}


def normalise_gstin(value):
	return (value or "").strip().upper().replace(" ", "")


def gstin_checksum(first14):
	total = 0
	for i, ch in enumerate(first14):
		val = _CHARS.index(ch)
		prod = val * (1 if i % 2 == 0 else 2)
		total += prod // 36 + prod % 36
	return _CHARS[(36 - total % 36) % 36]


def is_valid_gstin(value):
	g = normalise_gstin(value)
	if not GSTIN_RE.match(g):
		return False
	if g[:2] not in STATE_CODES:
		return False
	return gstin_checksum(g[:14]) == g[14]


def make_gstin(state_code, pan, entity="1"):
	"""Builds a checksum valid GSTIN. Used for demo data and tests."""
	body = f"{state_code}{pan}{entity}Z"
	return body + gstin_checksum(body)


def state_from_gstin(value):
	g = normalise_gstin(value)
	return g[:2] if len(g) >= 2 and g[:2].isdigit() else None


def pan_from_gstin(value):
	g = normalise_gstin(value)
	return g[2:12] if len(g) >= 12 else None


def is_company_pan(pan):
	"""4th character of PAN: C company, F firm, others treated as non individual too except P and H."""
	pan = (pan or "").upper()
	if len(pan) < 4:
		return False
	return pan[3] not in ("P", "H")


def expected_tax_type(supplier_state, place_of_supply):
	if not supplier_state or not place_of_supply:
		return None
	return "IGST" if supplier_state != place_of_supply else "CGST_SGST"


def normalise_invoice_no(value):
	"""SGP/0101, SGP-101 and sgp 101 all become SGP101: separators dropped,
	leading zeros removed from every numeric run."""
	s = re.sub(r"[^A-Z0-9]", "", (value or "").upper())
	return "".join(str(int(part)) if part.isdigit() else part for part in re.findall(r"[A-Z]+|[0-9]+", s))
