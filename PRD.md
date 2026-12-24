# PRD: Distillation column steam monitoring

Date: 24 December 2026
Status: Draft. No code yet.
Source: `Distillation_Process_Optimization_Expanded.pdf`

## 1. Summary

The product finds periods when a distillation column used more steam than expected. It compares each period with similar past operation and shows the evidence. An engineer decides what to do.

A distillation column separates liquids by boiling. The reboiler at the bottom uses steam to supply the heat. Steam use changes with feed, throughput, pressure, and product purity, so a simple average can mislead.

Three points are still hypotheses:

- Excess steam use is a frequent and costly problem.
- Plants will share enough data to analyze it.
- The analysis finds useful cases that engineers do not already know about.

Steps 1 to 5 test these points before we build a web app.

## 2. Users

| Role | Need |
| --- | --- |
| Process engineer (main user) | Find unusual steam use and check possible reasons |
| Utilities or energy manager | See where steam is lost and what it costs |
| Plant or operations manager (possible buyer) | Trusted evidence before changing operation |

## 3. Goals

- Compare steam use only between similar operating periods.
- Show the data, baseline, and uncertainty behind every deviation.
- Reduce the time needed to investigate one steam problem.
- Record the engineer's conclusion for each case.

## 4. Not in the MVP

- Control of the plant, or automatic setpoint changes
- Live historian connection; the MVP imports files
- Full process simulation or a digital twin
- Claims about cause, safety, or guaranteed savings
- Several column types at the same time

## 5. User workflow

1. The engineer creates a column and uploads historian and laboratory files.
2. The engineer maps each tag to a meaning and a unit.
3. The system checks time zones, gaps, bad sensors, and the material balance.
4. The engineer confirms shutdowns, grade changes, and other events.
5. The system finds stable periods and groups similar operation.
6. The system compares actual steam use with the expected range.
7. The engineer opens a deviation and checks the trends and evidence.
8. The engineer records a conclusion and exports a report.

A historian is the plant database that stores sensor readings over time. A tag is the name of one sensor signal.

## 6. Functional requirements

| ID | Requirement | Acceptance check |
| --- | --- | --- |
| F1 | Import CSV and Excel files | The original file is stored unchanged with its hash |
| F2 | Map tags | Analysis cannot start until every required tag has a meaning and a unit |
| F3 | Align data | All times use one time zone; laboratory results use sample time and documented lag |
| F4 | Check data quality | Gaps, stuck sensors, and impossible values are flagged, never silently filled |
| F5 | Check material balance | Periods outside the approved balance error are flagged |
| F6 | Mark events | Shutdowns, calibration, quality overrides, and grade changes are excluded or separated |
| F7 | Find stable periods | The same data and rule version always give the same periods |
| F8 | Compare with a baseline | Each result shows the comparable periods and an expected range |
| F9 | Show insufficient data | The system gives no result when there are too few comparable periods |
| F10 | Review a deviation | The engineer can see the trends and record a conclusion |
| F11 | Export a report | The report includes data, exclusions, method version, uncertainty, and conclusion |

## 7. Data

| Data | Need |
| --- | --- |
| Feed, distillate, and bottoms flow | Required |
| Reboiler steam flow | Required |
| Column pressure and temperatures | Required |
| Product quality with sample times | Required |
| Shutdowns and operating modes | Required |
| Steam pressure and temperature, and condensate conditions | Needed for heat duty |
| Reflux flow | Strongly preferred |
| Feed composition and temperature | Strongly preferred |
| Maintenance and calibration logs | Strongly preferred |
| Site steam cost | Needed only for value estimates |

## 8. Calculations

- **Material balance:** feed is approximately distillate plus bottoms, after storage changes and measurement error.
- **Specific steam consumption:** steam mass / on-spec product mass, over the same stable period.
- **Reboiler duty:** steam mass flow x (inlet steam enthalpy - condensate enthalpy). Calculate it only when the steam conditions are known.
- **Excess steam:** actual steam - expected steam for comparable operation.
- **Estimated value:** excess steam avoided x the site's marginal steam cost, adjusted for throughput, feed, and quality, minus implementation cost.

Do not calculate specific steam consumption when on-spec product is zero or very small.

### Baseline method

1. Start with a simple baseline: the median and spread of similar periods.
2. Try regression or gradient-boosted trees only if the simple baseline is not good enough.
3. Test every model on later data than the data used to build it.

Do not use boilup or reboiler duty to predict steam. They almost repeat the steam value. Treat reflux with care too: if the model uses it as normal input, it can hide steam lost through excess reflux.

## 9. Technical design

