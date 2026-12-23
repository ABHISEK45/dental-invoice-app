import { describe, expect, it } from "vitest";
import { validationMessage } from "./api";

describe("validationMessage", () => {
  it("explains form errors in plain words", () => {
    expect(validationMessage({ type: "string_too_short", loc: ["body", "name"], msg: "x" })).toBe("Name can't be empty");
    expect(validationMessage({ type: "less_than_equal", loc: ["body", "default_price"], msg: "x" })).toBe("Price is too large");
    expect(validationMessage({ type: "less_than_equal", loc: ["body", "items", 0, "price"], msg: "x" })).toBe("Price is too large");
    expect(validationMessage({ type: "string_pattern_mismatch", loc: ["body", "trn"], msg: "x" })).toBe("TRN must be 15 digits");
    expect(validationMessage({ type: "value_error", loc: ["body", "email"], msg: "x" })).toBe("Email isn't a valid address");
  });
});
