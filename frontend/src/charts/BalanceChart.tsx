import { useMemo } from "react";
import type { BalancePoint } from "../api/types";
import { formatMeasure } from "../lib/format";
import { contains, middleOf } from "../lib/interval";
import { formatPlantTime } from "../lib/plantTime";
import type { ChartOption } from "./echarts";
import { Legend } from "./Legend";
import { colors, plantAxis, plotSides } from "./shapes";
import { type Readout, TimeChart } from "./TimeChart";

interface Props {
  points: BalancePoint[];
  limitPct: number;
  start: string;
  end: string;
  zone: string;
}

export function BalanceChart({ points, limitPct, start, end, zone }: Props) {
  const from = Date.parse(start);
  const to = Date.parse(end);

  const option = useMemo(() => {
    const dots = (ok: boolean) =>
      points.filter((point) => point.ok === ok).map((point) => [middleOf(point), point.error_pct]);
    const limit = (value: number) => ({
      yAxis: value,
      label: {
        formatter: `Limit ${value > 0 ? "+" : "−"}${limitPct}%`,
        position: "insideStartTop" as const,
        color: colors.ink2,
        fontSize: 13,
      },
    });
    const bound = Math.ceil(Math.max(limitPct * 1.6, ...points.map((point) => Math.abs(point.error_pct) * 1.1)));
    return {
      grid: { ...plotSides, top: 12, bottom: 60 },
      xAxis: [plantAxis(0, from, to, zone, true)],
      yAxis: {
        min: -bound,
        max: bound,
        axisLabel: { formatter: "{value}%", color: colors.ink2, fontSize: 13 },
        splitLine: { lineStyle: { color: colors.line } },
      },
      series: [
        {
          type: "scatter",
          data: dots(true),
          symbolSize: 5,
          itemStyle: { color: colors.ink },
          markLine: {
            silent: true,
            symbol: "none",
            lineStyle: { color: colors.ink2, width: 1.5, type: [6, 4] },
            data: [limit(limitPct), limit(-limitPct)],
          },
        },
        {
          type: "scatter",
          data: dots(false),
          symbol: "triangle",
          symbolSize: 11,
          itemStyle: { color: colors.caution, borderColor: colors.sheet, borderWidth: 1 },
        },
      ],
    } satisfies ChartOption;
  }, [points, limitPct, from, to, zone]);

  const readout = (time: number): Readout => {
    const point = points.find((candidate) => contains(candidate, time));
    if (!point) {
      return { title: formatPlantTime(time, zone, "minute"), rows: [{ label: "No stable period here", value: "Not checked" }] };
    }
    return {
      title: formatPlantTime(point.start, zone, "minute"),
      rows: [
        { label: "balance error", value: formatMeasure(point.error_pct, "%", 1) },
        { label: point.ok ? "" : "This period is not used", value: point.ok ? "Inside the limit" : "Outside the limit" },
      ],
    };
  };

  return (
    <figure>
      <Legend entries={[["dot", "Inside the limit"], ["outside", "Outside the limit, not used"]]} />
      <TimeChart
        label="Material balance error of each stable period, with its limit"
        height={260}
        zone={zone}
        start={from}
        end={to}
        option={option}
        readout={readout}
      />
    </figure>
  );
}
