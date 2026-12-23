// Talks to the FastAPI backend. Until sign-in is added, the clinic id is kept in
// this browser and goes in every URL, the same way the backend expects it.

export const API_URL = import.meta.env.VITE_API_URL || "/api";

const CLINIC_KEY = "clinicId";
export const getClinicId = () => localStorage.getItem(CLINIC_KEY);
export const setClinicId = (id) => localStorage.setItem(CLINIC_KEY, String(id));
export const clearClinicId = () => localStorage.removeItem(CLINIC_KEY);

export class ApiError extends Error {}

function errorMessage(body, status) {
  const detail = body && body.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((d) => `${(d.loc || []).slice(1).join(" ")}: ${d.msg}`).join("; ");
  }
  return `Request failed (${status})`;
}

export async function request(method, path, body) {
  const options = { method, headers: {} };
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  const response = await fetch(`${API_URL}${path}`, options);
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new ApiError(errorMessage(data, response.status));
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

export const pdfUrl = (kind, id) => `${API_URL}${clinic(`/${kind}/${id}/pdf`)}`;
