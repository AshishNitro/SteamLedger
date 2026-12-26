import { tickLabel } from "../lib/plantTime";
import type { CustomSeriesOption } from "./echarts";

const token = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

export const colors = {
  sheet: token("--sheet"),
  line: token("--line"),
  lineStrong: token("--line-strong"),
  ink: token("--ink"),
  ink2: token("--ink-2"),
  action: token("--action"),
  investigate: token("--investigate"),
  watch: token("--watch"),
  range: token("--range"),
  caution: token("--caution"),
  cautionLine: token("--caution-line"),
};

export const chartFont = "Barlow Semi Condensed";

// A canvas does not redraw when a font arrives, so the chart screens wait for it. If it fails, the browser font is used.
await Promise.allSettled([400, 500, 600].map((weight) => document.fonts.load(`${weight} 13px "${chartFont}"`)));

function hatch(color: string, direction: 1 | -1): HTMLCanvasElement {
  const size = 7;
  const tile = document.createElement("canvas");
  tile.width = size;
  tile.height = size;
  const pen = tile.getContext("2d");
  if (!pen) throw new Error("This browser cannot draw charts.");
  pen.strokeStyle = color;
  pen.lineWidth = 1.2;
  for (const shift of [-size, 0, size]) {
    pen.beginPath();
    pen.moveTo(shift, direction === 1 ? size : 0);
    pen.lineTo(shift + size, direction === 1 ? 0 : size);
    pen.stroke();
  }
  return tile;
}

/** Time that the analysis did not use. */
export const unusedFill = { image: hatch(colors.lineStrong, 1), repeat: "repeat" as const };
/** Readings that failed a data check. */
export const flaggedFill = { image: hatch(colors.cautionLine, -1), repeat: "repeat" as const };

export interface Span {
  start: number;
  end: number;
  text?: string;
}

function panelBox(coordSys: object): { y: number; height: number } {
  if ("y" in coordSys && typeof coordSys.y === "number" && "height" in coordSys && typeof coordSys.height === "number") {
    return { y: coordSys.y, height: coordSys.height };
  }
  throw new Error("A time span needs a chart with x and y axes.");
}

/** Whole pixels, so that neighbouring blocks join without a visible seam. */
function wholePixels(start: number, end: number): { left: number; width: number } {
  const left = Math.round(start);
  return { left, width: Math.max(Math.round(end) - left, 1) };
}

type RectStyle = { fill?: string | typeof unusedFill; stroke?: string; lineWidth?: number };

/** Full-height blocks on a time axis, at least one pixel wide so that a short span stays visible. */
export function spanSeries(axis: number, spans: Span[], style: RectStyle, layer: number): CustomSeriesOption {
  return {
    type: "custom",
    xAxisIndex: axis,
    yAxisIndex: axis,
    silent: true,
    clip: true,
    z: layer,
    encode: { x: [0, 1], y: [] },
    data: spans.map((span) => [span.start, span.end]),
    renderItem: (params, chart) => {
      const { y, height } = panelBox(params.coordSys);
      const [start = 0] = chart.coord([chart.value(0), 0]);
      const [end = 0] = chart.coord([chart.value(1), 0]);
      const { left, width } = wholePixels(start, end);
      const text = spans[params.dataIndex]?.text;
      const textStyle = { width: width - 8, overflow: "truncate", fill: colors.ink, font: `500 12px "${chartFont}"` } as const;
      return {
        type: "rect",
        shape: { x: left, y, width, height },
        style,
        textConfig: { position: "insideLeft", distance: 5 },
        textContent: text && width > 40 ? { type: "text", style: { text, ...textStyle } } : undefined,
      };
    },
  };
}

/** Expected range as a band with its middle value. Data rows are start, end, low, middle, high. */
export function rangeSeries(axis: number, rows: [number, number, number, number, number][]): CustomSeriesOption {
  return {
    type: "custom",
    xAxisIndex: axis,
    yAxisIndex: axis,
    silent: true,
    clip: true,
    z: 1,
    encode: { x: [0, 1], y: [2, 3, 4] },
    data: rows,
    renderItem: (_params, chart) => {
      const [start = 0, top = 0] = chart.coord([chart.value(0), chart.value(4)]);
      const [end = 0, bottom = 0] = chart.coord([chart.value(1), chart.value(2)]);
      const middle = chart.coord([chart.value(0), chart.value(3)])[1] ?? 0;
      const { left, width } = wholePixels(start, end);
      return {
        type: "group",
        children: [
          { type: "rect", shape: { x: left, y: top, width, height: bottom - top }, style: { fill: colors.range } },
          { type: "rect", shape: { x: left, y: middle - 0.75, width, height: 1.5 }, style: { fill: colors.sheet } },
        ],
      };
    },
  };
}

/** Shared side margins. They line up stacked panels and leave room for the last time label. */
export const plotSides = { left: 52, right: 26, outerBoundsMode: "none" as const };

/** A time axis with labels in plant time. The chart adds the positions of the labels. */
export function plantAxis(gridIndex: number, start: number, end: number, zone: string, showLabels: boolean) {
  return {
    type: "time" as const,
    gridIndex,
    min: start,
    max: end,
    axisLine: { show: showLabels, lineStyle: { color: colors.lineStrong } },
    axisTick: { show: showLabels, lineStyle: { color: colors.lineStrong } },
    axisLabel: {
      show: showLabels,
      color: colors.ink2,
      fontSize: 13,
      hideOverlap: true,
      formatter: (value: number) => tickLabel(value, zone),
    },
    splitLine: { show: true, lineStyle: { color: colors.line } },
  };
}

export type PlantAxis = ReturnType<typeof plantAxis>;
