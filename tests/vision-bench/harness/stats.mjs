// Statistics frozen with the gate (spec 032, contracts/gate.md "Statistics").

export function median(values) {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const mid = Math.floor(sorted.length / 2);
  return sorted.length % 2 === 1 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2;
}

/** Nearest rank: pXX = sorted[ceil(XX/100 · n) − 1]; n = 20 gives the 19th value for p95. */
export function percentile(values, pct) {
  if (values.length === 0) return null;
  const sorted = [...values].sort((a, b) => a - b);
  const rank = Math.max(1, Math.ceil((pct / 100) * sorted.length));
  return sorted[rank - 1];
}

/** Median absolute deviation. */
export function mad(values) {
  if (values.length === 0) return null;
  const m = median(values);
  return median(values.map((v) => Math.abs(v - m)));
}

/**
 * MAD/median. When the median is 0 the ratio is 0 if the MAD is 0 as well,
 * otherwise it is undefined (Infinity): the run is inconclusive.
 */
export function madRatio(values) {
  if (values.length === 0) return null;
  const m = median(values);
  const d = mad(values);
  if (m === 0) return d === 0 ? 0 : Infinity;
  return d / m;
}
