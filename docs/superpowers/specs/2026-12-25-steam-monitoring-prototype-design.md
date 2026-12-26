# Design: steam monitoring prototype

Date: 25 December 2026
Status: Approved in conversation on 25 December 2026.
Working name in the app: **Columnwise**. It is one constant, so you can change it.

## Intent

Build a working web app for the workflow in `PRD.md`, before plant data exists. The likely use is a demo for plant engineers and investors, and a code base that can grow into the product.

`PRD.md` says not to start the backend until Step 5 passes. The user chose to build the prototype first. The prototype therefore proves the workflow. It does not prove accuracy or savings.

## Goals

- All seven screens from `plans/07-dashboard.md`, plus a Method screen and a report export.
- The same path for demo data and real files: upload, map, check, analyze, review, export.
- A simulated column that follows unit operations theory, with known faults and a separate answer key.
- Real public data to test import and sensor checks.
- One command to start everything.

## Not in this prototype

- Microsoft Entra ID, Azure Blob Storage, and Azure deployment. Each has one replaceable module.
- Plant control, live historian connection, digital twin, and LLM features.
- Proof of savings. Simulated results are not evidence.

## Approaches considered

| Approach | Trade-off | Decision |
| --- | --- | --- |
| PostgreSQL, API, and worker in Docker | Needs Docker Desktop. Matches the PRD, so nothing is rewritten later. | **Chosen** |
| SQLite with background threads | Starts faster. The job queue, bulk import, and constraints need a rewrite later. | Rejected |
| Analysis script and notebook only | Follows the PRD order. It is not the full prototype the user asked for. | Rejected |

## Data

| Source | Real | Use |
| --- | --- | --- |
| Simulated methanol-water column, six months, 5-minute values | No | Main demo. Tests compare results with the answer key. |
| TUM continuous mini-plant, Zenodo 17628963, CC BY 4.0 | Yes, lab scale | Import, units, and sensor checks. It has no steam flow, so the app must refuse a steam analysis. |
| Distillation tower, openmv.net | Yes | Import of sparse data with days between rows. |
| Published methanol-water equilibrium data | Yes | Checks the thermodynamics in the simulator. |

Every screen that shows simulated data says "Simulated data".

### Simulated column

Theory, all standard unit operations methods:

- Vapor-liquid equilibrium from an activity model and Antoine vapor pressures.
- Minimum reflux from the pinch, minimum stages from Fenske, and actual reflux from the Gilliland correlation.
- Reboiler duty from an overall heat balance: distillate, bottoms, condenser, feed preheat, and heat loss.
- Flooding from vapor load against a capacity limit, seen as a rise in column pressure drop.

Planted problems, each with a different signature:

| Problem | Steam | Other signs |
| --- | --- | --- |
| Excess reflux | Up | Reflux ratio and purity up |
| Leaking steam trap | Up | Condensate temperature up, column unchanged |
| Fouled feed preheater | Up slowly | Feed temperature down |
| Flooding | Up | Pressure drop up, purity down |
| Small trap leak | Up slightly | A hard case. The app may miss it. |

Planted data faults: stuck sensor, historian gap, impossible values, repeated rows, a drifting flow meter, text in place of numbers, and the October clock change. Planted events: shutdowns, grade changes, and a calibration.

## Analysis rules

All values live in a versioned rule set. Rule sets start as "Not approved by an engineer".

1. Convert to standard units. Flag gaps, stuck sensors, and impossible values. Never fill them.
2. Exclude shutdowns, calibration, quality overrides, and grade-change transitions.
3. Find stable periods from feed flow, pressure, and top temperature. Steam is not used here, because unsteady steam is a possible symptom. Cut stable time into periods of 4 to 8 hours.
4. Reject periods with a material balance error above 3 %.
5. Join a laboratory result only if its sample time, minus the documented lag, falls inside the period.
6. Calculate specific steam consumption only for on-spec product above a minimum amount.
7. Compare with **past** periods that have the same grade and similar feed flow, feed composition, and pressure. Expected value is the median. The range uses the median absolute deviation, with a minimum width.
8. Periods already flagged as high do not join later baselines, unless an engineer marks them "false".
9. Fewer than the minimum number of comparable periods gives "insufficient data".
10. Two or more high periods in a row make one deviation.

Reflux, feed temperature, condensate temperature, and pressure drop are **not** used for matching. They are evidence. If the app matched on them, it would hide the steam lost through them.

## Decisions by the process engineer, 25 December 2026

These are starting values for the demo. An engineer who knows the plant column must still approve them.

**Levels.** The increase is steam compared with similar feed flow, feed composition, pressure, and quality.

| Increase | Level |
| --- | --- |
| Below 3 % | Recorded in the trend. No alert. |
| 3 % to below 5 % | Watch, when it persists or grows |
| 5 % or more | Investigate, when it persists |
| 3 % to below 5 % with strong supporting evidence | Investigate |

**High steam while the product is off-spec.** This is a separate warning.

- Compare steam per tonne of feed with on-spec operation at similar feed, pressure, and grade.
- Show the steam deviation, the product result, its limit, and its sample time.
- When only part of a period is off-spec, keep steam per tonne of on-spec product and show the off-spec share.
- A laboratory result is valid for a limited time after its sample. After that, quality is unknown.

**Wording.** Use "possible steam loss" and "may be contributing". Never name a trap leak, fouling, or flooding as the cause.

**Tests.** Add planted leaks of 3 to 5 %, and a preheater that fouls and recovers after cleaning.

## Architecture

```
browser -> web (nginx, React build) -> api (FastAPI) -> PostgreSQL <- worker (Procrastinate)
                                         \-> file storage <-/
```

- `backend/app/engine`: pure analysis. No web or database imports. It can move to another service.
- `backend/app/simulator`: demo data. The engine never imports it.
- `backend/app/api`, `backend/app/services`, `backend/app/jobs`, `backend/app/db`: the service.
- `frontend/src`: React, TypeScript, Vite, ECharts. API types come from the OpenAPI schema.

Raw readings keep their original tag, value, and unit. Mapping and units apply at analysis time, so a mapping change never edits history. Each run stores the file list, event snapshot, mapping version, rule version, and engine version.

Quality flags are stored per run as time intervals, not per reading. This differs from the PRD data model. It keeps the readings unchanged when a rule changes.

## Security

- Login with hashed passwords and a server-side session in an HttpOnly cookie.
- Every request checks organization and site. A resource in another organization returns 404.
- Ports open on this computer only.
- No process data in logs.

## Wording

Use "higher than comparable periods", "associated with", and "estimated value". Do not use "wasted", "caused by", or "savings".

## Success

- `docker compose up` starts the app with the demo column ready.
- The app finds the planted steam problems, except possibly the small leak, and reports the false alarms honestly.
- A shutdown is never a deviation, and a baseline never uses later data.
- One organization cannot read another organization's data.
- Importing the same file again adds no readings.
