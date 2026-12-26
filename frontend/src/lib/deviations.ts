import type { Basis, Conclusion, Deviation, Level, Period, RuleSet } from "../api/types";

export const levelNames: Record<Level, string> = { investigate: "Investigate", watch: "Watch" };

export const conclusionNames: Record<Conclusion, string> = {
  useful: "Useful",
  known: "Already known",
  false: "False alarm",
  unclear: "Unclear",
};

/** Units of specific steam. The two bases have different scales, so they never share an axis. */
export const basisUnits: Record<Basis, string> = { product: "t/t", feed: "t/t feed" };

export const offSpecLabel = "High steam while product is off-spec";

/** Only the level "investigate" asks for a conclusion. */
export const isOpen = ({ level, review }: Deviation) => level === "investigate" && review === null;

/** Deviations of each level. Open ones come first, then the most excess steam. */
export function byLevel(deviations: Deviation[]): Record<Level, Deviation[]> {
  const sorted = deviations.toSorted(
    (a, b) => Number(isOpen(b)) - Number(isOpen(a)) || b.excess_steam_t - a.excess_steam_t,
  );
  return {
    investigate: sorted.filter((deviation) => deviation.level === "investigate"),
    watch: sorted.filter((deviation) => deviation.level === "watch"),
  };
}

/** Measurements that differ from the comparable periods, the strongest first. The duty only repeats the steam flow. */
export const changedSignals = ({ signals }: Pick<Deviation, "signals">) =>
  signals.filter(({ meaning, direction }) => direction !== "similar" && meaning !== "duty_gj_h");

/** What puts an item into its level, with the limits of the rules that the run used. */
export function levelRule(level: Level, rules: RuleSet | undefined): string {
  const { investigate_increase_pct: investigate, watch_increase_pct: watch } = rules?.values ?? {};
  if (investigate === undefined || watch === undefined) {
    return level === "investigate" ? "A clear increase." : "A smaller increase.";
  }
  return level === "investigate"
    ? `Steam use is at least ${investigate}% higher than expected. ` +
        `An increase from ${watch}% to ${investigate}% is also here when another measurement changed clearly.`
    : `Steam use is ${watch}% to ${investigate}% higher than expected.`;
}

export type PeriodMark = Level | Period["status"];

export function periodMark(period: Period, levels: Map<string, Level>): PeriodMark {
  const level = period.deviation_id === null ? undefined : levels.get(period.deviation_id);
  return level ?? period.status;
}

/** Specific steam of a period on the given basis. An on-spec period can also be given per tonne of feed. */
export function steamPer(period: Period, basis: Basis): number | null {
  if (period.basis === basis) return period.specific_steam;
  if (basis === "product" || period.steam_flow === null || !period.feed_flow) return null;
  return period.steam_flow / period.feed_flow;
}
