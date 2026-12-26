import type { Meta, Rules } from "../src/api/types";

const flow = ["t/h", "kg/h", "kg/min", "kg/s", "lb/h", "klb/h"];
const temperature = ["degC", "degF", "K"];
const pressure = ["bar", "bar(g)", "mbar", "kPa", "kPa(g)", "MPa", "psi", "psi(g)", "mmHg"];
const composition = ["wt%", "kg/kg", "ppm(w)"];

export const meta: Meta = {
  app_name: "Columnwise",
  demo_login: { email: "engineer@demo.example", password: "demo" },
  max_upload_mb: 100,
  timezones: ["Europe/Berlin", "Europe/London", "America/Chicago", "Asia/Kolkata", "UTC"],
  event_types: [
    { id: "shutdown", label: "Shutdown", excluded: true, help: "The column did not produce. The app excludes this time." },
    { id: "grade_change", label: "Grade change", excluded: true, help: "The change to a new grade. The app excludes the transition." },
    { id: "calibration", label: "Calibration", excluded: true, help: "A sensor was under test. The app excludes this time." },
    { id: "quality_override", label: "Quality override", excluded: true, help: "Operation outside the normal quality targets. The app excludes this time." },
    { id: "maintenance", label: "Maintenance", excluded: false, help: "The app shows this time on the charts but still uses the data." },
  ],
  meanings: [
    { id: "feed_flow", label: "Feed flow", group: "flow", source: "historian", required: true, unit: "t/h", units: flow, help: "Mass flow into the column." },
    { id: "distillate_flow", label: "Distillate flow", group: "flow", source: "historian", required: true, unit: "t/h", units: flow, help: "Top product that leaves the system. Do not use reflux here." },
    { id: "bottoms_flow", label: "Bottoms flow", group: "flow", source: "historian", required: true, unit: "t/h", units: flow, help: "Liquid that leaves the bottom of the column." },
    { id: "reflux_flow", label: "Reflux flow", group: "flow", source: "historian", required: false, unit: "t/h", units: flow, help: "Condensed top product that returns to the column. Used as evidence only." },
    { id: "steam_flow", label: "Reboiler steam flow", group: "steam", source: "historian", required: true, unit: "t/h", units: flow, help: "Steam mass flow to the reboiler." },
    { id: "steam_pressure", label: "Steam pressure", group: "steam", source: "historian", required: false, unit: "bar", units: pressure, help: "Needed for reboiler duty." },
    { id: "steam_temperature", label: "Steam temperature", group: "steam", source: "historian", required: false, unit: "degC", units: temperature, help: "Needed for reboiler duty." },
    { id: "condensate_temperature", label: "Condensate temperature", group: "steam", source: "historian", required: false, unit: "degC", units: temperature, help: "Needed for reboiler duty. Also helps to check steam traps." },
    { id: "column_pressure", label: "Column pressure", group: "column", source: "historian", required: true, unit: "bar", units: pressure, help: "Pressure at the top of the column." },
    { id: "column_dp", label: "Column pressure drop", group: "column", source: "historian", required: false, unit: "mbar", units: ["mbar", "bar", "kPa", "psi", "mmHg", "inH2O"], help: "Bottom pressure minus top pressure. A fast rise can indicate flooding." },
    { id: "top_temperature", label: "Top temperature", group: "column", source: "historian", required: true, unit: "degC", units: temperature, help: "Temperature at the top of the column." },
    { id: "bottom_temperature", label: "Bottom temperature", group: "column", source: "historian", required: true, unit: "degC", units: temperature, help: "Temperature at the bottom of the column." },
    { id: "feed_temperature", label: "Feed temperature", group: "column", source: "historian", required: false, unit: "degC", units: temperature, help: "Used as evidence. A colder feed needs more steam." },
    { id: "distillate_purity", label: "Distillate purity", group: "quality", source: "lab", required: true, unit: "wt%", units: composition, help: "Laboratory result with its sample time." },
    { id: "feed_composition", label: "Feed composition", group: "quality", source: "lab", required: false, unit: "wt%", units: composition, help: "Light component in the feed. Without it, the expected range is wider." },
  ],
};

