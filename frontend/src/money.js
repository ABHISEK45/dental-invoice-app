// Money is whole fils (1 AED = 100 fils), the same as the backend. Never use floats for it.

export function formatAED(fils) {
  const sign = fils < 0 ? "-" : "";
  const abs = Math.abs(fils);
  const dirhams = Math.floor(abs / 100).toLocaleString("en-US");
  const rest = String(abs % 100).padStart(2, "0");
  return `${sign}${dirhams}.${rest}`;
}

// "1,652.89" -> 165289. Returns null if the text isn't a valid amount.
export function parseAED(text) {
  const clean = String(text).replace(/[,\s]/g, "").replace(/^AED/i, "");
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(clean);
  if (!match) return null;
  return Number(match[1]) * 100 + Number((match[2] || "0").padEnd(2, "0"));
}

const VAT_PERCENT = { zero_rated: 0n, standard: 5n };

// Same maths as backend/app/plans.py plan_totals: the discount is shared by price
// (rounded down, leftover fils to the largest remainders), then VAT on each line.
// items: [{ price, vat_category }] in fils. Returns { discount, vat, total } or null.
export function planTotals(items, discount) {
  const prices = items.map((i) => BigInt(i.price));
  const subtotal = prices.reduce((a, b) => a + b, 0n);
  const off = BigInt(discount || 0);
  if (off > subtotal || off < 0n) return null;
  const shares = prices.map(() => 0n);
  if (off > 0n) {
    const exact = prices.map((price, i) => [off * price, i]);
    exact.forEach(([n, i]) => (shares[i] = n / subtotal));
    let leftover = off - shares.reduce((a, b) => a + b, 0n);
    const byRemainder = [...exact].sort((a, b) => {
      const ra = a[0] % subtotal, rb = b[0] % subtotal;
      return ra === rb ? a[1] - b[1] : rb > ra ? 1 : -1;
    });
    for (const [, i] of byRemainder) {
      if (leftover <= 0n) break;
      shares[i] += 1n;
      leftover -= 1n;
    }
  }
  let vat = 0n;
  items.forEach((item, i) => {
    const net = prices[i] - shares[i];
    const rate = VAT_PERCENT[item.vat_category] ?? 0n;
    vat += (2n * net * rate + 100n) / 200n; // half up, as round_div
  });
  return { discount: Number(off), vat: Number(vat), total: Number(subtotal - off + vat) };
}
