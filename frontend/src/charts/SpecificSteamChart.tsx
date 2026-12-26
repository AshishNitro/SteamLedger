import { useMemo } from "react";
import type { Basis, Level, Period } from "../api/types";
import { basisUnits, levelNames, type PeriodMark, periodMark } from "../lib/deviations";
import { formatMeasure, formatNumber, formatShare } from "../lib/format";
import { contains, middleOf } from "../lib/interval";
import { formatPlantTime } from "../lib/plantTime";
import { unusedSpans } from "../lib/trend";
import type { ChartOption, ScatterSeriesOption, SeriesOption } from "./echarts";
import { Legend, type LegendKey } from "./Legend";
import { colors, plantAxis, plotSides, rangeSeries, spanSeries, unusedFill } from "./shapes";
import { type Readout, TimeChart } from "./TimeChart";

interface Props {
  periods: Period[];
  levels: Map<string, Level>;
  basis: Basis;
  start: string;
  end: string;
  zone: string;
  onOpen: (deviationId: string) => void;
}

const markNames: Record<PeriodMark, string> = {
  investigate: levelNames.investigate,
  watch: levelNames.watch,
  high: "Above the range, no alert",
  normal: "Inside the expected range",
  low: "Lower than comparable periods",
  insufficient: "No result",
  excluded: "Not used",
};

const { ink, sheet, lineStrong, investigate, watch } = colors;
const hollow = (color: string) => ({ color: sheet, borderColor: color, borderWidth: 1.5 });
const filled = (color: string) => ({ color, borderColor: sheet, borderWidth: 1 });

const markStyles: [PeriodMark, ScatterSeriesOption][] = [
  ["insufficient", { symbolSize: 7, z: 2, itemStyle: hollow(lineStrong) }],
  ["normal", { symbolSize: 5, z: 3, itemStyle: { color: ink } }],
  ["low", { symbol: "triangle", symbolRotate: 180, symbolSize: 9, z: 3, itemStyle: hollow(ink) }],
  ["high", { symbol: "diamond", symbolSize: 10, z: 3, itemStyle: hollow(ink) }],
  ["watch", { symbol: "rect", symbolSize: 9, z: 4, itemStyle: filled(watch) }],
  ["investigate", { symbol: "diamond", symbolSize: 12, z: 5, itemStyle: filled(investigate) }],
];

const legendKeys: [PeriodMark, LegendKey, string][] = [
  ["normal", "dot", "Inside the range"],
  ["investigate", "investigate", "Investigate"],
  ["watch", "watch", "Watch"],
  ["high", "high", "Above the range, no alert"],
  ["low", "low", "Lower than comparable periods"],
  ["insufficient", "open", "Too few comparable periods, no result"],
];

const spanOf = (period: Period) => ({ start: Date.parse(period.start), end: Date.parse(period.end) });

