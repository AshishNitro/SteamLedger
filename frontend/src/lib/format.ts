const unitNames: Record<string, string> = { degC: "°C", degF: "°F", "x spread": "× spread", "x width": "× width" };

export function unitName(unit: string): string {
  return unitNames[unit] ?? unit;
}

function digitsFor(value: number): number {
  const size = Math.abs(value);
  if (size < 10) return 2;
  return size < 100 ? 1 : 0;
}

/** Purities near 100 differ only in the second decimal. Other measurements get their digits from the value. */
export function measureDigits(meaning: string): number | undefined {
  return meaning === "distillate_purity" ? 2 : undefined;
}

// A new formatter costs far more than its use, and the charts format numbers on every movement of the mouse.
const formatters = new Map<number, Intl.NumberFormat>();

function formatter(places: number): Intl.NumberFormat {
  let found = formatters.get(places);
  if (!found) {
    found = new Intl.NumberFormat("en-GB", {
      minimumFractionDigits: places,
      maximumFractionDigits: places,
      signDisplay: "negative",
    });
    formatters.set(places, found);
  }
  return found;
}

export function formatNumber(value: number | null, digits?: number): string {
  return value === null ? "No data" : formatter(digits ?? digitsFor(value)).format(value);
}

/** Three digits, for a value that only has to show its size, such as 0.00101 or 4,540. */
export function formatRough(value: number): string {
  return new Intl.NumberFormat("en-GB", { maximumSignificantDigits: 3, signDisplay: "negative" }).format(value);
}

export function formatMeasure(value: number | null, unit: string, digits?: number): string {
  if (value === null) return formatNumber(value);
  return unit === "%" ? `${formatNumber(value, digits)}%` : `${formatNumber(value, digits)} ${unitName(unit)}`;
}

/** Share from 0 to 1. Never rounds up to 100% or down to 0%. */
export function formatShare(share: number, digits = 0): string {
  const step = 10 ** -digits;
  const percent = share * 100;
  if (percent > 0 && percent < step) return `<${step}%`;
  const rounded = percent < 100 ? Math.min(percent, 100 - step) : percent;
  return `${rounded.toFixed(digits)}%`;
}

export function formatDuration(hours: number): string {
  if (hours < 1) return `${Math.round(hours * 60)} min`;
  if (hours < 48) return `${Number(hours.toFixed(1))} h`;
  return `${Number((hours / 24).toFixed(1))} days`;
}

export function formatMoney(amount: number, currency: string): string {
  return new Intl.NumberFormat("en-GB", { style: "currency", currency, maximumFractionDigits: 0 }).format(amount);
}

export function formatBytes(bytes: number): string {
  if (bytes < 1000) return `${bytes} B`;
  return bytes < 1_000_000 ? `${Math.round(bytes / 1000)} kB` : `${(bytes / 1_000_000).toFixed(1)} MB`;
}

export function count(amount: number, one: string, many = `${one}s`): string {
  return `${amount.toLocaleString("en-GB")} ${amount === 1 ? one : many}`;
}
