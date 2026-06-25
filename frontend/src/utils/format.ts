/** Formatting helpers. */
export function formatRp(amount: number): string {
  if (Number.isNaN(amount) || amount === null || amount === undefined) return "Rp 0";
  const sign = amount < 0 ? "-" : "";
  const abs = Math.abs(Math.round(amount));
  const formatted = abs.toLocaleString("id-ID");
  return `${sign}Rp ${formatted}`;
}

export function formatTime(iso?: string | null): string {
  if (!iso) return "-";
  try {
    return new Date(iso).toLocaleTimeString("id-ID", {
      hour: "2-digit", minute: "2-digit",
    });
  } catch { return "-"; }
}

export function formatDateLong(iso?: string | null): string {
  if (!iso) return "-";
  try {
    return new Date(iso).toLocaleDateString("id-ID", {
      weekday: "long", day: "numeric", month: "long", year: "numeric",
    });
  } catch { return "-"; }
}
