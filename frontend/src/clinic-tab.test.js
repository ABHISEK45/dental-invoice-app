import { beforeEach, expect, test, vi } from "vitest";

const store = new Map();
beforeEach(() => {
  store.clear();
  vi.resetModules();
  vi.stubGlobal("localStorage", {
    getItem: (k) => store.get(k) ?? null,
    setItem: (k, v) => store.set(k, v),
    removeItem: (k) => store.delete(k),
  });
});

test("choosing another clinic in a second tab doesn't move this tab", async () => {
  const thisTab = await import("./api");
  thisTab.setClinicId(1);
  store.set("clinicId", "2"); // what a second tab does
  expect(thisTab.clinic("/patients")).toBe("/clinics/1/patients");
});