/** Specific steam on one basis. The product chart also shows when the product was off-spec or had no result. */
export function SpecificSteamChart({ periods, levels, basis, start, end, zone, onOpen }: Props) {
  const from = Date.parse(start);
  const to = Date.parse(end);
  const unit = basisUnits[basis];
  const isProduct = basis === "product";
  const own = useMemo(() => periods.filter((period) => period.basis === basis), [periods, basis]);

  const option = useMemo(() => {
    const dots = (mark: PeriodMark) =>
      own.flatMap((period) =>
        periodMark(period, levels) === mark && period.specific_steam !== null ? [[middleOf(period), period.specific_steam]] : [],
      );
    const ranges = own.flatMap((period): [number, number, number, number, number][] =>
      period.expected !== null && period.expected_low !== null && period.expected_high !== null
        ? [[Date.parse(period.start), Date.parse(period.end), period.expected_low, period.expected, period.expected_high]]
        : [],
    );
    const steam: SeriesOption[] = [
      rangeSeries(0, ranges),
      ...markStyles.map(([mark, style]): SeriesOption => ({ ...style, type: "scatter", data: dots(mark) })),
    ];
    const steamAxis = {
      gridIndex: 0,
      scale: true,
      axisLabel: { color: colors.ink2, fontSize: 13, formatter: (value: number) => formatNumber(value, 2) },
      splitLine: { lineStyle: { color: colors.line } },
    };
    if (!isProduct) {
      return {
        grid: [{ ...plotSides, top: 12, bottom: 60 }],
        xAxis: [plantAxis(0, from, to, zone, true)],
        yAxis: [{ ...steamAxis, splitNumber: 3 }],
        series: steam,
      } satisfies ChartOption;
    }
    const unused = unusedSpans(periods.filter((period) => period.expected !== null), from, to);
    const offSpec = periods.filter((period) => period.basis === "feed").map(spanOf);
    return {
      grid: [
        { ...plotSides, top: 12, bottom: 84 },
        { ...plotSides, height: 12, bottom: 66 },
      ],
      xAxis: [plantAxis(0, from, to, zone, false), plantAxis(1, from, to, zone, true)],
      yAxis: [steamAxis, { gridIndex: 1, show: false, min: 0, max: 1 }],
      series: [
        spanSeries(1, unused.map(([a, b]) => ({ start: a, end: b })), { fill: unusedFill }, 1),
        spanSeries(1, offSpec, { fill: colors.cautionLine }, 2),
        ...steam,
      ],
    } satisfies ChartOption;
  }, [own, periods, levels, isProduct, from, to, zone]);

  const periodAt = (time: number) => periods.find((period) => contains(period, time));

  const readout = (time: number): Readout => {
    const period = periodAt(time);
    if (!period) {
      return { title: formatPlantTime(time, zone, "minute"), rows: [{ label: "No stable period here", value: "Not used" }] };
    }
    const title = formatPlantTime(period.start, zone, "minute");
    if (period.basis !== basis) {
      const elsewhere = isProduct
        ? { label: "See the chart per tonne of feed", value: "Off-spec" }
        : { label: "See the chart per tonne of product", value: "On-spec" };
      return { title, rows: [elsewhere] };
    }
    const mark = periodMark(period, levels);
    const rows: Readout["rows"] = [
      {
        label: "specific steam",
        value: formatMeasure(period.specific_steam, unit),
        mark: mark === "investigate" || mark === "watch" ? mark : "actual",
      },
    ];
    if (period.expected_low !== null && period.expected_high !== null) {
      rows.push({
        label: `expected, from ${period.comparable_count} comparable periods`,
        value: `${formatMeasure(period.expected_low, unit)} to ${formatMeasure(period.expected_high, unit)}`,
        mark: "range",
      });
    }
    rows.push({ label: period.reason ?? "", value: markNames[mark] });
    if (isProduct && period.off_spec_share) {
      rows.push({ label: "of the product was off-spec", value: formatShare(period.off_spec_share) });
    }
    return { title, rows };
  };

  const shown = new Set(own.map((period) => periodMark(period, levels)));
  const entries: [LegendKey, string][] = [["range", "Expected range, white line at the median"]];
  for (const [mark, key, text] of legendKeys) if (shown.has(mark)) entries.push([key, text]);
  if (isProduct) {
    if (periods.some((period) => period.basis === "feed")) entries.push(["offSpec", "Product off-spec, see the chart below"]);
    entries.push(["unused", "Time without a result"]);
  }

  return (
    <figure>
      <Legend entries={entries} />
      <TimeChart
        label={`Specific steam of each stable period in tonnes of steam per tonne of ${isProduct ? "on-spec product" : "feed"}, with its expected range. The lists of deviations give the same marked periods as text.`}
        height={isProduct ? 380 : 210}
        zone={zone}
        start={from}
        end={to}
        option={option}
        readout={readout}
        onPick={(time) => {
          const period = periodAt(time);
          if (period?.basis === basis && period.deviation_id) onOpen(period.deviation_id);
        }}
      />
    </figure>
  );
}
