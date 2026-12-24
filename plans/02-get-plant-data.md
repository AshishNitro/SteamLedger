# Step 2: Get plant data

**Goal:** Get useful historical data for one distillation column.
**Needs:** A plant contact from Step 1. You can run both steps at the same time.
**Result:** One permitted dataset with clear tag descriptions.

## Get permission first

The written permission must answer:

- Can we use the data for analysis and testing?
- Can we store it in the cloud, and in which region?
- How long can we keep it?
- Who owns the results?
- How do we delete the data?

## Ask for

- [ ] Feed, distillate, and bottoms flow
- [ ] Reboiler steam flow
- [ ] Steam pressure and temperature, and condensate conditions
- [ ] Column pressure and temperatures
- [ ] Reflux flow
- [ ] Feed temperature and composition, if measured
- [ ] Product quality with the **sample time**, not only the result time
- [ ] Shutdowns, grade changes, and operating modes
- [ ] Maintenance and calibration logs
- [ ] Tag list with descriptions, units, and normal ranges
- [ ] A simple process diagram of the column

## Export details

- **Period:** ask for 6 to 12 months as a starting point. It must include normal operation and at least one known steam problem.
- **Interval:** ask for 1 to 5 minutes. Hourly averages can hide short changes.
- **Values:** ask for raw values if possible. Historian compression and interpolation can change the data.
- **Time:** ask for the time zone and daylight saving rules.
- **Format:** CSV or Excel.

## Check the data

- [ ] Open every file and compare it with the tag list.
- [ ] Check units, dates, gaps, and duplicate times.
- [ ] Plot each main tag.
- [ ] List questions and review them with the plant engineer.
- [ ] Keep the original files unchanged, private, and outside Git.

## Done when

- [ ] You have written permission.
- [ ] All required data in section 7 of `PRD.md` is available.
- [ ] The engineer has confirmed each tag and unit.
- [ ] The data includes one known steam problem.

## If you cannot get plant data

Use a public or simulated dataset to test the code. Do not use it to claim savings or accuracy. If no plant will share data, treat that as a serious business risk.
