import {
  CustomChart, type CustomSeriesOption, LineChart, type LineSeriesOption, ScatterChart, type ScatterSeriesOption,
} from "echarts/charts";
import {
  AxisPointerComponent, type AxisPointerComponentOption, DataZoomComponent, type DataZoomComponentOption, GridComponent,
  type GridComponentOption, MarkLineComponent, type MarkLineComponentOption, TitleComponent, type TitleComponentOption,
  TooltipComponent, type TooltipComponentOption,
} from "echarts/components";
import { type ComposeOption, use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";

use([
  LineChart, ScatterChart, CustomChart, GridComponent, TooltipComponent, AxisPointerComponent, DataZoomComponent,
  MarkLineComponent, TitleComponent, CanvasRenderer,
]);

export type { CustomSeriesOption, GridComponentOption, ScatterSeriesOption, TitleComponentOption };
export { init, type EChartsType } from "echarts/core";

export type SeriesOption = LineSeriesOption | ScatterSeriesOption | CustomSeriesOption;
export type ChartOption = ComposeOption<
  | SeriesOption
  | GridComponentOption
  | TooltipComponentOption
  | AxisPointerComponentOption
  | DataZoomComponentOption
  | MarkLineComponentOption
  | TitleComponentOption
>;
