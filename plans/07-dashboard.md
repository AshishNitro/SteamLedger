# Step 7: Dashboard

**Goal:** Let an engineer find and investigate unusual steam use quickly.
**Needs:** The API from Step 6.
**Result:** A React web app for the full workflow.

## Before you code

- [ ] Draw the main screens on paper or in a design tool.
- [ ] Show them to two or three process engineers.
- [ ] Ask which trends they always check together.
- [ ] Fix the unclear parts.

## Screens

1. **Columns:** list sites and columns.
2. **Import:** upload files and see errors.
3. **Tag mapping:** set the meaning and unit of each tag.
4. **Data quality:** show gaps, bad sensors, and material balance.
5. **Events:** mark shutdowns, grade changes, and calibration.
6. **Deviations:** list unusual periods, with the largest excess steam first.
7. **Investigation:** show trends, evidence, and the conclusion form.

## Tasks

- [ ] Create the React, TypeScript, and Vite project.
- [ ] Generate TypeScript types from the FastAPI OpenAPI schema.
- [ ] Add login.
- [ ] Build the seven screens.
- [ ] Use Apache ECharts for the trends.
- [ ] Use one shared time axis, so all trends zoom together.
- [ ] Draw the expected range behind the actual steam value.
- [ ] Always show product quality beside steam use.
- [ ] Mark events, gaps, and excluded data on the charts.
- [ ] Show units and the plant time zone.
- [ ] Let the engineer record: useful, known, false, or unclear, with a comment.
- [ ] Add the report export.

## Wording rules

- Say "higher than comparable periods", not "wasted".
- Say "associated with", not "caused by".
- Say "estimated value", not "savings".

## Done when

- [ ] An engineer can investigate one deviation without help.
- [ ] Every deviation shows its comparable periods and uncertainty.
- [ ] Missing data never looks like normal operation.
- [ ] The report contains the evidence and method version.
