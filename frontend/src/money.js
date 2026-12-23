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
