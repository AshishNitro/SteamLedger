import { useEffect, useEffectEvent, useRef, useState } from "react";
import type { Level } from "../api/types";
import { formatPlantTime, plantTicks, tickStep } from "../lib/plantTime";
import styles from "./charts.module.css";
import { type ChartOption, type EChartsType, init } from "./echarts";
import { chartFont, colors, type PlantAxis } from "./shapes";

export interface Readout {
  title: string;
  rows: { label: string; value: string; mark?: "actual" | "range" | Level }[];
}

interface Props {
  label: string;
  height: number;
  zone: string;
  start: number;
  end: number;
  /** Everything except the time controls and the tooltip. Keep the object stable, or the zoom resets. */
  option: ChartOption & { xAxis: PlantAxis[] };
  readout: (time: number) => Readout;
  onPick?: (time: number) => void;
}

function cursorTime(params: unknown): number | null {
  const first: unknown = Array.isArray(params) ? params[0] : params;
  if (typeof first === "object" && first !== null && "axisValue" in first && typeof first.axisValue === "number") {
    return first.axisValue;
  }
  return null;
}

interface View {
  from: number;
  to: number;
}

/** The part of the axis that a zoom shows, from 0 to 100. The event comes alone or as a batch. */
function zoomPercent(event: unknown): { start: number; end: number } | null {
  if (typeof event !== "object" || event === null) return null;
  if ("batch" in event && Array.isArray(event.batch)) return zoomPercent(event.batch[0]);
  if ("start" in event && "end" in event && typeof event.start === "number" && typeof event.end === "number") {
    return { start: event.start, end: event.end };
  }
  return null;
}

function readoutElement({ title, rows }: Readout): HTMLElement {
  const box = document.createElement("div");
  box.className = styles.readout ?? "";
  const heading = document.createElement("strong");
  heading.textContent = title;
  box.append(heading);
  for (const row of rows) {
    const line = document.createElement("div");
    const key = document.createElement("i");
    if (row.mark) key.dataset.mark = row.mark;
    const value = document.createElement("b");
    value.textContent = row.value;
    const label = document.createElement("span");
    label.textContent = row.label;
    line.append(key, value, label);
    box.append(line);
  }
  return box;
}

/** A chart on one shared UTC axis with labels in plant time, zoom, and a cursor that reads every panel. */
export function TimeChart({ label, height, zone, start, end, option, readout, onPick }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const chartRef = useRef<EChartsType>(null);
  /** The tooltip snaps to the nearest reading. A click uses the same time, so it opens what the tooltip shows. */
  const shownTime = useRef<number | null>(null);
  const view = useRef<View>({ from: start, to: end });
  const ticks = useRef<(View & { step: unknown }) | null>(null);
  const [isZoomed, setZoomed] = useState(false);
  const isTouch = window.matchMedia("(pointer: coarse)").matches;

  /** New ticks for the visible time, or null when the present ones still fit. A redraw of the axes is slow. */
  const nextTicks = useEffectEvent((chart: EChartsType): number[] | null => {
    const { from, to } = view.current;
    const span = to - from;
    const step = tickStep(span, Math.max(3, Math.floor(chart.getWidth() / 95)));
    const present = ticks.current;
    if (present?.step === step && present.from <= from && to <= present.to) return null;
    // One more view on both sides, so that the next small zoom or pan stays inside.
    ticks.current = { step, from: Math.max(start, from - span), to: Math.min(end, to + span) };
    return plantTicks(ticks.current.from, ticks.current.to, zone, step);
  });
  const placeTicks = useEffectEvent((chart: EChartsType) => {
    const customValues = nextTicks(chart);
    if (customValues) chart.setOption({ xAxis: option.xAxis.map(() => ({ axisTick: { customValues }, axisLabel: { customValues } })) });
  });
  const zoom = useEffectEvent((chart: EChartsType, event: unknown) => {
    const percent = zoomPercent(event);
    if (!percent) return;
    const at = (part: number) => start + ((end - start) * part) / 100;
    view.current = { from: at(percent.start), to: at(percent.end) };
    placeTicks(chart);
    setZoomed(percent.start > 0 || percent.end < 100);
  });
  const describe = useEffectEvent((params: unknown) => {
    const time = cursorTime(params);
    shownTime.current = time;
    return time === null ? "" : readoutElement(readout(time));
  });
  const pick = useEffectEvent(() => {
    if (shownTime.current !== null) onPick?.(shownTime.current);
  });

  useEffect(() => {
    const element = host.current;
    if (!element) return;
    const chart = init(element);
    chartRef.current = chart;
    chart.on("datazoom", (event) => zoom(chart, event));
    chart.getZr().on("click", ({ offsetX, offsetY }) => {
      if (chart.containPixel({ gridIndex: 0 }, [offsetX, offsetY])) pick();
    });
    const observer = new ResizeObserver(() => {
      if (element.clientWidth === chart.getWidth() && element.clientHeight === chart.getHeight()) return;
      chart.resize();
      placeTicks(chart);
    });
    observer.observe(element);
    return () => {
      observer.disconnect();
      chart.dispose();
      chartRef.current = null;
    };
  }, []);

  useEffect(() => {
    const chart = chartRef.current;
    if (!chart) return;
    view.current = { from: start, to: end };
    ticks.current = null;
    setZoomed(false);
    const customValues = nextTicks(chart) ?? [];
    const zoomed = { xAxisIndex: option.xAxis.map((_, index) => index), filterMode: "none" as const };
    chart.setOption(
      {
        animation: false,
        textStyle: { fontFamily: chartFont, fontSize: 13, color: colors.ink2 },
        // The cursor has its own canvas layer, so that moving it does not draw every trend again.
        axisPointer: { zlevel: 1, link: [{ xAxisIndex: "all" }], lineStyle: { color: colors.ink2 }, label: { show: false } },
        tooltip: {
          trigger: "axis",
          confine: true,
          padding: 0,
          borderWidth: 0,
          transitionDuration: 0,
          formatter: describe,
        },
        dataZoom: [
          {
            ...zoomed,
            type: "slider",
            bottom: 4,
            height: 20,
            brushSelect: false,
            showDataShadow: false,
            borderColor: colors.line,
            fillerColor: "rgba(11, 89, 102, 0.12)",
            handleStyle: { color: colors.sheet, borderColor: colors.action },
            moveHandleSize: 0,
            labelFormatter: (value: number) => formatPlantTime(value, zone, "minute"),
          },
          // A finger must scroll the page, so only a mouse can pan and zoom inside the chart.
          ...(isTouch ? [] : [{ ...zoomed, type: "inside" as const, zoomOnMouseWheel: "ctrl" as const }]),
        ],
        ...option,
        xAxis: option.xAxis.map((axis) => ({
          ...axis,
          axisTick: { ...axis.axisTick, customValues },
          axisLabel: { ...axis.axisLabel, customValues },
        })),
      },
      // The new height comes with the new option. Together they need one drawing instead of two.
      { notMerge: true, lazyUpdate: true },
    );
    chart.resize();
  }, [option, zone, start, end, isTouch]);

  return (
    <>
      <div ref={host} className={styles.chart} style={{ height }} role="img" aria-label={label} />
      <p className={styles.zoom}>
        {isTouch ? "Drag the handles to zoom." : "Drag the handles to zoom, or hold Ctrl and scroll."}
        <button
          data-kind="quiet"
          disabled={!isZoomed}
          onClick={() => chartRef.current?.dispatchAction({ type: "dataZoom", start: 0, end: 100 })}
        >
          Show all time
        </button>
      </p>
    </>
  );
}
