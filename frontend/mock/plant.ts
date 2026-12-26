import type {
  BalancePoint, Deviation, Exclusion, ExpectedBand, Meaning, Period, PlantEvent, QualityIssue, Signal, TrendSeries,
} from "../src/api/types";
import { meta } from "./reference.ts";

const HOUR = 3_600_000;
const STEP = 5 * 60_000;

export const dataStart = Date.parse("2026-04-30T22:00:00Z");
export const dataEnd = Date.parse("2026-10-31T23:00:00Z");
export const iso = (ms: number) => new Date(ms).toISOString();
const at = (day: number, hour = 0) => dataStart + (day * 24 + hour) * HOUR;

/** Repeatable noise between -1 and 1, so every restart shows the same plant. */
function noise(seed: number): number {
  const x = Math.sin(seed * 12.9898 + 78.233) * 43758.5453;
  return (x - Math.floor(x)) * 2 - 1;
}

export const events: PlantEvent[] = [
  { id: "e1", type: "shutdown", start: iso(at(24)), end: iso(at(27, 6)), grade: null, description: "Planned inspection", source: "file" },
  { id: "e2", type: "grade_change", start: iso(at(48, 8)), end: iso(at(48, 20)), grade: "High purity", description: "Campaign 2", source: "file" },
  { id: "e3", type: "grade_change", start: iso(at(76, 8)), end: iso(at(76, 18)), grade: "Standard", description: "Campaign 3", source: "file" },
  { id: "e4", type: "calibration", start: iso(at(99, 8)), end: iso(at(99, 12)), grade: null, description: "Steam meter check", source: "file" },
  { id: "e5", type: "maintenance", start: iso(at(120, 7)), end: iso(at(120, 15)), grade: null, description: "Feed pump seal", source: "manual" },
  { id: "e6", type: "shutdown", start: iso(at(140)), end: iso(at(141, 4)), grade: null, description: "Power failure", source: "file" },
];

interface Problem {
  id: string;
  start: number;
  end: number;
  extra: number;
  reflux: number;
  feedTemperature: number;
  condensate: number;
  purity: number;
  checks: string[];
}

const problems: Problem[] = [
  {
    id: "d1", start: at(66), end: at(70), extra: 0.1, reflux: 0.14, feedTemperature: 0, condensate: 0, purity: 0.06,
    checks: [
      "Compare the reflux setpoint with the setpoint for this grade.",
      "Check if purity stayed above its target for the whole time.",
    ],
  },
  {
    id: "d5", start: at(84), end: at(87), extra: 0.045, reflux: 0, feedTemperature: 0, condensate: 3, purity: 0,
    checks: ["Compare the condensate temperature with the steam saturation temperature."],
  },
  {
    id: "d2", start: at(96), end: at(103), extra: 0.075, reflux: 0, feedTemperature: 0, condensate: 14, purity: 0,
    checks: [
      "Compare the condensate temperature with the steam saturation temperature.",
      "Look at the condensate line of the reboiler.",
      "Check the zero point of the steam meter.",
    ],
  },
  {
    id: "d3", start: at(126), end: at(133), extra: 0.085, reflux: 0, feedTemperature: -17, condensate: 0, purity: 0,
    checks: ["Check the feed temperature before and after the preheater.", "Check if the preheater bypass was open."],
  },
  {
    id: "d6", start: at(148), end: at(153), extra: 0.04, reflux: 0, feedTemperature: -5, condensate: 0, purity: 0,
    checks: ["Check the feed temperature before and after the preheater."],
  },
  {
    id: "d4", start: at(160), end: at(163), extra: 0.12, reflux: 0.05, feedTemperature: 0, condensate: 0, purity: -0.04,
    checks: ["Compare the pressure drop with other times at this feed flow.", "Check if the reflux flow was steady."],
  },
  {
    id: "d7", start: at(170), end: at(173), extra: 0.09, reflux: 0, feedTemperature: 0, condensate: 0, purity: 0,
    checks: [
      "Compare the laboratory result with a second sample.",
      "Check the top temperature against the target for this grade.",
    ],
  },
];

/** Times when the product was below its limit: a quiet day, a part of d4, and all of d7. */
const offSpecTimes = [
  { start: at(145), end: at(146) },
  { start: at(160, 5), end: at(160, 11) },
  { start: at(170), end: at(173) },
];
const isOffSpec = (ms: number) => offSpecTimes.some((time) => time.start <= ms && ms < time.end);
const purityLimits = { "High purity": 99.85, Standard: 99.5 };

const problemAt = (ms: number) => problems.find((problem) => problem.start <= ms && ms < problem.end);
const eventAt = (ms: number) => events.find((event) => Date.parse(event.start) <= ms && ms < Date.parse(event.end));
const gradeAt = (ms: number): "High purity" | "Standard" => (ms >= at(48, 8) && ms < at(76, 8) ? "High purity" : "Standard");

