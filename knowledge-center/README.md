# Knowledge center

Sources behind the simulator, the analysis engine, and the tests. Collected on 25 December 2026.

- `notes/`: the theory we use, in our own words.
- `data/`: data that we may keep in Git, with its source and licence.
- `downloads/`: copyrighted or unlicensed files. They stay on this computer, and Git ignores them. Do not share them or ship them with the product.

## Data in `data/`

| File | Real | What it is | Licence | Use |
| --- | --- | --- | --- | --- |
| `tum_continuous_distillation.zip` | Yes, lab scale | 28 experiments, 630 hours, labelled faults. No steam flow. [Zenodo 17628963](https://zenodo.org/records/17628963) | CC BY 4.0. Name the authors. | Import and sensor checks |
| `openmv_distillation_tower.csv` | Yes, industrial | 253 rows over 2.5 years, coded tag names. No tag is named as steam. [OpenMV.net](https://openmv.net/info/distillation-tower) | Usage restrictions: none | Import of sparse data |
| `methanol_water_nrtl.json` | Fitted | Activity model parameters. [CalebBell/thermo](https://github.com/CalebBell/thermo) | MIT | Simulator |
| `methanol_antoine.csv` | Fitted | Vapor pressure of methanol. [NIST WebBook](https://webbook.nist.gov/cgi/cbook.cgi?ID=C67561&Mask=4&Type=ANTOINE&Plot=on) | Cite NIST | Simulator |
| `steam_trap_discharge.csv` | Calculated | Steam loss through a trap that is stuck open to atmosphere. [DOE Steam Tip Sheet #1](https://www.energy.gov/sites/prod/files/2014/05/f16/steam1_traps.pdf) | US government publication, table from the Boiler Efficiency Institute | Size of a simulated trap leak |

## Data added by the project owner

| File | Real | What it is | Licence | Use |
| --- | --- | --- | --- | --- |
| `distillate-flow.csv` | Yes, plant data | Distillate flow of a continuous column, 44,640 values, 1 minute apart, 31 days. No time column and no unit. [OpenMV.net](https://openmv.net/info/distillate-flow) | Usage restrictions: none | Sensor checks |

What `distillate-flow.csv` shows:

- A healthy signal can repeat exactly the same value for a long time. The longest non-zero repeat is 125 minutes. The stuck-sensor default of 180 minutes flags nothing here.
- Zero for 18 hours is no flow, not a stuck sensor.
- The signal reaches exactly 1000 for five minutes in a row. This looks like the top of the meter's scale, so the true flow may be higher. The app does not check for this yet.

## Files in `downloads/`

| File | What it is | Limit |
| --- | --- | --- |
| `halvorsen_skogestad_distillation_theory.pdf` | Distillation Theory, author draft, 2000. [NTNU](https://skoge.folk.ntnu.no/publications/1999/DistillationTheory/original/distillationtheory.pdf) | Copyright of the authors |
| `halvorsen_thesis_2001.pdf` | Minimum energy in distillation. [NTNU](https://skoge.folk.ntnu.no/publications/thesis/2001_halvorsen/ThesisHalvorsen2001-www.pdf) | Copyright of the author |
| `fermeglia_staged_column_design.pdf` | Tray design, flooding, and pressure drop slides. [University of Trieste](https://moodle2.units.it/pluginfile.php/395399/mod_resource/content/1/09_StagedColumnDesign.pdf) | Copyright of the author |
| `methanol_water_vle_table.pdf` | 27 measured equilibrium points at 1 atm. [Cornell](https://duncan.cbe.cornell.edu/Graphs/Chp4graphs/4-19.pdf) | Copyright of Cambridge University Press |
| `doe_steam_tip_sheet_1.pdf` | Steam trap inspection. | US government publication |
| `hssed_all_modes.csv` | **Simulated** three-column process with 25 fault types, some with extra steam. 22,110 rows, 39 variables, no column names. [GitHub](https://github.com/wsbai321/HSSED) | No licence, so all rights are reserved. Read only. Ask the authors before any product use. |
| `debutanizer-model/` | Hourly data from a refinery debutanizer with reboiler steam, feed, and reflux flow. 11,399 rows, 2023 to 2026. [GitHub](https://github.com/LostRunes/debutanizer-model) | **Do not use yet.** The README names IOCL, no licence exists, and the data may be internal company data. Get permission first. |
| `noboom/` | 12 short real fault excerpts and two normal samples from the NoBOOM benchmark: lab columns and a BASF plant. No steam, duty, or quality signal. The full copy is in `D:\ChemData\archive\noboom`. | The data page says CC BY 4.0, the paper says CC BY-SA 4.0. Ask the authors before you ship any of it. |

## Books and models to read online

| Source | Good for | Access |
| --- | --- | --- |
| [Chemical Engineering Separations: A Handbook for Students](https://iastate.pressbooks.pub/chemicalengineeringseparations), Lamm and Jarboe | Open introduction | CC BY-NC 4.0. The licence does not allow commercial use, so do not copy it into the product. |
| [Column A model](https://skoge.folk.ntnu.no/book/matlab_m/cola/cola.html), Skogestad | Dynamic column model with liquid flow | Free to read |
| *Separation Process Engineering*, Wankat | McCabe-Thiele, Fenske, Underwood, Gilliland | Buy or use a library |
| *Perry's Chemical Engineers' Handbook*, section 13 | Reference data and design methods | Buy or use a library |
| *Distillation Design* and *Distillation Operation*, Kister | Flooding and troubleshooting | Buy or use a library |

## Warnings about the real data

- **TUM water runs with frozen sensors.** All temperatures and pressures freeze together, and the data does not label it. Affected runs in scenario A: `operating_point_004/test_anormal_experiment_001`, `operating_point_005/test_anormal_experiment_001`, `operating_point_006/test_anormal_experiment_001`, and `operating_point_006/train_normal_experiment_001`. The last one is frozen for all 12,666 rows, although its name says normal. Our demo uses `operating_point_004/train_normal_experiment_002`, which has no freeze of 3 hours or more.
- **Constant does not always mean stuck.** In the fault-free BASF samples, 162 of 244 sensors stay constant for 1,000 rows or more. The interval is not published.
- **Hidden gaps.** Some NoBOOM batch runs fill gaps with straight lines, up to 565 rows. The app does not detect this yet.

## What is still missing

No public dataset has industrial column data with a named reboiler steam flow. Only a plant can close this gap. See `plans/02-get-plant-data.md`.
