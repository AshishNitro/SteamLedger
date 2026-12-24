# Step 4: Analysis script

**Goal:** Find unusual steam use automatically and show the evidence.
**Needs:** Data and approved rules from Steps 2 and 3.
**Result:** A Python command-line script. No web app or database.

## Input and output

- **Input:** historian file, laboratory file, event file, and tag mapping file.
- **Output:** a list of deviations, charts, and a data quality report.

## Tasks

### Prepare the data

- [ ] Create the Python project and tests.
- [ ] Read the files with pandas and save clean data as Parquet.
- [ ] Convert units with Pint.
- [ ] Convert all times to UTC. Keep the plant time zone for display.
- [ ] Flag gaps, stuck sensors, duplicates, and impossible values.
- [ ] Join laboratory results by sample time and documented lag.
- [ ] Exclude or separate marked events.

### Calculate

- [ ] Check the material balance.
- [ ] Find stable periods.
- [ ] Calculate specific steam consumption.
- [ ] Calculate reboiler duty with CoolProp when conditions are known.
- [ ] Group similar operation.
- [ ] Calculate the expected steam range from past comparable periods only.
- [ ] Return `insufficient data` when there are too few comparable periods.

### Show the evidence

- [ ] List each deviation with its time, actual value, and expected range.
- [ ] Show feed, throughput, pressure, and quality beside steam use.
- [ ] List the comparable periods and excluded data.

## Build order

Reproduce the Step 3 case first. Then run the script on all visible data.

## Tests to write

- Unit conversion and steam duty give known answers
- Daylight saving changes do not move or duplicate data
- A laboratory result never joins the wrong sample period
- Zero on-spec product does not cause a false result
- Baselines never use future data
- A shutdown is never reported as a steam problem

## Do not

- Fill long data gaps with guessed values
- Predict steam from boilup or reboiler duty
- Say that a related tag caused the deviation
- Use the hidden test period

## Done when

- [ ] The script reproduces the Step 3 case.
- [ ] Every deviation shows its evidence and expected range.
- [ ] All tests pass.