function conditions(ms: number) {
  const day = (ms - dataStart) / (24 * HOUR);
  const step = Math.floor(day / 3.2);
  const feed = [8.6, 10, 11.4][Math.abs(Math.round(noise(step) * 10)) % 3] ?? 10;
  return {
    feed,
    composition: 40 + 2.4 * Math.sin(day / 11),
    pressure: 1.13 + 0.02 * Math.sin(day / 17),
    feedTemperature: 66 + 2.5 * Math.sin(day / 40),
  };
}

/** Value of one meaning in its standard unit. Null while the historian was down. */
function reading(meaning: string, ms: number): number | null {
  if (ms >= at(87, 3) && ms < at(87, 10)) return null;
  const { feed, composition, pressure, feedTemperature } = conditions(ms);
  const problem = problemAt(ms);
  const down = eventAt(ms)?.type === "shutdown";
  const wobble = noise(ms / STEP + meaning.length * 7);
  const slow = Math.sin(ms / (9 * HOUR));
  const distillate = (feed * composition) / 100;
  const refluxRatio = (gradeAt(ms) === "High purity" ? 1.55 : 1.28) * (1 + (problem?.reflux ?? 0));
  const flow = (value: number) => (down ? 0.02 : value * (1 + 0.006 * wobble + 0.004 * slow));
  switch (meaning) {
    case "feed_flow": return flow(feed);
    case "distillate_flow": return flow(distillate);
    case "bottoms_flow": return flow(feed - distillate);
    case "reflux_flow": return flow(distillate * refluxRatio);
    case "steam_flow": {
      const steamPerProduct = gradeAt(ms) === "High purity" ? 1.34 : 1.18;
      return flow(distillate * steamPerProduct * (1 + (problem?.extra ?? 0) + 0.008 * slow + 0.008 * wobble));
    }
    case "column_pressure": return down ? 1.01 : pressure + 0.0015 * wobble;
    case "column_dp": return down ? 0 : 62 + feed * 2.4 + 0.8 * wobble + (problem?.id === "d4" ? 38 : 0);
    case "top_temperature": return down ? 25 : 67.4 + 0.12 * wobble + 0.15 * slow;
    case "bottom_temperature": return down ? 30 : 102.8 + 0.15 * wobble;
    case "feed_temperature": return feedTemperature + (problem?.feedTemperature ?? 0) + 0.4 * wobble;
    case "condensate_temperature": return down ? 40 : 128 + (problem?.condensate ?? 0) + 0.5 * wobble;
    default: return null;
  }
}

function purityAt(ms: number): number {
  if (isOffSpec(ms)) return purityLimits[gradeAt(ms)] - 0.08 + 0.012 * noise(ms / HOUR);
  const base = gradeAt(ms) === "High purity" ? 99.88 : 99.58;
  return base + (problemAt(ms)?.purity ?? 0) + 0.012 * noise(ms / HOUR);
}

const LAB_INTERVAL = 6 * HOUR;
const lastSample = (ms: number) => Math.floor(ms / LAB_INTERVAL) * LAB_INTERVAL;

function buildPeriods(): Period[] {
  const periods: Period[] = [];
  for (let start = dataStart, index = 0; start + 8 * HOUR <= dataEnd; start += 8 * HOUR, index++) {
    const end = start + 8 * HOUR;
    const middle = start + 4 * HOUR;
    const { feed, composition, pressure } = conditions(middle);
    const unstable = conditions(start).feed !== conditions(end).feed;
    const excluded = [start, middle, end - STEP].some((ms) => {
      const type = eventAt(ms)?.type;
      return type !== undefined && type !== "maintenance";
    });
    if (unstable || excluded || reading("feed_flow", middle) === null) continue;

    const problem = problemAt(middle);
    const offSpecHours = Array.from({ length: 8 }, (_, hour) => isOffSpec(start + hour * HOUR)).filter(Boolean).length;
    const basis = offSpecHours === 8 ? "feed" : "product";
    const productPerFeed = composition / 100;
    const expected = (gradeAt(middle) === "High purity" ? 1.34 : 1.18) * (basis === "feed" ? productPerFeed : 1);
    const actual = expected * (1 + (problem?.extra ?? 0) + 0.014 * noise(index));
    const earlier = periods.filter(
      (period) => period.grade === gradeAt(middle) && Math.abs((period.feed_flow ?? 0) - feed) < 1,
    ).length;
    const isCompared = earlier >= 8;
    const halfWidth = expected * 0.031;
    const isLow = index === 331;
    const specific = isLow ? expected * 0.955 : index === 270 ? expected * 1.036 : actual;
    periods.push({
      id: index,
      start: iso(start),
      end: iso(end),
      status: !isCompared ? "insufficient" : specific > expected + halfWidth ? "high" : isLow ? "low" : "normal",
      reason: isCompared ? null : `Only ${earlier} comparable periods. The rule needs 8.`,
      grade: gradeAt(middle),
      basis,
      specific_steam: specific,
      expected: isCompared ? expected : null,
      expected_low: isCompared ? expected - halfWidth : null,
      expected_high: isCompared ? expected + halfWidth : null,
      comparable_count: earlier,
      steam_flow: feed * specific * (basis === "feed" ? 1 : productPerFeed),
      feed_flow: feed,
      column_pressure: pressure,
      feed_composition: composition,
      purity: purityAt(lastSample(end)),
      purity_sampled_at: iso(lastSample(end)),
      off_spec_share: offSpecHours / 8,
      deviation_id: isCompared && problem ? problem.id : null,
    });
  }
  return periods;
}

