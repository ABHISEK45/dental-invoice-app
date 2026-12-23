import { describe, expect, it } from "vitest";
import { formatAED, parseAED } from "./money";

describe("money", () => {
  it("formats fils as AED", () => {
    expect(formatAED(165289)).toBe("1,652.89");
    expect(formatAED(5)).toBe("0.05");
    expect(formatAED(-50000)).toBe("-500.00");
  });

  it("parses AED text into fils without floating point errors", () => {
    expect(parseAED("1,652.89")).toBe(165289);
    expect(parseAED("0.1")).toBe(10);
    expect(parseAED("AED 2000")).toBe(200000);
    expect(parseAED("1.005")).toBeNull();
    expect(parseAED("-5")).toBeNull();
    expect(parseAED("abc")).toBeNull();
  });
});
