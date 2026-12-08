import { reactive } from "vue";

export const store = reactive({
	boot: null,
	client: localStorage.getItem("kpo_client") || "",
	counts: {},
	toasts: [],
});

export function setClient(c) {
	store.client = c || "";
	try {
		localStorage.setItem("kpo_client", store.client);
	} catch (e) {}
}

let id = 0;
export function toast(text, tone = "ok", ms = 3500) {
	const t = { id: ++id, text, tone };
	store.toasts.push(t);
	setTimeout(() => {
		const i = store.toasts.indexOf(t);
		if (i > -1) store.toasts.splice(i, 1);
	}, ms);
}
