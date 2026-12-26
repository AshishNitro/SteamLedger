type Linear = readonly [factor: number, offset: number];

const AIR_BAR = 1.01325;

/** Steps to one common unit per quantity: t/h, °C, bar absolute, and wt%. Same values as backend/app/engine/units.py. */
const toCommon: Record<string, Linear> = {
  "t/h": [1, 0],
  "kg/h": [0.001, 0],
  "kg/min": [0.06, 0],
  "kg/s": [3.6, 0],
  "lb/h": [0.00045359237, 0],
  "klb/h": [0.45359237, 0],
  degC: [1, 0],
  degF: [5 / 9, -160 / 9],
  K: [1, -273.15],
  bar: [1, 0],
  "bar(g)": [1, AIR_BAR],
  mbar: [0.001, 0],
  kPa: [0.01, 0],
  "kPa(g)": [0.01, AIR_BAR],
  MPa: [10, 0],
  psi: [0.0689475729, 0],
  "psi(g)": [0.0689475729, AIR_BAR],
  mmHg: [0.00133322387, 0],
  inH2O: [0.0024908891, 0],
  "wt%": [1, 0],
  "kg/kg": [100, 0],
  "ppm(w)": [0.0001, 0],
};

/** Converts between two units of one quantity. Null when a unit is not known here. */
export function convert(value: number, from: string, to: string): number | null {
  const source = toCommon[from];
  const target = toCommon[to];
  return source && target ? (value * source[0] + source[1] - target[1]) / target[0] : null;
}
