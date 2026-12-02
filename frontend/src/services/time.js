/** Safely parse backend UTC ISO timestamps (with or without trailing Z/offset). */
export function parseUtcDate(isoString) {
  if (!isoString) return null;
  const raw = String(isoString).trim();
  const hasTz = raw.endsWith('Z') || /[+-]\d{2}:?\d{2}$/.test(raw);
  const d = new Date(hasTz ? raw : `${raw}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}

export function formatLocalTime(isoString) {
  const d = parseUtcDate(isoString);
  return d ? d.toLocaleTimeString() : '—';
}

export function formatLocalDateTime(isoString) {
  const d = parseUtcDate(isoString);
  return d ? d.toLocaleString() : '—';
}
