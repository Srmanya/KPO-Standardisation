import { createApp } from "vue";
import { createRouter, createWebHashHistory } from "vue-router";
import App from "./App.vue";
import "./style.css";
import Queue from "./views/Queue.vue";
import Payments from "./views/Payments.vue";
import Packet from "./views/Packet.vue";
import Review from "./views/Review.vue";
import Overview from "./views/Overview.vue";
import Recons from "./views/Recons.vue";
import BankRecon from "./views/BankRecon.vue";
import GstRecon from "./views/GstRecon.vue";
import Exports from "./views/Exports.vue";
import Templates from "./views/Templates.vue";
import Inbox from "./views/Inbox.vue";
import Resources from "./views/Resources.vue";
import ClientSetup from "./views/ClientSetup.vue";
import Clients from "./views/Clients.vue";
import MonthClose from "./views/MonthClose.vue";
import { store } from "./store";

const routes = [
	{ path: "/", redirect: () => { const b = store.boot || {}; return b.role === "Vertical Head" ? "/overview" : b.role === "KPO Admin" ? "/resources" : b.role === "Project Owner" ? "/review" : "/queue"; } },
	{ path: "/queue", component: Queue, meta: { title: "My work" } },
	{ path: "/payments", component: Payments, meta: { title: "Payments" } },
	{ path: "/payments/:name", component: Payments, meta: { title: "Payment batch" } },
	{ path: "/packet/new", component: Packet, meta: { title: "New Packet" } },
	{ path: "/packet/:name", component: Packet, meta: { title: "Packet" } },
	{ path: "/review", component: Review, meta: { title: "Review" } },
	{ path: "/overview", component: Overview, meta: { title: "Overview" } },
	{ path: "/recon", component: Recons, meta: { title: "Reconciliations" } },
	{ path: "/recon/bank/:name", component: BankRecon, meta: { title: "Bank Reconciliation" } },
	{ path: "/recon/gst/:name", component: GstRecon, meta: { title: "GST Reconciliation" } },
	{ path: "/exports", component: Exports, meta: { title: "Exports" } },
	{ path: "/templates", component: Templates, meta: { title: "Export Templates" } },
	{ path: "/templates/:name", component: Templates, meta: { title: "Export Templates" } },
	{ path: "/inbox", component: Inbox, meta: { title: "Inbox" } },
	{ path: "/resources", component: Resources, meta: { title: "Resources" } },
	{ path: "/clients", component: Clients, meta: { title: "Clients" } },
	{ path: "/setup/:name", component: ClientSetup, meta: { title: "Client setup" } },
	{ path: "/close", component: MonthClose, meta: { title: "Month close" } },
	{ path: "/close/:name", component: MonthClose, meta: { title: "Month close" } },
];

const router = createRouter({ history: createWebHashHistory(), routes });
router.afterEach((to) => { document.title = `${to.meta.title || "KPO"} · Contetra KPO`; });
createApp(App).use(router).mount("#app");
