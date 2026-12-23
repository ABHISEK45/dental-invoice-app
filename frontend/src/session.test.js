import { expect, test } from "vitest";
import { initials } from "./session";

test("initials skip titles and fall back to the email", () => {
  expect(initials("Dr Sara Ahmed", "x@example.com")).toBe("SA");
  expect(initials("Dr. Sara", "x@example.com")).toBe("S");
  expect(initials("Drew Barry", "x@example.com")).toBe("DB");
  expect(initials("Dr", "x@example.com")).toBe("D");
  expect(initials("سارة أحمد", "x@example.com")).toBe("سأ");
  expect(initials("", "x@example.com")).toBe("X");
});
