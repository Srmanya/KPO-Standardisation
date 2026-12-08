import frappe

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/kpo"
		raise frappe.Redirect
	import hashlib
	import os

	from contetra_kpo import __version__

	# cache key from the bundle's own content, so every deploy reaches the browser
	bundle = frappe.get_app_path("contetra_kpo", "public", "kpo", "kpo.js")
	try:
		with open(bundle, "rb") as fh:
			asset_v = hashlib.md5(fh.read()).hexdigest()[:10]
	except OSError:
		asset_v = __version__
	context.csrf_token = frappe.sessions.get_csrf_token()
	context.version = asset_v
	context.site_name = frappe.local.site
	context.no_header = 1
	context.no_breadcrumbs = 1
	return context
