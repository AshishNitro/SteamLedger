# Step 5: Validation

**Goal:** Decide if the results are accurate and useful enough for a product.
**Needs:** The script from Step 4, and the hidden period and thresholds from Step 3.
**Result:** A short validation report and a clear decision.

## Tasks

### Improve with visible data

- [ ] Test on later periods than those used to build the baseline.
- [ ] Measure the baseline error during normal operation.
- [ ] Check how often normal values fall inside the expected range.
- [ ] Review false alarms and missed known events.
- [ ] Try regression or gradient-boosted trees only if the simple baseline is weak.
- [ ] Keep the complex model only if it is clearly better on later data.

Never split time data randomly. Nearby readings are similar, so a random split makes the results look too good.

### Run the final test

- [ ] Freeze the code, rules, and model.
- [ ] Run the hidden period once.
- [ ] Ask the engineer to review each deviation: useful, already known, false, or unclear.
- [ ] Check normal periods too, to look for missed problems.

### Estimate the value

- [ ] Get the marginal steam cost from the site.
- [ ] Estimate how much excess steam could really be avoided.
- [ ] Adjust for throughput, feed, and quality.
- [ ] Include the implementation cost.
- [ ] Label the result "estimated", not "saved".

## Done when

- [ ] The hidden period has been tested.
- [ ] The engineer has reviewed the results.
- [ ] The value estimate uses real site costs.
- [ ] You have chosen one decision below.

## Decision

- **Build (Step 6):** thresholds pass, the cases are useful, and the value is large enough.
- **Improve (Step 4):** the errors have a clear cause that you can fix.
- **Get better data (Step 2):** an important measurement is missing.
- **Stop:** the results are not useful, or the value is too small.

One column does not prove that the method works everywhere. Test a second column before you make wider claims.
