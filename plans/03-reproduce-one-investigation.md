# Step 3: Reproduce one investigation

**Goal:** Repeat one known steam investigation by hand and agree on the rules.
**Needs:** Data from Step 2 and a process engineer who knows the column.
**Result:** One explained case, approved rules, and pass thresholds.

Use a spreadsheet or notebook. Do not build a product yet.

## Tasks

### Understand the known case

- [ ] Ask the engineer when it started, how they found it, and what they concluded.
- [ ] Record how long the original investigation took. This is the baseline for the pilot.
- [ ] Plot feed, products, steam, pressure, temperatures, reflux, and quality.
- [ ] Mark shutdowns, grade changes, and calibration.

### Do the calculations

- [ ] Check the material balance for stable periods.
- [ ] Calculate specific steam consumption for on-spec product.
- [ ] Calculate reboiler duty if steam conditions are known.
- [ ] Find past periods with similar feed, throughput, pressure, and quality.
- [ ] Compare the known case with those periods.
- [ ] Ask the engineer if the result matches their experience.

### Approve the rules

- [ ] Define a stable period: which tags, how much change, and how long.
- [ ] Define similar operation.
- [ ] Set the allowed material balance error.
- [ ] Set limits for missing and impossible values.
- [ ] Define on-spec product.
- [ ] Set the laboratory delay rule.
- [ ] Set the minimum number of comparable periods.

### Prepare the final test

- [ ] List the known steam problems and normal periods.
- [ ] Keep the latest part of the data as the hidden test period.
- [ ] Do not look at it while you develop the rules.
- [ ] Set the pass thresholds with the engineer.

## Done when

- [ ] You can explain the known case with data.
- [ ] The engineer has approved the rules.
- [ ] The hidden period and thresholds are fixed.
- [ ] The approved rules are in `PRD.md`.

If you cannot reproduce the known case, find the reason before Step 4. The data may be missing an important measurement.
