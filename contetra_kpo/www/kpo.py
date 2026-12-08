import frappe

no_cache = 1


def get_context(context):
	if frappe.session.user == "Guest":
		frappe.local.flags.redirect_location = "/login?redirect-to=/kpo"
		raise frappe.Redirect
	from contetra_kpo import __version__

	context.csrf_token = frappe.sessions.get_csrf_token()
	context.version = __version__
	context.site_name = frappe.local.site
	context.no_header = 1
	context.no_breadcrumbs = 1
	return context
