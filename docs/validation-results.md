# Validation results, 25 December 2026

**This is simulated data. It does not prove accuracy on a real column, and it does not prove savings.** The simulator and the engine come from the same project, so a real plant will give more misses and more false items.

## Method

- Engine version 2.0.0 with default rules. Version 2.0.1 gives the same results on these plants. It only adds the exclusion of zero steam readings.
- 12 simulated plants with six months each, seeds 101 to 112. Each has six steam problems, and one period of weak feed that is not a steam problem.
- The engine was developed on seeds 1 to 12 only. Seeds 101 to 112 were used once, after the last change.
- "Found" means that a deviation overlaps the planted problem.

## Results

| Planted extra steam | Found | To investigate | Start error, median | Extra steam found |
| --- | --- | --- | --- | --- |
| 6 % or more | 31 of 33 | 31 | 2 h late | 84 % of the true amount |
| 3 % to 6 % | 23 of 27 | 19 | 59 h late | 62 % of the true amount |
| Below 3 % | 0 of 12 | 0 | | The rules give no alert here |

- False items to investigate: **0** in 72 plant-months. The target was fewer than 1 per six months.
- Watch items: 0.10 per month.

| Problem | Found |
| --- | --- |
| Excess reflux, 6 % or more | 12 of 12 |
| Trap leak, 6 % or more | 9 of 9 |
| Flooding, 6 % or more | 10 of 12 |
| Preheater fouling, 3 % to 6 % | 12 of 12, often late |
| Trap leak, 3 % to 6 % | 11 of 15 |

The six missed problems of 3 % or more used 24 to 49 t of extra steam each. All problems together used 3,543 t, and 3,110 t of that (88 %) belongs to problems that the app found.

## Comparison with regression models

Each model predicted the steam of 3,451 later normal periods.

| Method | Median error | 95th percentile |
| --- | --- | --- |
| Median of comparable periods (used in the app) | 1.06 % | 3.30 % |
| Ridge regression | 1.14 % | 3.27 % |
| Gradient-boosted trees | 1.12 % | 3.51 % |

The models are not better, and an engineer can check the median by hand. So the app uses the median.

## Repeat this check

In the folder `backend`: `python -m app.validation --seeds 101-112`

These seeds are now known. For the next change to the engine, use new ones.
