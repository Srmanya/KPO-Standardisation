const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2, minimumFractionDigits: 2 });
const inr0 = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });

const sign = (n) => (Number(n) < 0 ? "−" : "");
export const money = (v) => (v === null || v === undefined || v === "" ? "–" : sign(v) + "₹" + inr.format(Math.abs(Number(v))));
export const money0 = (v) => (v === null || v === undefined || v === "" ? "–" : sign(v) + "₹" + inr0.format(Math.abs(Number(v))));
export const num = (v) => (v === null || v === undefined ? "–" : inr0.format(Number(v)));

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function date(v) {
	if (!v) return "–";
	const d = new Date(String(v).replace(" ", "T"));
	if (isNaN(d)) return v;
	return `${String(d.getDate()).padStart(2, "0")} ${MON[d.getMonth()]} ${d.getFullYear()}`;
}
export function datetime(v) {
	if (!v) return "–";
	const d = new Date(String(v).replace(" ", "T"));
	if (isNaN(d)) return v;
	return `${date(v)}, ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}
export function ago(v) {
	if (!v) return "";
	const d = new Date(String(v).replace(" ", "T"));
	const s = (Date.now() - d.getTime()) / 1000;
	if (s < 60) return "just now";
	if (s < 3600) return `${Math.floor(s / 60)}m ago`;
	if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
	return `${Math.floor(s / 86400)}d ago`;
}
export function sla(hoursLeft, overdue) {
	if (hoursLeft === null || hoursLeft === undefined) return { text: "No SLA", tone: "muted" };
	const h = Math.abs(hoursLeft);
	const t = h < 24 ? `${Math.round(h)}h` : `${Math.round(h / 24)}d`;
	if (overdue) return { text: `${t} overdue`, tone: "danger" };
	if (hoursLeft < 8) return { text: `due in ${t}`, tone: "warn" };
	return { text: `due in ${t}`, tone: "ok" };
}
export const today = () => new Date().toISOString().slice(0, 10);
export const addDays = (n) => new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
import { store } from "./store";
export const userName = (email) => (store.boot?.users?.[email]) || (email === "Administrator" ? "Administrator" : (email || "").split("@")[0].replace(/[._]/g, " ").replace(/\b\w/g, (c) => c.toUpperCase()));
