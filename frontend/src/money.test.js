import { describe, expect, it } from "vitest";
import { formatAED, parseAED, planTotals } from "./money";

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

describe("planTotals", () => {
  it("matches the backend for the live-check plan", () => {
    const t = planTotals(
      [{ price: 150000, vat_category: "zero_rated" }, { price: 100000, vat_category: "standard" }],
      10000,
    );
    expect(t).toEqual({ discount: 10000, vat: 4800, total: 244800 });
  });
  it("rounds VAT half up and refuses a discount above the price", () => {
    expect(planTotals([{ price: 10, vat_category: "standard" }], 0).vat).toBe(1); // 0.5 fils -> 1
    expect(planTotals([{ price: 100, vat_category: "standard" }], 200)).toBeNull();
  });
});
