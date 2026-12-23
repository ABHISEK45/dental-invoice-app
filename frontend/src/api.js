// Talks to the FastAPI backend, sending the Supabase sign-in token with every request.
// The chosen clinic is remembered in this browser; the backend checks the signed-in
// person works there on every request.

import { supabase } from "./supabase";

export const API_URL = import.meta.env.VITE_API_URL || "/api";

const CLINIC_KEY = "clinicId";
// Read once per tab: choosing another clinic in a second tab must not redirect this tab's
// saves to that clinic.
let clinicId = globalThis.localStorage?.getItem(CLINIC_KEY) ?? null;
export const getClinicId = () => clinicId;
export const setClinicId = (id) => {
  clinicId = String(id);
  localStorage.setItem(CLINIC_KEY, clinicId);
};
export const clearClinicId = () => {
  clinicId = null;
  localStorage.removeItem(CLINIC_KEY);
};

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

const FIELD_NAMES = {
  name: "Name",
  default_price: "Price",
  price: "Price",
  discount: "Discount",
  deposit: "Deposit",
  amount: "Amount",
  email: "Email",
  phone: "Phone",
  trn: "TRN",
  reason: "Reason",
  address: "Address",
};

// Turns the server's checks on a form into a sentence a receptionist can act on.
export function validationMessage(d) {
  const key = (d.loc || []).filter((part) => typeof part === "string" && part !== "body").pop() || "";
  const field = FIELD_NAMES[key] || key.replace(/_/g, " ");
  const label = field ? field.charAt(0).toUpperCase() + field.slice(1) : "This field";
  switch (d.type) {
    case "missing":
    case "string_too_short":
      return `${label} can't be empty`;
    case "string_too_long":
      return `${label} is too long`;
    case "less_than_equal":
      return `${label} is too large`;
    case "greater_than":
    case "greater_than_equal":
      return `${label} must be more than zero`;
    case "string_pattern_mismatch":
      if (key === "trn") return "TRN must be 15 digits";
      if (key.endsWith("_prefix")) return `${label} can only have English letters, numbers and - / _ .`;
      return `${label} isn't in the right format`;
    case "value_error":
      return key === "email" ? "Email isn't a valid address" : `${label}: ${d.msg}`;
    default:
      return `${label}: ${d.msg}`;
  }
}

function errorMessage(body, status) {
  const detail = body && body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map(validationMessage).join(". ");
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
  try {
    return await fetch(`${API_URL}${path}`, options);
  } catch {
    throw new ApiError("Can't reach the server. Check your internet connection and try again", 0);
  }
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
// With a title (the invoice number), the tab is named after it, not after the file's random address.
export async function openPdf(kind, id, title) {
  const tab = window.open("", "_blank");
  try {
    const url = await fetchFile(`/${kind}/${id}/pdf`);
    if (tab && title && showsPdfInPage()) showInTab(tab, url, title);
    else if (tab) tab.location.href = url;
    else window.location.href = url;
  } catch (error) {
    if (tab) tab.document.body.textContent = `Couldn't open the PDF: ${error.message}`;
  }
}

// Phones and tablets show a PDF inside a page as blank or only its first page; they get the file itself.
function showsPdfInPage() {
  const touch = /Android|iPhone|iPad|Mobile/i.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
  return navigator.pdfViewerEnabled !== false && !touch;
}

function showInTab(tab, url, title) {
  const doc = tab.document;
  doc.title = title;
  doc.body.style.margin = "0";
  const frame = doc.createElement("iframe");
  frame.src = url;
  frame.title = title;
  frame.style.cssText = "border:0;width:100vw;height:100vh;display:block";
  doc.body.replaceChildren(frame);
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
