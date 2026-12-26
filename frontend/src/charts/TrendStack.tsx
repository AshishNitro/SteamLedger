import { useMemo } from "react";
import type { Deviation, ExpectedBand, Trends, TrendSeries } from "../api/types";
import { formatMeasure, measureDigits, unitName } from "../lib/format";
import { contains } from "../lib/interval";
import { formatPlantTime } from "../lib/plantTime";
import { bandAt, pointsAbove, readingAt } from "../lib/trend";
import type { ChartOption, GridComponentOption, SeriesOption, TitleComponentOption } from "./echarts";
import { Legend, type LegendKey } from "./Legend";
import { chartFont, colors, flaggedFill, plantAxis, plotSides, rangeSeries, type Span, spanSeries, unusedFill } from "./shapes";
import { type Readout, TimeChart } from "./TimeChart";

interface Props {
  trends: Trends;
  series: TrendSeries[];
  deviation: Deviation;
  eventNames: Map<string, string>;
}

const LANE_TOP = 6;
const LANE_HEIGHT = 20;
const TITLE_HEIGHT = 24;
const FOOT = 62;

const titleStyle = {
  fontFamily: chartFont,
  fontSize: 14,
  rich: {
    name: { fontFamily: chartFont, fontSize: 14, fontWeight: 600, color: colors.ink },
    unit: { fontFamily: chartFont, fontSize: 14, fontWeight: 400, color: colors.ink2 },
  },
};

const plotHeight = (series: TrendSeries) => (series.meaning === "steam_flow" ? 150 : 74);
const toSpan = ({ start, end }: { start: string; end: string }, text?: string): Span => ({
  start: Date.parse(start),
  end: Date.parse(end),
  text,
});

function valueSeries(axis: number, trend: TrendSeries): SeriesOption {
  const place = { xAxisIndex: axis, yAxisIndex: axis, data: trend.points, z: 3 };
  if (trend.style === "points") {
    const itemStyle = { color: colors.ink, borderColor: colors.sheet, borderWidth: 1 };
    return { ...place, type: "scatter", symbolSize: 8, itemStyle };
  }
  return { ...place, type: "line", showSymbol: false, connectNulls: false, lineStyle: { color: colors.ink, width: 1.5 } };
}

/** The expected range, and the readings of this deviation above it in the colour of its level. */
function steamComparison(axis: number, trend: TrendSeries, bands: ExpectedBand[], deviation: Deviation): SeriesOption[] {
  const ownPoints = trend.points.filter(([ms]) => contains(deviation, ms));
  return [
    rangeSeries(
      axis,
      bands.map((band) => [Date.parse(band.start), Date.parse(band.end), band.low, band.middle, band.high]),
    ),
    {
      type: "scatter",
      xAxisIndex: axis,
      yAxisIndex: axis,
      z: 4,
      symbolSize: 2.5,
      silent: true,
      // Draws all points in one step. With one shape for each point, a zoom stops on a slow computer.
      large: true,
      largeThreshold: 1,
      itemStyle: { color: colors[deviation.level] },
      data: pointsAbove(ownPoints, bands),
    },
  ];
}

function purityLimit(axis: number, { start, end, purity_limit }: Deviation): SeriesOption {
  return {
    type: "line",
    xAxisIndex: axis,
    yAxisIndex: axis,
    z: 2,
    silent: true,
    showSymbol: false,
    lineStyle: { color: colors.caution, width: 1.5, type: "dashed" },
    data: [[Date.parse(start), purity_limit], [Date.parse(end), purity_limit]],
  };
}