const fields: Rules["fields"] = [
  { id: "gap_minutes", label: "Gap", group: "Data quality", unit: "min", help: "Flag missing values that last at least this long.", minimum: 1, maximum: 1440, step: 1 },
  { id: "stuck_minutes", label: "Stuck sensor", group: "Data quality", unit: "min", help: "Flag a sensor that repeats exactly the same value for this long.", minimum: 10, maximum: 2880, step: 10 },
  { id: "max_balance_error_pct", label: "Material balance error", group: "Data quality", unit: "%", help: "Reject a period when feed differs from distillate plus bottoms by more.", minimum: 0.1, maximum: 25, step: 0.1 },
  { id: "lab_validity_hours", label: "Laboratory result valid", group: "Data quality", unit: "h", help: "Without its own sample, a period uses the last earlier result for at most this long.", minimum: 0, maximum: 168, step: 0.5 },
  { id: "window_minutes", label: "Stability window", group: "Stable periods", unit: "min", help: "Look at changes inside a moving window of this length.", minimum: 15, maximum: 720, step: 5 },
  { id: "max_feed_change_pct", label: "Feed flow change", group: "Stable periods", unit: "%", help: "Largest change inside the window.", minimum: 0.1, maximum: 50, step: 0.1 },
  { id: "max_top_temperature_change", label: "Top temperature change", group: "Stable periods", unit: "degC", help: "Largest change inside the window.", minimum: 0.1, maximum: 50, step: 0.1 },
  { id: "min_period_hours", label: "Shortest period", group: "Stable periods", unit: "h", help: "Ignore stable sections that are shorter.", minimum: 0.5, maximum: 48, step: 0.5 },
  { id: "feed_tolerance_pct", label: "Similar feed flow", group: "Comparison", unit: "%", help: "A comparable period is within this difference.", minimum: 0.5, maximum: 100, step: 0.5 },
  { id: "min_comparables", label: "Fewest comparable periods", group: "Comparison", unit: "periods", help: "Give no result when there are fewer.", minimum: 3, maximum: 100, step: 1 },
  { id: "spread_multiplier", label: "Range width", group: "Expected range", unit: "x spread", help: "Half width of the range, as a multiple of the robust spread.", minimum: 0.5, maximum: 10, step: 0.1 },
  { id: "min_range_pct", label: "Smallest half width", group: "Expected range", unit: "%", help: "Measurement error makes a narrower range unrealistic.", minimum: 0, maximum: 50, step: 0.1 },
  { id: "min_high_periods", label: "High periods in a row", group: "Deviations", unit: "periods", help: "One high period alone is often noise.", minimum: 1, maximum: 20, step: 1 },
  { id: "watch_increase_pct", label: "Watch", group: "Deviations", unit: "%", help: "A smaller increase stays in the trend without an alert.", minimum: 0, maximum: 100, step: 0.1 },
  { id: "investigate_increase_pct", label: "Investigate", group: "Deviations", unit: "%", help: "A smaller increase is only watched, unless other measurements support it.", minimum: 0, maximum: 100, step: 0.1 },
];

export function firstRules(): Rules {
  const current: Rules["current"] = {
    id: "rules-1", version: 1, note: "", created_at: "2026-12-20T08:00:00Z", created_by: "System", approved_at: null, approved_by: null,
    values: {
      gap_minutes: 15, stuck_minutes: 180, max_balance_error_pct: 3, window_minutes: 120, max_feed_change_pct: 5,
      max_top_temperature_change: 1.5, min_period_hours: 4, feed_tolerance_pct: 10, min_comparables: 8, spread_multiplier: 2.5,
      min_range_pct: 2.5, min_high_periods: 2, watch_increase_pct: 3, investigate_increase_pct: 5, lab_validity_hours: 8,
    },
  };
  return { fields, current, history: [current] };
}
