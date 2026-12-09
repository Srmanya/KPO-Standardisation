// What each role does in the KPO Workbench. Shown from the sidebar ("Your role")
// and used by testers. Keep this in step with the menus in App.vue.
export const ROLES = {
	"Junior Accountant": {
		who: "Maker. Prepares the work for the clients you are allocated to.",
		menu: ["My work", "Reconciliations", "Payments"],
		daily: [
			"Open My work. New documents from the client's inbox arrive as entries.",
			"Open each entry in To do, complete it, and fix anything shown in red.",
			"Submit for review. It moves to With checker.",
			"If the checker returns it, it comes back under Needs fixing with the reason.",
			"Run bank and GST 2B reconciliations when asked, and prepare payment batches from open payables.",
		],
		cannot: ["Approve anything", "Generate ERP export files", "Change client setup or templates", "Verify supplier bank details"],
	},
	"Project Owner": {
		who: "Checker and project lead for your clients.",
		menu: ["My work", "Review", "Reconciliations", "Payments", "Exports", "Month close", "Clients", "Export Templates"],
		daily: [
			"Review: approve or return entries your makers submit. You cannot approve your own work.",
			"Exports: generate the ERP import file for approved entries and mark it uploaded once it is in the ERP.",
			"Payments: review batches, verify supplier bank details, download the bank file, record the bank result.",
			"Month close: load the trial balance, clear the checklist, sign off to lock the month.",
			"Clients: run the one time setup for a new client (chart of accounts, dimensions, suppliers, POs).",
		],
		cannot: ["See clients you are not allocated to", "Allocate people", "Change a client after it goes live"],
	},
	"Vertical Head": {
		who: "Lead across every client in the vertical.",
		menu: ["Overview", "Review", "Payments", "Exports", "Month close", "Clients", "Export Templates", "Resources"],
		daily: [
			"Overview: SLA, first time right and turnaround by client and person.",
			"Step in as checker on any client, reopen approved entries, cancel export batches.",
			"Change a client's setup after it is live.",
			"Load or reload demo data for testing (Clients page).",
		],
		cannot: [],
	},
	"KPO Admin": {
		who: "Delivery admin. Allocates people to clients.",
		menu: ["Resources", "Clients", "Overview"],
		daily: [
			"Resources: add people, create clients, allocate makers and the project lead to each client, set allocation %.",
			"Watch for anyone over allocated and any client without a lead.",
		],
		cannot: ["Prepare or approve accounting entries"],
	},
};

export const TESTERS = [
	{ email: "ja1@contetra.test", name: "Asha", role: "Junior Accountant", note: "ACME 60%, BLUE 40%" },
	{ email: "ja2@contetra.test", name: "Rohan", role: "Junior Accountant", note: "BLUE 100%" },
	{ email: "po1@contetra.test", name: "Priya", role: "Project Owner", note: "Lead for ACME and BLUE" },
	{ email: "vh@contetra.test", name: "Vikram", role: "Vertical Head", note: "All clients" },
	{ email: "admin@contetra.test", name: "Kavya", role: "KPO Admin", note: "Allocates people" },
];