export const periods = buildPeriods();

const measured = [...meta.meanings, { id: "reflux_ratio", label: "Reflux ratio", unit: "t/t" }];

function signal(meaning: string, actual: number, median: number, width: number): Signal {
  const { label = meaning, unit = "" } = measured.find(({ id }) => id === meaning) ?? {};
  const direction = actual > median + width ? "higher" : actual < median - width ? "lower" : "similar";
  return {
    meaning, label, unit, actual, direction,
    comparable_median: median, comparable_low: median - width, comparable_high: median + width,
    text: direction === "similar"
      ? `${label} is similar to comparable periods.`
      : `${label} is ${direction} than in comparable periods.`,
  };
}

const earlierReview: Deviation["review"] = {
  conclusion: "known", comment: "Reflux stayed high after an off-spec alarm.", minutes_spent: 25, reviewed_by: "Demo Engineer",
  reviewed_at: "2026-12-20T09:30:00Z", carried_over: true,
};

function buildDeviation(problem: Problem): { deviation: Deviation; conditions: Signal[] } {
  const own = periods.filter((period) => period.deviation_id === problem.id);
  const first = own[0];
  const last = own.at(-1);
  if (!first || !last) throw new Error(`The mock has no periods for ${problem.id}`);
  const middle = (problem.start + problem.end) / 2;
  const { feed, composition, pressure, feedTemperature } = conditions(middle);
  const expected = first.expected ?? 0;
  const actual = own.reduce((sum, period) => sum + (period.specific_steam ?? 0), 0) / own.length;
  const compared = feed * (first.basis === "feed" ? 1 : composition / 100) * own.length * 8;
  const excessPct = (actual / expected - 1) * 100;
  const isOffSpecCase = first.basis === "feed";
  const level = excessPct >= 5 ? "investigate" : "watch";
  const sampled = lastSample(Date.parse(last.end) - STEP);
  const levelRule =
    level === "investigate"
      ? "The investigate level starts at 5%."
      : "This is between the watch level of 3% and the investigate level of 5%.";
  const levelReason = isOffSpecCase
    ? `Steam per tonne of feed is ${excessPct.toFixed(1)}% above comparable on-spec periods. The product was below its limit.`
    : `The increase is ${excessPct.toFixed(1)}% over ${own.length} periods. ${levelRule}`;
  const ratio = first.grade === "High purity" ? 1.55 : 1.28;
  const signals = [
    signal("reflux_ratio", ratio * (1 + problem.reflux), ratio, 0.035),
    signal("feed_temperature", feedTemperature + problem.feedTemperature, feedTemperature, 3.2),
    signal("condensate_temperature", 128 + problem.condensate, 128, 1.6),
    signal("column_dp", 62 + feed * 2.4 + (problem.id === "d4" ? 38 : 0), 62 + feed * 2.4, 3),
  ];
  const purityLimit = purityLimits[gradeAt(middle)];
  const usualPurity = purityLimit + (first.grade === "High purity" ? 0.03 : 0.08);
  const excess = (actual - expected) * compared;
  const half = expected * 0.031 * compared;
  return {
    conditions: [
      signal("feed_flow", feed, feed * 0.99, feed * 0.05),
      signal("column_pressure", pressure, pressure - 0.004, 0.03),
      signal("feed_composition", composition, composition + 0.4, 2.4),
      signal("distillate_purity", purityAt(middle), usualPurity, 0.03),
    ],
    deviation: {
      id: problem.id,
      run_id: "r2",
      kind: isOffSpecCase ? "off_spec_steam" : "high_steam",
      level,
      level_reason: levelReason,
      basis: first.basis,
      off_spec_share: own.reduce((sum, period) => sum + (period.off_spec_share ?? 0), 0) / own.length,
      purity: purityAt(sampled),
      purity_limit: purityLimit,
      purity_sampled_at: iso(sampled),
      checks: problem.checks,
      start: first.start,
      end: last.end,
      hours: own.length * 8,
      period_count: own.length,
      grade: first.grade ?? "",
      specific_steam: actual,
      expected,
      expected_low: first.expected_low ?? 0,
      expected_high: first.expected_high ?? 0,
      excess_pct: excessPct,
      excess_steam_t: excess,
      excess_steam_low_t: excess - half,
      excess_steam_high_t: excess + half,
      estimated_value: excess * 32,
      currency: "EUR",
      comparable_count: first.comparable_count,
      signals: signals.toSorted((a, b) => Number(a.direction === "similar") - Number(b.direction === "similar")),
      review: problem.id === "d1" ? earlierReview : null,
    },
  };
}

