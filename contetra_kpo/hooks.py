app_name = "contetra_kpo"
app_title = "Contetra KPO"
app_publisher = "Contetra Private Limited"
app_description = "Standardised KPO delivery: work queues, rules engine, maker checker, ERP agnostic export"
app_email = "mayuresh@contetra.com"
app_license = "Proprietary"

add_to_apps_screen = [
	{
		"name": "contetra_kpo",
		"logo": "/assets/contetra_kpo/kpo-logo.svg",
		"title": "Contetra KPO",
		"route": "/kpo",
	}
]

app_include_js = ["/assets/contetra_kpo/js/kpo_common.js", "/assets/contetra_kpo/js/kpo_review.js"]

doctype_list_js = {"KPO Packet": "public/js/kpo_packet_list.js"}

after_install ="contetra_kpo.kpo.setup.after_install"
after_migrate = "contetra_kpo.kpo.setup.after_migrate"

# Client level data isolation: a Junior Accountant or Project Owner only sees
# clients they are assigned to. Vertical Head and System Manager see everything.
_CLIENT_SCOPED = [
	"KPO Packet",
	"KPO Ledger",
	"KPO Party",
	"KPO Coding Rule",
	"KPO Bank Reconciliation",
	"KPO GST Reconciliation",
	"KPO Export Batch",
	"KPO Bulk Upload",
	"KPO Token Ledger",
	"KPO Dimension",
	"KPO Inbox Item",
	"KPO PO Line",
	"KPO Month Close",
	"KPO AP Item",
	"KPO Payment Batch",
	"KPO Vendor Reconciliation",
]

permission_query_conditions = {dt: "contetra_kpo.kpo.permissions.query_conditions" for dt in _CLIENT_SCOPED}
permission_query_conditions["KPO Client"] = "contetra_kpo.kpo.permissions.client_query_conditions"

has_permission = {dt: "contetra_kpo.kpo.permissions.has_permission" for dt in _CLIENT_SCOPED}
has_permission["KPO Client"] = "contetra_kpo.kpo.permissions.client_has_permission"

scheduler_events = {
	"hourly": ["contetra_kpo.kpo.sla.flag_overdue"],
	"cron": {"*/5 * * * *": ["contetra_kpo.kpo.inbox.process_pending"]},
}
