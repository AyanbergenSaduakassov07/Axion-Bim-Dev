export function countCriticalFindings(blocking: readonly string[], reportOnlyKeys?: readonly string[]): number {
  if (!reportOnlyKeys?.length) return blocking.length;
  const reportOnly = new Set(reportOnlyKeys);
  return blocking.filter((key) => !reportOnly.has(key)).length;
}