export const cases = problems.map(buildDeviation);

export const exclusions: Exclusion[] = [
  ...events.flatMap(({ type, start, end }) => {
    const { label, excluded } = meta.event_types.find(({ id }) => id === type) ?? {};
    return label && excluded ? [{ start, end, reason: type, label }] : [];
  }),
  { start: iso(at(87, 3)), end: iso(at(87, 10)), reason: "bad_data", label: "Missing or bad data" },
  ...Array.from({ length: 34 }, (_, index) => ({
    start: iso(at(3 + index * 5, 2)), end: iso(at(3 + index * 5, 6)), reason: "unstable", label: "Operation was not stable",
  })),
];

export const issues: QualityIssue[] = [
  {
    kind: "gap", tag: null, meaning: null, start: iso(at(87, 3)), end: iso(at(87, 10)), count: 84,
    message: "No readings from any tag for 7 h.",
  },
  {
    kind: "stuck", tag: "TI-2114.PV", meaning: "condensate_temperature", start: iso(at(98, 2)), end: iso(at(98, 12)), count: 120,
    message: "The value stayed at 141.8 °C for 10 h.",
  },
  {
    kind: "impossible", tag: "FI-2105.PV", meaning: "steam_flow", start: iso(at(31, 4)), end: iso(at(31, 4) + 15 * 60_000), count: 3,
    message: "3 readings below 0 t/h.",
  },
  {
    kind: "balance", tag: null, meaning: null, start: iso(at(113)), end: iso(at(117)), count: 11,
    message: "Feed differs from distillate plus bottoms by 4.6 % on average.",
  },
  ...Array.from({ length: 21 }, (_, index): QualityIssue => ({
    kind: "gap", tag: "PI-2102.PV", meaning: "column_pressure", start: iso(at(5 + index * 8, 13)), end: iso(at(5 + index * 8, 14)),
    count: 12, message: "No readings for 1 h.",
  })),
];

export const balance: BalancePoint[] = periods.map((period, index) => {
  const drift = period.id > 340 && period.id < 353 ? 4.6 : 0;
  const error = drift + 0.9 * noise(index + 900);
  return { start: period.start, end: period.end, error_pct: error, ok: Math.abs(error) <= 3 };
});

export function trendSeries(meanings: Meaning[], tags: Map<string, string>, start: number, end: number): TrendSeries[] {
  return meanings.flatMap((meaning): TrendSeries[] => {
    const tag = tags.get(meaning.id);
    if (!tag) return [];
    const isLab = meaning.source === "lab";
    const step = isLab ? LAB_INTERVAL : STEP;
    const points: [number, number | null][] = [];
    for (let ms = Math.ceil(start / step) * step; ms <= end; ms += step) {
      if (meaning.id === "distillate_purity") points.push([ms, purityAt(ms)]);
      else if (meaning.id === "feed_composition") points.push([ms, conditions(ms).composition + 0.3 * noise(ms / step)]);
      else points.push([ms, reading(meaning.id, ms)]);
    }
    return [{ meaning: meaning.id, label: meaning.label, unit: meaning.unit, tag, style: isLab ? "points" : "line", points }];
  });
}

export function expectedSteam(start: number, end: number): ExpectedBand[] {
  return periods.flatMap((period) => {
    if (Date.parse(period.end) < start || Date.parse(period.start) > end) return [];
    if (period.expected === null || period.expected_low === null || period.expected_high === null) return [];
    const mass = (period.feed_flow ?? 0) * (period.basis === "feed" ? 1 : (period.feed_composition ?? 0) / 100);
    return [{
      start: period.start,
      end: period.end,
      low: period.expected_low * mass,
      middle: period.expected * mass,
      high: period.expected_high * mass,
    }];
  });
}

export function spark(meaning: string): (number | null)[] {
  const step = (dataEnd - dataStart) / 60;
  return Array.from({ length: 60 }, (_, index) => reading(meaning, dataStart + index * step));
}
