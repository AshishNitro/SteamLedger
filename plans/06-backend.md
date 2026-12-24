# Step 6: Backend

**Goal:** Turn the tested script into a secure service.
**Needs:** A "Build" decision from Step 5.
**Result:** A FastAPI service and a worker, both running on Azure.

## Tasks

### 1. Data

- [ ] Create the PostgreSQL tables from section 9 of `PRD.md`.
- [ ] Add constraints for units, times, and duplicate readings.
- [ ] Index readings by tag and time.
- [ ] Store original files unchanged in Azure Blob Storage, with a hash.
- [ ] Measure speed with a realistic data volume.

### 2. Login and access

- [ ] Add login with Microsoft Entra ID.
- [ ] Check organization and site access on every request.
- [ ] Test that one customer cannot read another customer's data.

### 3. API

- [ ] Create sites and columns.
- [ ] Upload files and read their import status.
- [ ] Save and confirm tag mappings.
- [ ] Add and edit events.
- [ ] Start an analysis and read its status.
- [ ] Read deviations, trends, and evidence.
- [ ] Save the engineer's conclusion.
- [ ] Export a report.

### 4. Worker

- [ ] Move the Step 4 code into background jobs with Procrastinate.
- [ ] Make jobs safe to repeat without duplicate readings.
- [ ] Save the data, rule, and model versions for each run.
- [ ] Keep old results when the mapping or rules change.
- [ ] Show clear errors for bad files.

### 5. Operations

- [ ] Limit file size and accept only expected file types.
- [ ] Reduce the number of chart points without hiding short peaks.
- [ ] Add logs with a request ID. Do not log process data.
- [ ] Add health checks and failure alerts.
- [ ] Set up database backups and test a restore.
- [ ] Add customer data deletion.
- [ ] Deploy the API and the worker to Azure Container Apps.

## Do not build yet

A live historian connection. File import is enough for the first pilot, and it avoids access to the plant network.

## Done when

- [ ] The service gives the same results as the script.
- [ ] The access tests pass.
- [ ] A repeated import creates no duplicates.
- [ ] Each result can be reproduced from its saved versions.
