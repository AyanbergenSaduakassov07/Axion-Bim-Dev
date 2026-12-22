/** Ratio with three decimals that never rounds across 1: 1.0004 shows 1.001, 0.9996 shows 0.999. */
export function ratioText(x: number): string {
  const text = x.toFixed(3);
  if (x > 1 && Number(text) <= 1) return (Math.ceil(x * 1000) / 1000).toFixed(3);
  if (x < 1 && Number(text) >= 1) return (Math.floor(x * 1000) / 1000).toFixed(3);
  return text;
}

/** The self-weight factors the user must enter before a run; "" when nothing blocks. */
export function selfWeightBlock(f: { included: boolean; factor?: number; slsStated: boolean; sls?: number }): "factor" | "sls" | "" {
  if (!f.included) return "";
  if (f.factor == null) return "factor";
  return f.slsStated && f.sls == null ? "sls" : "";
}
