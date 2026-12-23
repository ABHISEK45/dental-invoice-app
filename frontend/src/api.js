// Talks to the FastAPI backend, sending the Supabase sign-in token with every request.
// The chosen clinic is remembered in this browser; the backend checks the signed-in
// person works there on every request.

import { supabase } from "./supabase";

export const API_URL = import.meta.env.VITE_API_URL || "/api";

const CLINIC_KEY = "clinicId";
export const getClinicId = () => localStorage.getItem(CLINIC_KEY);
export const setClinicId = (id) => localStorage.setItem(CLINIC_KEY, String(id));
export const clearClinicId = () => localStorage.removeItem(CLINIC_KEY);

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function errorMessage(body, status) {
  const detail = body && body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join(" ")}: ${d.msg}`).join("; ");
  }
  return `Request failed (${status})`;
}

async function authHeaders() {
  const { data } = await supabase.auth.getSession();
  const token = data.session?.access_token;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function send(method, path, body) {
  const options = { method, headers: await authHeaders() };
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  return fetch(`${API_URL}${path}`, options);
}

export async function request(method, path, body) {
  const response = await send(method, path, body);
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(data, response.status), response.status);
  return data;
}

// Paths inside the current clinic: clinic("/patients") -> "/clinics/3/patients"
export const clinic = (path = "") => `/clinics/${getClinicId()}${path}`;

export const api = {
  get: (path) => request("GET", clinic(path)),
  post: (path, body) => request("POST", clinic(path), body),
  put: (path, body) => request("PUT", clinic(path), body),
  patch: (path, body) => request("PATCH", clinic(path), body),
};

async function fetchFile(path) {
  const response = await send("GET", clinic(path));
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new ApiError(errorMessage(data, response.status), response.status);
  }
  return URL.createObjectURL(await response.blob());
}

// Open a PDF in a new tab. The tab is opened straight away so pop-up blockers allow it.
export async function openPdf(kind, id) {
  const tab = window.open("", "_blank");
  try {
    const url = await fetchFile(`/${kind}/${id}/pdf`);
    if (tab) tab.location.href = url;
    else window.location.href = url;
  } catch (error) {
    if (tab) tab.document.body.textContent = `Couldn't open the PDF: ${error.message}`;
  }
}

export async function downloadFile(path, filename) {
  const url = await fetchFile(path);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

// Open WhatsApp with a message holding a 30-day link to the PDF.
export async function shareOnWhatsApp(kind, id) {
  const tab = window.open("", "_blank");
  try {
    const link = await api.post(`/${kind}/${id}/share`);
    if (tab) tab.location.href = link.whatsapp_url;
    else window.location.href = link.whatsapp_url;
  } catch (error) {
    if (tab) tab.document.body.textContent = `Couldn't share: ${error.message}`;
  }
}

export const logoUrl = () => fetchFile("/logo");