| Layer | Choice |
| --- | --- |
| Frontend | React, TypeScript, Vite, Apache ECharts |
| Backend | Python, FastAPI, Pydantic |
| Analysis | pandas, NumPy, SciPy, scikit-learn |
| Units and steam properties | Pint and CoolProp |
| Prototype data | Parquet files |
| Product data and jobs | PostgreSQL, with Procrastinate for the job queue |
| File storage | Azure Blob Storage |
| Login | Microsoft Entra ID |
| Hosting | Azure Container Apps: one API container and one worker container |

The MVP does not need an LLM. The core work is engineering calculation and statistics. An LLM could later help to suggest tag meanings or draft reports, but it must not calculate results.

PostgreSQL is enough for the MVP. Consider TimescaleDB only if measured data volume makes it slow.

### Data model

| Table | Holds |
| --- | --- |
| `organization`, `user`, `site`, `column_unit` | Customers, access, plants, and columns |
| `data_file` | Original file, hash, and import status |
| `tag_mapping` | Tag, meaning, unit, and version |
| `reading`, `lab_result` | Time-stamped values and quality flags |
| `event` | Shutdowns, grade changes, calibration, and maintenance |
| `operating_period` | Stable periods and their operating group |
| `analysis_run` | Data, rule, and model versions |
| `deviation` | Actual value, expected range, and evidence |
| `review` | Conclusion, user, and time |

## 10. Security and safety

- Work in read-only advisory mode. The product never writes to a plant control system.
- Check on every request that the user belongs to the correct organization and site.
- Encrypt files and data in transit and at rest.
- Do not write process data to application logs.
- Agree on data ownership, storage region, retention, and deletion before a pilot.
- Show missing data and uncertainty with every result.
- Say "associated with", not "caused by", unless an engineer has confirmed the cause.
- Any operating change follows the site's own procedures and safety review.

## 11. Success metrics

An engineer sets the pass thresholds in Step 3, before the final test.

| Metric | What it measures |
| --- | --- |
| Baseline error on later data | How well expected steam matches normal operation |
| Improvement over the simple baseline | Whether a complex model is worth using |
| Range coverage | How often normal values fall inside the expected range |
| Useful deviation rate | Flagged cases that an engineer calls useful |
| Missed known events | Known steam problems that the system did not flag |
| Usable data | Share of operating time that supports a result |
| Investigation time | Time per case, compared with the manual process |

## 12. Steps

| Step | Plan | Result |
| --- | --- | --- |
| 1 | [Interviews](plans/01-interviews.md) | Proof that the problem is real |
| 2 | [Get plant data](plans/02-get-plant-data.md) | Permitted data for one column |
| 3 | [Reproduce one investigation](plans/03-reproduce-one-investigation.md) | A known case, approved rules, and thresholds |
| 4 | [Analysis script](plans/04-analysis-script.md) | Steam deviations with evidence |
| 5 | [Validation](plans/05-validation.md) | A decision to build, improve, or stop |
| 6 | [Backend](plans/06-backend.md) | Secure import, analysis, and records |
| 7 | [Dashboard](plans/07-dashboard.md) | A usable web app |
| 8 | [Pilot](plans/08-pilot.md) | Measured value and a paid pilot request |

Do not start Step 6 until Step 5 passes.

## 13. Competition

| Company | Focus reported in the PDF |
| --- | --- |
| Dualizer | Physics-based simulation and digital twins; closest software match |
| CVector | Operating decisions ranked by economic impact |
| Imubit | Neural-network optimization, including closed-loop control |
| UniSieve, Via Separations | Physical membranes, not software |

Our proposed difference is a small, read-only tool for one recurring steam problem. Interviews must show if buyers value this.

## 14. Risks

| Risk | Response |
| --- | --- |
| Plants will not share data | Ask early; offer anonymized tags and a small export |
| Feed composition is not measured | Show the limit and widen the uncertainty |
| Bad sensors create false deviations | Check data quality and material balance first |
| Correlation is presented as cause | Require an engineer's conclusion |
| Lower steam reduces product quality | Always show quality beside steam use |
| Savings are too small | Estimate value with real site costs before Step 6 |
| Existing tools already solve this | Ask about historian, simulator, and control tools |

## 15. Open questions

- [ ] Which column and product should we study first?
- [ ] Which utility loss happens often?
- [ ] Who owns the budget?
- [ ] Which historian and simulator does the plant use?
- [ ] How does the plant record feed changes?
- [ ] Which decisions can a pilot influence?
- [ ] What evidence does a buyer need?
- [ ] Does plant policy allow cloud storage?
