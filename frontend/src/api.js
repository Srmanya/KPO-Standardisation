// Thin wrapper over Frappe's REST: POST /api/method/<path>
const BASE = "contetra_kpo.kpo.api.";

export class ApiError extends Error {}

function cleanMessage(data) {
	try {
		if (data._server_messages) {
			const msgs = JSON.parse(data._server_messages).map((m) => JSON.parse(m).message);
			return msgs.join("\n").replace(/<[^>]+>/g, "");
		}
	} catch (e) {}
	if (data.exception) return String(data.exception).split(":").slice(1).join(":").trim() || data.exception;
	return "Something went wrong";
}

export async function call(method, args = {}) {
	const full = method.includes(".") ? method : BASE + method;
	const res = await fetch(`/api/method/${full}`, {
		method: "POST",
		headers: {
			"Content-Type": "application/json",
			Accept: "application/json",
			"X-Frappe-CSRF-Token": window.csrf_token || "",
		},
		body: JSON.stringify(args),
		credentials: "same-origin",
	});
	let data = {};
	try {
		data = await res.json();
	} catch (e) {}
	if (res.status === 403 && !data.exc_type) {
		window.location.href = "/login?redirect-to=/kpo";
	}
	if (!res.ok || data.exc || data.exception) {
		throw new ApiError(cleanMessage(data));
	}
	return data.message;
}

export async function upload(file, { doctype, docname, fieldname, isPrivate = 1 } = {}) {
	const fd = new FormData();
	fd.append("file", file, file.name);
	fd.append("is_private", isPrivate);
	if (doctype) fd.append("doctype", doctype);
	if (docname) fd.append("docname", docname);
	if (fieldname) fd.append("fieldname", fieldname);
	const res = await fetch("/api/method/upload_file", {
		method: "POST",
		headers: { "X-Frappe-CSRF-Token": window.csrf_token || "", Accept: "application/json" },
		body: fd,
		credentials: "same-origin",
	});
	const data = await res.json();
	if (!res.ok || data.exc) throw new ApiError(cleanMessage(data));
	return data.message; // File doc: file_url, file_name
}
