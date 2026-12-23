import { createContext, useContext } from "react";

// The signed-in person and their role in the current clinic.
export const SessionContext = createContext({ email: null, name: null, userId: null, role: null, clinicName: null, memberships: [], reloadMe: () => {} });
export const useSession = () => useContext(SessionContext);
export const useIsOwner = () => useSession().role === "owner";

// "Sara Ahmed" -> "SA"; with no name, the first letter of the email.
export function initials(name, email) {
  const words = (name || "").trim().split(/\s+/).filter(Boolean);
  if (words.length) return (words[0][0] + (words.length > 1 ? words[words.length - 1][0] : "")).toUpperCase();
  return (email || "?")[0].toUpperCase();
}
