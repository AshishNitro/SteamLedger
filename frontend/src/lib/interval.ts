/** A stretch of time as the API gives it. The end is not part of it. */
interface Interval {
  start: string;
  end: string;
}

export const contains = ({ start, end }: Interval, ms: number) => Date.parse(start) <= ms && ms < Date.parse(end);
export const middleOf = ({ start, end }: Interval) => (Date.parse(start) + Date.parse(end)) / 2;
export const hoursIn = ({ start, end }: Interval) => (Date.parse(end) - Date.parse(start)) / 3_600_000;