/** A lane with the events and the deviation, then one panel below it for each trend. */
function buildChart({ trends, series, deviation, eventNames }: Props) {
  const events = trends.events.map((event) => toSpan(event, eventNames.get(event.type) ?? event.type));
  const excluded = trends.exclusions.map((exclusion) => toSpan(exclusion));
  const grids: GridComponentOption[] = [{ ...plotSides, top: LANE_TOP, height: LANE_HEIGHT }];
  const titles: TitleComponentOption[] = [];
  const drawn: SeriesOption[] = [
    spanSeries(0, events, { fill: colors.range }, 1),
    spanSeries(0, [toSpan(deviation, "This deviation")], { fill: colors.sheet, stroke: colors.ink, lineWidth: 1.5 }, 2),
  ];

  let top = LANE_TOP + LANE_HEIGHT;
  series.forEach((trend, index) => {
    const axis = index + 1;
    const hasValues = trend.points.some(([, value]) => value !== null);
    const unit = `${unitName(trend.unit)}${hasValues ? "" : ", no values in this time"}`;
    titles.push({
      text: `{name|${trend.label}} {unit|${unit}}`,
      left: plotSides.left,
      top: top + 5,
      padding: 0,
      textStyle: titleStyle,
    });
    top += TITLE_HEIGHT;
    grids.push({ ...plotSides, top, height: plotHeight(trend) });
    top += plotHeight(trend);

    const flagged = trends.issues.filter((issue) => issue.meaning === trend.meaning).map((issue) => toSpan(issue));
    drawn.push(
      spanSeries(axis, [toSpan(deviation)], { fill: "rgba(16, 50, 58, 0.06)" }, 0),
      spanSeries(axis, excluded, { fill: unusedFill }, 0),
      spanSeries(axis, flagged, { fill: flaggedFill }, 0),
    );
    if (trend.meaning === "steam_flow") drawn.push(...steamComparison(axis, trend, trends.expected_steam, deviation));
    if (trend.meaning === "distillate_purity") drawn.push(purityLimit(axis, deviation));
    drawn.push(valueSeries(axis, trend));
  });

  const from = Date.parse(trends.start);
  const to = Date.parse(trends.end);
  const option = {
    title: titles,
    grid: grids,
    xAxis: grids.map((_, index) => plantAxis(index, from, to, trends.timezone, index === grids.length - 1)),
    yAxis: grids.map((_, index) => ({
      gridIndex: index,
      show: index > 0,
      ...(index === 0 ? { min: 0, max: 1 } : {}),
      scale: true,
      splitNumber: 2,
      axisLabel: { color: colors.ink2, fontSize: 12 },
      splitLine: { lineStyle: { color: colors.line } },
    })),
    series: drawn,
  } satisfies ChartOption;
  return { option, height: top + FOOT };
}

function readoutAt(time: number, { trends, series, deviation, eventNames }: Props): Readout {
  const band = bandAt(trends.expected_steam, time);
  const rows: Readout["rows"] = [];
  for (const trend of series) {
    const isSteam = trend.meaning === "steam_flow";
    const reading = readingAt(trend.points, time, trend.style);
    const isHigh =
      isSteam && reading !== null && band !== undefined && reading.value > band.high && contains(deviation, time);
    const sample =
      reading && trend.style === "points" ? `, sample ${formatPlantTime(reading.time, trends.timezone, "minute")}` : "";
    rows.push({
      label: `${trend.label}${sample}`,
      value: formatMeasure(reading?.value ?? null, trend.unit, measureDigits(trend.meaning)),
      mark: isHigh ? deviation.level : "actual",
    });
    if (isSteam && band) {
      const range = `${formatMeasure(band.low, "t/h")} to ${formatMeasure(band.high, "t/h")}`;
      rows.push({ label: "expected steam", value: range, mark: "range" });
    } else if (isSteam) {
      rows.push({ label: "expected steam", value: "No result" });
    }
  }
  for (const event of trends.events) {
    if (contains(event, time)) rows.push({ label: event.description, value: eventNames.get(event.type) ?? event.type });
  }
  for (const exclusion of trends.exclusions) {
    if (contains(exclusion, time)) rows.push({ label: exclusion.label, value: "Not used" });
  }
  return { title: formatPlantTime(time, trends.timezone, "minute"), rows };
}

export function TrendStack(props: Props) {
  const { trends, series, deviation, eventNames } = props;
  const { option, height } = useMemo(
    () => buildChart({ trends, series, deviation, eventNames }),
    [trends, series, deviation, eventNames],
  );
  const shown = new Set(series.map(({ meaning }) => meaning));
  const entries: [LegendKey, string, boolean][] = [
    [deviation.level, "Steam above the expected range in this deviation", true],
    ["range", "Expected steam, white line in the middle", trends.expected_steam.length > 0],
    ["line", "Reading", true],
    ["sample", "Laboratory sample", series.some(({ style }) => style === "points")],
    ["limit", "Purity limit", shown.has("distillate_purity")],
    ["window", "This deviation", true],
    ["unused", "Not used in the analysis", trends.exclusions.length > 0],
    ["flagged", "Failed a data check", trends.issues.some(({ meaning }) => meaning !== null && shown.has(meaning))],
  ];
  return (
    <figure>
      <Legend entries={entries.flatMap(([key, text, isDrawn]): [LegendKey, string][] => (isDrawn ? [[key, text]] : []))} />
      <TimeChart
        label="Trends around the deviation on one time axis. The tables below give the averages as text."
        height={height}
        zone={trends.timezone}
        start={Date.parse(trends.start)}
        end={Date.parse(trends.end)}
        option={option}
        readout={(time) => readoutAt(time, props)}
      />
    </figure>
  );
}
