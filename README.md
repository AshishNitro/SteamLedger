# Columnwise: distillation column steam monitoring

Columnwise finds periods in which a distillation column used more steam than in comparable earlier operation. It shows the evidence. An engineer decides what it means. The app never controls the plant and never names a confirmed cause.

This is a prototype. All results so far come from **simulated data**. They do not prove accuracy on a real column.

## Start the app

You need Docker Desktop.

1. Start Docker Desktop.
2. In this folder, run `docker compose up --build`. The first start also creates the demo column.
3. Open http://localhost:8090. The login page shows the demo login.

Stop the app with `Ctrl+C`. Your data stays in Docker volumes.

To add a second column with real data from a laboratory mini-plant, run `docker compose run --rm migrate python -m app.cli seed-miniplant`. This column has no steam meter, so the app checks its data quality and refuses a steam analysis.

## Use your own data

1. **Add a column** with its product grades, time zone, and steam cost.
2. **Import** the historian, laboratory, event, and tag list files (CSV or Excel). The screen has an example file for each type.
3. **Tags:** confirm what each tag measures and its unit. The app only makes suggestions. It marks values that do not fit, for example a feed that differs from distillate plus bottoms.
4. **Data quality:** look at gaps, stuck sensors, and the material balance.
5. **Events:** mark shutdowns, grade changes, and calibrations.
6. **Deviations:** run the analysis, open an item, and save your conclusion.
7. **Method:** check the rules. An engineer must approve them before anyone trusts the results.

Did you import a wrong file? Select **Delete** next to it on the Import screen. The app removes the file and every value that came only from it. Earlier analyses keep their results and name the deleted file.

A result does not change by itself. After new files, tags, events, rules, or column settings, the app says that the result is old. Run the analysis again.

## How it decides

The app divides stable operation into periods of 4 to 8 hours. It compares the steam of each period with **earlier** on-spec periods of the same grade and with similar feed rate, pressure, and feed composition.

| Steam above comparable periods | Result |
| --- | --- |
| Below 3 % | Recorded, no alert |
| 3 % to below 5 % | **Watch**, when it persists |
| 5 % or more | **Investigate**, when it persists |
| 3 % to below 5 % with strong evidence, for example hotter condensate | **Investigate** |

When the product is off-spec, the app compares steam per tonne of **feed** and gives a separate warning. The limits are starting values. Each plant can change them on the Method screen.

The full method is in the [design](docs/superpowers/specs/2026-12-25-steam-monitoring-prototype-design.md). The product requirements are in [PRD.md](PRD.md). What is left, the open questions, and the next improvements are in [REQUIREMENTS.md](REQUIREMENTS.md).

## How well it works on simulated data

The [validation results](docs/validation-results.md) come from 12 simulated plants that were not used for development. Each covers six months.

| Planted problem | Found |
| --- | --- |
| 6 % or more extra steam | 31 of 33 |
| 3 % to 6 % extra steam | 23 of 27 |
| False items to investigate | 0 |

## Code

| Folder | Content |
| --- | --- |
| `backend/app/engine` | The calculation. It has no web or database code. |
| `backend/app/importer` | Reads CSV and Excel files |
| `backend/app/simulator` | Simulated methanol-water column with known problems |
| `backend/app/api`, `services`, `db`, `jobs`, `reporting` | API, database, background jobs, and report |
| `frontend` | React app. `frontend/openapi.json` is the contract with the API. |
| `knowledge-center` | Data, books, and notes, with their licences |

```
Browser → web (nginx, React) → api (FastAPI) → PostgreSQL ← worker
```

The worker imports files and runs analyses in the background. To handle more columns, start more workers: `docker compose up --scale worker=2`.

### Develop and test

```
# The page and the API reload after a change
docker compose -f docker-compose.yml -f docker-compose.dev.yml up --build

# All backend tests
docker compose -f docker-compose.yml -f docker-compose.dev.yml run --rm tests

# Frontend tests, in the folder frontend
npm ci
npm test

# Check the engine against the simulator, in the folder backend
python -m app.validation --seeds 1-12
```

This folder syncs to OneDrive. Run `npm ci` in a copy outside OneDrive, because it creates many thousands of small files.

## Add users

The app has no admin screen yet. Use these commands:

```
docker compose run --rm migrate python -m app.cli add-user --organization "Company" --site "Plant" --email "name@company.com" --name "Name"
docker compose run --rm migrate python -m app.cli reset-password --email "name@company.com"
```

Each command prints the password once. `add-user` for a known user gives access to one more site.

## Before a pilot with real plant data

The default settings are safe only on your own computer. Before other people connect:

1. Get written permission for the plant data, and agree where it is stored.
2. Put an HTTPS proxy in front of the app. Set `COOKIE_SECURE=true` and `ALLOWED_ORIGINS` to the real address. Limit uploads without a login there, because the app reads up to 100 MB before it refuses them.
3. Set your own `POSTGRES_PASSWORD` **before** the first start.
4. Set `DEMO_MODE=false`, and start with new volumes.
5. Make sure that the API sees the real network address of each user. Otherwise all users share one limit for wrong passwords.
6. Set up backups of both volumes, and test a restore.
7. Let a process engineer check and approve the rules for this column.

## Known limits

- The first 9 days or so have no result, because the app needs earlier periods to compare with.
- A problem that exists from the start becomes part of the normal range. A problem that begins together with a new feed rate can do the same.
- Fouling that builds up slowly is found late.
- The app does not detect gaps that a historian filled with straight lines, or a meter that stays at full scale.
- The app does not detect a false spike that lasts longer than one reading.
- A steam meter that shows only zero is excluded. A broken meter that stays at a small value above zero is not detected.
- If every value in a file looks like `1.010`, the app reads 1.01 and not 1010. The range on the Tags screen shows this mistake.
