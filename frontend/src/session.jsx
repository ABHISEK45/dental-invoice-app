import { createContext, useContext } from "react";

// The signed-in person and their role in the current clinic.
export const SessionContext = createContext({ email: null, userId: null, role: null, clinicName: null, memberships: [] });
export const useSession = () => useContext(SessionContext);
export const useIsOwner = () => useSession().role === "owner";
