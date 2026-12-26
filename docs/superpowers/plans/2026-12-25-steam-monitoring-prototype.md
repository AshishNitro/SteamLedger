# Steam Monitoring Prototype Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a working web app that finds unusual reboiler steam use in one distillation column and shows the evidence.

**Architecture:** A pure Python engine does all calculations. FastAPI and a Procrastinate worker call it and store results in PostgreSQL. A React app shows the workflow. Docker Compose runs everything.

**Tech Stack:** Python 3.15, FastAPI, SQLAlchemy 2, Alembic, Procrastinate, pandas, Pint, CoolProp, scikit-learn, PostgreSQL 17, React, TypeScript, Vite, TanStack Query, ECharts.

**Spec:** `docs/superpowers/specs/2026-12-25-steam-monitoring-prototype-design.md`

## Global Constraints

- The engine imports no web, database, or simulator code.
- Baselines use past periods only.
- Data gaps are flagged and never filled.
- All stored times are UTC. All displayed times use the plant time zone.
- Wording: "higher than comparable periods", "associated with", "estimated value".
- Every request checks organization and site. Another organization's resource returns 404.
- No process data in logs.
- Ports bind to 127.0.0.1.
- Installed packages stay inside Docker images, because the project folder is in OneDrive.

## Review Focus

1. European export with `;` separators and decimal commas: values import correctly, not as text. (Task 3)
2. Dates such as `03/04/2026` where day and month are both possible: import stops and asks for the date order. (Task 3)
3. The repeated hour when daylight saving ends: both hours import at the correct UTC time. (Task 3)
4. Historian text such as `Bad` or `I/O Timeout`: it becomes a flagged gap, not zero. (Task 3)
5. Gauge pressure mapped as absolute pressure, or a column with no steam tag: units are explicit, and analysis refuses to start with a clear list. (Tasks 2, 5)

---

### Task 1: Simulated column

**Files:** `backend/app/simulator/{thermo,column,plant,export}.py`, `backend/tests/simulator/`

**Produces:** `thermo.bubble_point(x, p_bar) -> (t_c, y)`; `column.solve(ColumnInputs) -> ColumnState`; `plant.simulate(seed) -> SimulatedPlant` with `readings`, `lab`, `events`, `tag_list`, `answer_key`; `export.write_files(plant, folder)`.

- [ ] Tests: bubble point and vapor composition match published values at 1 atm; heat balance closes; steam rises with reflux, colder feed, and higher purity; minimum reflux is below actual reflux; the same seed gives the same data.
- [ ] Implement, run `pytest tests/simulator`, commit.

### Task 2: Engine

**Files:** `backend/app/engine/{meanings,units,steam,rules,quality,periods,baseline,deviations,pipeline}.py`, `backend/tests/engine/`

**Produces:** `rules.RuleSet` (Pydantic, all limits); `units.to_canonical(values, unit, meaning)`; `quality.check(frame, lab, rules) -> list[QualityIssue]`; `periods.find(frame, exclusions, rules) -> list[Period]`; `baseline.compare(periods, rules)`; `deviations.group(periods, rules) -> list[Deviation]`; `pipeline.run(AnalysisInput) -> AnalysisResult`.

- [ ] Tests from `plans/04-analysis-script.md`: known unit and duty answers; lab result never joins the wrong period; zero on-spec product gives no result; baselines never use later data (changing later data does not change earlier results); shutdown is never a deviation; too few periods gives `insufficient`.
- [ ] Test: same input and rules give identical output.
- [ ] Test on three seeds: planted problems of 6 % or more are found. Record false alarms.
- [ ] Implement, run `pytest tests/engine`, commit.

### Task 3: File import

**Files:** `backend/app/importer/{read,timestamps,historian,lab,events,tag_list}.py`, `backend/tests/importer/`

**Produces:** `read_table(path) -> DataFrame` of text; `to_utc(series, tz, date_order) -> TimestampResult`; `parse_historian(path, tz, date_order) -> HistorianImport` with `readings` and an `ImportReport`; the same shape for lab, events, and tag list.

- [ ] Tests: wide and long layouts; Review Focus 1 to 4; skipped spring hour; duplicate rows counted; empty file, wrong type, and missing time column give clear errors; Excel file.
- [ ] Test with an excerpt of the real mini-plant data and the real tower data.
- [ ] Implement, run `pytest tests/importer`, commit.

### Task 4: Database, login, and access

**Files:** `backend/app/{config,storage,security}.py`, `backend/app/db/`, `backend/migrations/`, `backend/app/api/{deps,auth}.py`, `docker-compose.yml`, `backend/Dockerfile`, `backend/tests/api/`

**Produces:** tables from PRD section 9; `deps.current_user`, `deps.get_column`, `deps.get_run`, `deps.get_deviation`, which return 404 outside the user's sites; `storage.Storage` with `save`, `open`.

- [ ] Tests: wrong password, expired session, logout; every column, run, deviation, and file route returns 404 for another organization; a user without site access gets 404.
- [ ] Implement, run `pytest tests/api`, commit.

### Task 5: API and worker

**Files:** `backend/app/api/{sites,files,tags,events,rules,runs,deviations}.py`, `backend/app/services/`, `backend/app/jobs/`, `backend/app/reporting/`, `backend/app/cli.py`

**Produces:** the routes in the spec; jobs `import_file(file_id)` and `run_analysis(run_id)`; `cli migrate`, `cli seed`, `cli seed-miniplant`, `cli validate`.

- [ ] Tests: importing the same file again adds no readings; repeated job is safe; analysis without a required tag returns the missing list; service result equals engine result; old runs keep their results after a mapping or rule change; report contains data, exclusions, versions, range, and conclusion; report escapes HTML.
- [ ] Implement, run `pytest`, commit.

### Task 6: Frontend

**Files:** `frontend/`

**Produces:** login, columns, import, tags, data quality, events, deviations, investigation, method; typed client generated from `openapi.json`.

- [ ] Unit tests: time axis labels in the plant zone across the clock change; gaps break the line; number and unit formatting.
- [ ] Build the screens, run `npm test`, `npm run typecheck`, `npm run build`, commit.
- [ ] Open every screen in a browser at desktop and narrow widths and fix defects.

### Task 7: Validation, documents, and final check

- [ ] `cli validate`: compare the median baseline with ridge regression and gradient-boosted trees on later data. Print recall, false alarms, range coverage, and baseline error for several seeds.
- [ ] Write `README.md`: start, demo login, structure, how to add a tag meaning, a rule, or a screen, and the limits.
- [ ] Start from a clean state with `docker compose up` and complete the full workflow.
- [ ] Independent code review of the branch. Fix confirmed problems.
