import { createContext, useContext } from "react";

// The signed-in person and their role in the current clinic.
export const SessionContext = createContext({ email: null, name: null, userId: null, role: null, clinicName: null, memberships: [], reloadMe: () => {} });
export const useSession = () => useContext(SessionContext);
export const useIsOwner = () => useSession().role === "owner";

// "Dr Sara Ahmed" -> "SA"; with no name, the first letter of the email.
export function initials(name, email) {
  const words = (name || "").replace(/^\s*(dr|prof|mr|mrs|ms)\b\.?(?=\s*\S)/i, "").trim().split(/\s+/).filter(Boolean);
  const first = (word) => [...word][0]; // a whole character, even an emoji
  if (words.length) return (first(words[0]) + (words.length > 1 ? first(words[words.length - 1]) : "")).toUpperCase();
  return (email || "?")[0].toUpperCase();
}
