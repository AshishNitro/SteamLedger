# Columnwise | Sources for the Skydive findings

26 December 2026 · Companion to the local notes in `Skydive Testing/improvements.md`. Paths below are relative to the project root unless linked. This is a source review. Proposed checks have not been run against the app.

**Decision.** Start with the raw TUM file for preflight, OpenMV for precision and the refinery case for a faulty steam meter. Keep full industrial validation open. No reviewed source establishes measured feed, both products, reboiler steam, quality, specifications and operating history together for one column with permission for this use.

## 1. Closest match already on disk

[LostRunes debutanizer repository](https://github.com/LostRunes/debutanizer-model) · [Original CSV](https://github.com/LostRunes/debutanizer-model/blob/main/9.DB%20DATA%20-B.csv) · [Processed file](https://github.com/LostRunes/debutanizer-model/blob/main/data/clean_data.parquet)

The Git blob ID of local `Skydive Testing/clean_data.parquet` matches the upstream object, `0536d83dd782c0b0bc13e55d13cf60abf6078f3a`. Recheck with `git hash-object "Skydive Testing/clean_data.parquet"`. This establishes file identity. The operator, use rights, calibration and transformations still need confirmation.

I inspected the upstream CSV (blob `e6f76c80c1c45f2c049d76b5b1c3e5677d77c19a`). Its first three lines contain descriptions, tag codes and units. There are 11,399 unique timestamp strings from 16 April 2023 07:00 through 30 April 2026 06:00. Of 11,398 successive clock differences, 11,396 are one hour. Two span 9,043 and 6,200 hours. These are wall-clock differences with no verified zone. Split at those gaps. The processed file has 11,343 rows. Reconcile the 56-row difference before treating the cleaned series as representative.

| Raw code | What the export says | Use or restriction |
|---|---|---|
| 1145FIC1101 | Feed flow, TPH | Confirm metric basis and actual measured value versus setpoint |
| 1150FIC1101 | Reboiling steam flow, TPH | Test steam mapping after confirmation |
| 1150FIC1202 | Reflux flow, TPH | Internal recycle, never substitute for distillate |
| 1150PIC1101 | Top pressure | Source unit text is garbled and appears gauge-based. Reconcile with the owner before conversion |
| 1150TI1107, 1150TI1202, 1150TI1105, 1150TIC1101 | Reboiler outlet, top, bottom and control tray temperatures | Confirm units from workbook or tag dictionary |
| 1150AI14011F, 1150AI14011G | Bottom C4H6 and C4H8, wt% | Analyzer readings need method, sample alignment and applicable limits. Do not invent a purity specification |

**Use for** header mapping, gap detection and exploratory signal checks once permitted. The app accepts CSV, TXT and XLSX. Preserve all three header rows in a sidecar if preparing a single-header CSV. Keep the original immutable. Treat derived health flags and campaign IDs as comparison aids only.

**Quality mismatch.** The app expects `distillate_purity` in `backend/app/engine/meanings.py`. Both C4 channels describe the bottoms stream. Ask specifically for overhead product samples and matching specifications to test the current method. Even a verified bottoms limit would describe a different product.

**Request from the data owner** measured overhead and bottoms mass flows, source timezone, raw cadence and aggregation, tag definitions, lab collection records, lag, effective grade limits, operating events, cleaning log and usage rights. Hourly averages may still be too coarse. Never derive one missing outlet by subtraction and then claim an independent balance check.

## 2. Additional sources and access routes

| Source | Best test | Limits and contact |
|---|---|---|
| [Australian refinery data, SACAC](https://sacac.org.za/resources/) · [Nina Thornhill's case notes](https://sacac.org.za/wp-content/uploads/2023/07/AustralianRefineryDatasetFromNFThornhill_Notes.pdf) | 20-second measurements with a documented faulty FC1 steam meter. Compare flow, controller output, temperature and analyzer trends. Test whether apparent excess steam triggers a sensor review | Condensate accumulated at the orifice plate. A meter fault does not establish real steam waste. Preserve normalized scales and relative time. Ask piddata@sacac.org.za about reuse and related records |
| [Dow training workbook](https://github.com/DSCI-GT/DA4CHE/blob/main/2-regression/data/impurity_dataset-training.xlsx) · [Georgia Tech provenance](https://www.medford.chbe.gatech.edu/DA4CHE/4-data_management/intro.html) · [CMU tag table](https://ulissigroup.cheme.cmu.edu/F22-06-325/homeworks/HW4.html) | Dated industrial data for missing values, outliers and a test that rejects cross-column mappings | x39 is feed-column steam. x2, x5 and x6 refer to the primary column. Do not combine them into one balance. Educational use documented. Ask [Andrew Medford](https://chbe.gatech.edu/directory/person/andrew-medford) for a Dow data-owner introduction and same-column records |
| [MIT Manipal, Advanced Process Control Lab](https://zenodo.org/records/22763516) | Heater-current negative control, reflux and tray temperatures | Contact listed researcher Thirunavukkarasu Indiran for metadata or an introduction to an industrial partner. Heater current cannot stand in for steam |
| [TUM continuous mini-plant](https://doi.org/10.5281/zenodo.17628963) | Real duplicate headers, time-only input, sensor anomalies | Request experiment date, clock zone, rollover and duplicate channel identities from depositors. Preserve attribution. No steam series established |
| [OpenMV tower](https://openmv.net/info/distillation-tower) | Date-only snapshots, 253 rows and 27 variables | Preserve dates without implying midnight. Coded flows and vapour pressure cannot establish steam per tonne of on-spec product |
| [Debutanizer mirror](https://github.com/ydcyly/DC-dataset) · [study](https://pmc.ncbi.nlm.nih.gov/articles/PMC9505118/) | Missing-time refusal | Local `debutanizer column.csv` ends in U8, not UB as reported. Do not assume the output identity or construct dates from the paper's cadence. Separate from LostRunes |

## 3. Engineering sources and acceptance checks

### P1 · Preflight and original data

Use `Skydive Testing/ContinuousDistillationData/ContinuousDistillationData/ScenarioB_BinaryComponent_n-butanolwater/operating_point_001/train_normal_experiment_001.csv`. The local ZIP matches the SHA-256 in `backend/app/importer/miniplant.py`. The existing importer fixture is from Scenario A.

| Original header | One-based positions | First row at 17:20:30 |
|---|---|---|
| A103 | 34 and 73 | 4.52 and 0.08 |
| M103 | 38 and 74 | 2.879997 and 0 |

The values differ. In `backend/app/importer/read.py`, _name_columns currently raises on the first repeated name. Show both groups and sample rows in `frontend/src/screens/Import.tsx`. Use [W3C tabular metadata](https://www.w3.org/TR/tabular-metadata/) to distinguish source titles from unique identifiers. Require explicit aliases keyed by file hash and position, reject collisions and retain the source, actor, timestamp and mapping. Check that downloading the original gives the same hash. Extend `backend/tests/importer/test_read.py` and `backend/tests/api/test_import.py`.

### P1 · Timestamp precision and readiness

Inspect `backend/app/importer/{timestamps,historian,read}.py`, `backend/app/services/{columns,runs}.py` and `frontend/src/lib/importReport.ts`. Use [Python zoneinfo](https://docs.python.org/3/library/zoneinfo.html) for repeated clocks. Preserve original precision before conversion, including Excel cell formats. Report counts and examples for date-only, time-only, full and missing times. Keep unsupported rows out of interval analysis.

Extend `backend/tests/importer/test_real_data.py` beyond its current OpenMV midnight assertion. A genuine midnight timestamp must remain distinguishable from a bare date. For time-only rows, require evidence for the start date, zone and order. Preview day changes and UTC conversions before confirmation. Reject ambiguous backwards jumps. Test spring gaps and repeated autumn hours in `test_timestamps.py`. A file with no time field stays blocked.

Show missing flow, pressure and temperature roles, incompatible units, sample/spec coverage, reviewed events and insufficient cadence separately. Distinguish an explicitly reviewed event-free interval from missing logs. Enforce on the server in start_run as well as the UI. Allow supported quality checks alone. Assert no dated steam result for heater-only, undated or unsupported sparse input.

### P1 · Draft and report provenance

Start at `backend/app/api/schemas.py`, `backend/app/services/columns.py` and `frontend/src/screens/ColumnForm.tsx`. Allow unknown grade, zone and lag in draft. Zero lag is a real value requiring confirmation. Flag the three placeholder setups described in the findings and exclude them from production analysis.

Extend settings_now in `backend/app/services/runs.py` with a configuration revision, timezone and verification evidence. Keep existing file hashes, engine, rules, events and mapping snapshots. Follow [W3C PROV revision semantics](https://www.w3.org/TR/prov-dm/) for who changed what, when and why. Use run-specific settings in `backend/app/reporting/{report.py,report.html.j2}`. Test in `backend/tests/api/{test_setup,test_runs,test_report}.py` that later edits leave historical reports unchanged. A timezone correction requires review of affected imports.

### P1 · Regression suite

Existing files under `backend/tests/engine/` provide starting points. Add one connected upload → mapping → quality → events → stable periods → baseline → investigation → export test. Keep controlled boundary fixtures distinct from industrial validation.

| Existing tests | Assertion to carry through to the report |
|---|---|
| test_quality, test_real_flow_signal, test_real_frozen_tags | Preserve gap, stuck and impossible-reading reasons. Separate sustained zero flow from frozen nonzero readings |
| test_units, test_pipeline | Equivalent units preserve results. Account for excluded time once, including overlapping failures |
| test_periods, test_rules | Check lab lag boundaries, shutdown and restart, material imbalance and zero product. Avoid division by zero |
| test_off_spec | Suppress on-spec product intensity when off-spec. Label any separate feed-based warning clearly |
| test_baseline, test_pipeline | Refuse inadequate history. Append later extreme data and assert earlier comparator IDs and ranges remain unchanged |

### P2 · Deployment recovery

`frontend/nginx.conf` already revalidates HTML, caches versioned assets and returns 404 for missing assets. A stale tab is a hypothesis. Collect failing resource URL, HTTP status, build ID, time and [Vite preload error](https://vite.dev/guide/build#load-error-handling) without review text. Compare to deployment logs. Inspect `frontend/src/routes.tsx`, `frontend/src/screens/NotFound.tsx` and `ConclusionForm.tsx` in that screens directory. Retry currently reloads the page.

Keep prior hashed assets during rollout. Test build A with an unsaved review, deploy B, open a lazy route, then repeat with a missing chunk and a network outage. Require either compatible loading or one explicit recovery with the draft restored to the right user and case. Prevent reload loops. Extend `frontend/tests/states.test.tsx` with a real two-build browser check.

## 4. Close the industrial validation gap

Use [the project acquisition checklist](../plans/02-get-plant-data.md) and [independent investigation plan](../plans/03-reproduce-one-investigation.md). Suggested request, ready to send after choosing a recipient:

> Could you authorize an anonymized retrospective study of one steam-heated column? We seek 6–12 months of synchronized historian, laboratory, tag dictionary and event exports, preferably at 1–5 minute historian cadence, including earlier stable operation and a known steam incident. Please include measured feed, distillate, bottoms, reboiler steam, pressure, temperatures, reflux and feed conditions where available. We need actual sample collection times, quality basis, applicable grade limits, lag, operating modes, outages, maintenance and calibration records. Please include original units, timezone, meter basis, gaps and any averaging, plus independent calculations for one normal and one abnormal window. What usage, storage, retention and deletion terms apply?

Request separate CSV or XLSX files up to 100 MB each with actual dates and times. Before running, agree tolerances from meter uncertainty and sample timing with the plant reviewer. Independently integrate matched flows over common valid intervals. For the simple two-outlet boundary check 100 × (feed − distillate − bottoms) / feed for positive feed, accounting separately for inventory changes or additional streams. Divide steam mass by positive on-spec product mass over the same eligible periods. Recompute the range from earlier eligible same-grade comparators under the frozen rules. Compare exclusion counts, durations, IDs and metrics to both UI and HTML. Record discrepancies before accepting results. No outreach or plant validation has occurred.
