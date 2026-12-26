# Requirements, part 2: what is left, what I need, and what to build next

Date: 25 December 2026
Status: Draft for your answers
Belongs to: [PRD.md](PRD.md)

- **Part A** lists what is left, the data I need, and every open question.
- **Part B** lists what large companies ask for now, and the improvements that are worth building.

Every item has a number. You can answer with the number only, for example "Q1 yes, Q2 12 hours".

## 1. Short answer

The prototype is built and tested, but only with simulated steam problems. These five things matter most:

1. **Real data from one column.** Nothing else can show that the method works (section 4).
2. **Interviews with plant people.** We do not know yet if somebody will pay (Q20 to Q27).
3. **Your decisions on the engineering rules** (Q1 to Q12).
4. **Security work before real plant data goes in** (L3 to L9).
5. **A way to prove a saving.** The app finds a case today. It does not follow what the plant did next, or what that saved (I1).

---

# Part A: What is left and what I need

## 2. Status against the PRD steps

| Step | Status | What is missing |
| --- | --- | --- |
| 1. Interviews | No notes in the project | 10 to 15 interviews and one chosen use case |
| 2. Plant data | Open | Written permission and data for one column |
| 3. Reproduce one investigation | Open | One known steam problem and an engineer who knows the column |
| 4. Analysis script | Built, inside the app | A test on the real case from Step 3 |
| 5. Validation | Done on simulated data only | A hidden test period from a real plant |
| 6. Backend | Built, runs in Docker | Company login, cloud hosting, backups, customer deletion, alerts |
| 7. Dashboard | Built | A review by two or three process engineers |
| 8. Pilot | Not started | A plant, a price, and written targets |

The PRD says "Do not start Step 6 until Step 5 passes". We built the app first, so Steps 1 to 5 still carry the business risk.

## 3. Left in the product

"Pilot" means that it must be ready before real plant data goes in.

| No. | What is left | When | Why |
| --- | --- | --- | --- |
| L1 | Run frontend, backend, and worker together and click through the full workflow | First | Both sides are tested separately. They have never run together in a browser. |
| L2 | Accept volume flow (m³/h) with a density | Pilot | The app accepts only mass flow. Many plant flow meters give volume. |
| L3 | User roles, for example viewer, engineer, and approver | Pilot | Today every user with access to the site can change and approve the rules. |
| L4 | Company login (Microsoft Entra ID) | Pilot, if the plant asks | The app has only email and password. |
| L5 | HTTPS and hosting, in the cloud or in the plant network | Pilot | The default setup is safe only on one computer. |
| L6 | Backups, and one tested restore | Pilot | There are none yet. |
| L7 | Delete a column or a customer with all data | Pilot | Today you can delete single files only. |
| L8 | Failure alerts for us | Pilot | The app writes logs, but nobody gets a message. |
| L9 | Independent security test | Pilot | Step 8 asks for a security review. |
| L10 | Admin screen for users | Later | Users are added with a command today. |
| L11 | Bottoms quality, side draws, a second feed, or a second reboiler | Depends on Q5 and Q6 | The app knows one feed, two products, one steam reboiler, and one quality limit per grade. |

### Known limits of the method

- The first 9 days or so have no result, because the app needs earlier periods to compare with.
- A problem that exists from the start becomes part of the normal range. A problem that starts together with a new feed rate can do the same.
- Slow fouling is found late (I4 improves this).
- The app does not detect gaps that the historian filled with straight lines, a meter at full scale, or a false spike longer than one reading.
- A broken steam meter that stays at a small value above zero is not detected (Q1).
- Numeric historian quality codes, such as 192 and 0, are ignored without a note (Q15).

## 4. Data I need

### Must have

The app cannot start an analysis without D1 to D6. Without D7 and D8, the results can be wrong.

| No. | Data | Details |
| --- | --- | --- |
| D1 | Feed, distillate, and bottoms flow | Mass flow, or volume flow with density (L2) |
| D2 | Reboiler steam flow | Say if the meter is corrected for steam pressure and temperature |
| D3 | Column pressure | Say if it is gauge or absolute |
| D4 | Top and bottom temperature | |
| D5 | Distillate purity | With the **sample time**, not only the result time |
| D6 | Specification limit for each product grade | |
| D7 | Shutdowns and grade changes | Start and end time |
| D8 | Tag list | Description, unit, and normal range of each tag |

### Strongly preferred

| No. | Data | What it adds |
| --- | --- | --- |
| D9 | Reflux flow | Shows if excess reflux may be contributing |
| D10 | Feed temperature | Shows a possible preheater problem |
| D11 | Feed composition | Without it, the app makes the expected range 1.3 times wider |
| D12 | Column pressure drop | Shows possible flooding |
| D13 | Steam pressure and temperature, and condensate temperature | Reboiler duty, and signs of a possible trap problem |
| D14 | Maintenance and calibration log | Shows when an exchanger was cleaned or a meter was corrected |
| D15 | Simple process diagram | Shows side draws, heat integration, and where each meter is |

### The most valuable data

| No. | Data | Why |
| --- | --- | --- |
| D16 | **One known steam problem**, with start, end, and the confirmed cause | It is the only real test of the method |
| D17 | A period when the column was known to be clean and normal | Gives a fixed reference for slow fouling |
| D18 | The time that the original investigation took | We need it to show that the app saves time |
| D19 | Steam price in EUR/t, and who approves this number | Without it, the app shows tonnes only |
| D20 | CO2 factor of the site's steam | Needed for I3 |
| D21 | The same data for a second column | One column does not prove that the method works elsewhere |

### How to export it

1. Take 6 to 12 months. Include normal operation and D16.
2. Use one value every 1 to 5 minutes. Hourly averages hide short changes.
3. Export raw values, not interpolated values.
4. Export the quality mark of each value, if the historian has one.
5. Tell me the time zone, and if the times change in summer.
6. Use CSV or Excel, at most 100 MB per file.
7. Replace the plant and tag names if you must. Keep the units and the times.

### Permission, in writing

- [ ] May we use the data for analysis and testing? May we use it in a demo?
- [ ] Where may we store it: on this computer, in a cloud, in which region?
- [ ] How long may we keep it, and how do we delete it?
- [ ] Who owns the results?

### Data that waits for a permission

| No. | Data | Problem |
| --- | --- | --- |
| D22 | Debutanizer data from GitHub | Its README names IOCL, and it has no licence. It is the only real data here with reboiler steam. I do not use it. |
| D23 | NoBOOM data | The data page and the paper name different licences. I do not ship it. |

## 5. Open questions

"Now" is what the app does until you answer.

### Engineering

| No. | Question | Now |
| --- | --- | --- |
| Q1 | Should the app ignore steam flow below about 10 % of the usual flow? | Only a meter that shows zero is excluded |
| Q2 | How long is a laboratory result valid? | 8 hours |
| Q3 | Is a 3 % material balance error right for your flow meters? | Periods above 3 % are rejected |
| Q4 | What is "similar operation"? | Feed ± 10 %, pressure ± 5 %, feed composition ± 4 wt% |
| Q5 | Does the bottoms quality also have a limit? | Only distillate purity decides on-spec |
| Q6 | Does the column have side draws, two feeds, two reboilers, or heat integration with another column? | Not supported |
| Q7 | How long must a stable period be? | 4 to 8 hours |
| Q8 | What change is still stable in 2 hours? | Feed 5 %, pressure 5 %, top temperature 1.5 °C |
| Q9 | How many comparable periods are enough? | 8 |
| Q10 | How long must high steam last before you want to see it? | Two periods in a row, so about 8 to 16 hours |
| Q11 | How much purer than the limit is normal, and when is it a waste? | The app shows purity, but does not calculate the extra steam (I2) |
| Q12 | Who checks and approves the rules for a real column? | Marked "not approved" |

### Historian and laboratory

| No. | Question | Now |
| --- | --- | --- |
| Q13 | Which historian and version does the plant use? | File import only |
| Q14 | If one quality column covers all tags, does "Bad" mean that the whole row is bad? | The whole row is removed |
| Q15 | Does the export use numeric quality codes, such as 192 and 0? | Ignored |
| Q16 | Does the export contain interpolated values? | The app cannot see this |
| Q17 | Does the laboratory system export the sample time? | Required |
| Q18 | How does the plant record feed or crude changes? | Only as a grade change |
| Q19 | Does the plant write numbers as 1.010,5 or 1,010.5? | Detected, but "1.010" alone is read as 1.01 |

### Business

| No. | Question | Why it matters |
| --- | --- | --- |
| Q20 | Who is the first customer: your own plant, another plant, or an engineering company? | Decides data access and the sales path |
| Q21 | Which country comes first? | The energy and carbon laws differ (section 6) |
| Q22 | Which column and product come first, and how much steam does it use? | A small column may not pay for the tool (section 7) |
| Q23 | How often does high steam happen, and what does one case cost? | This is the main hypothesis of the PRD |
| Q24 | Who owns the energy budget? | This person buys |
| Q25 | What does the plant use today: spreadsheets, Seeq, TrendMiner, or advanced process control? | Shows what we must beat |
| Q26 | What proof does the buyer need, and what price is acceptable? | Sets the pilot targets |
| Q27 | Which decisions can an engineer make without a long approval? | A finding without an action saves nothing |

### Security and legal

| No. | Question | Why it matters |
| --- | --- | --- |
| Q28 | Does the plant allow cloud storage, or must the app run in its own network? | Decides L4 and L5 |
| Q29 | Which security documents does the plant ask from a supplier? | A certificate needs a long preparation |
| Q30 | Who may own the product and the code: you, your employer, or a new company? | Settle this before the first customer |
| Q31 | Is "Columnwise" the final name? | It is my working name. Nobody has checked trademarks. |

### Repository

| No. | Question | Now |
| --- | --- | --- |
| Q32 | May I commit the project files to the local branch `prototype`? | Nothing since the first commit is saved in Git |
| Q33 | May I tidy `knowledge-center`: move `distillate-flow.csv` and delete exact copies? | Not touched |

---

# Part B: What large companies ask for, and what to build

## 6. What large companies ask for now

**No buyer told us this.** I took it from laws, surveys, and product launches. Check it in the interviews.

**Read** means that the page or document was opened. **Extract** means that I saw only a search extract, so check the source before you quote it.

| Demand | Evidence | What it means for us |
| --- | --- | --- |
| **Lower cost now** | European plants announced closures of 37 Mt, about 9 % of capacity, since 2022 ([Cefic](https://cefic.org/news/chemical-plant-closures-surge-six-fold-in-europe-since-2022-reaching-37mt-new-report-finds/), read). BCG says that overcapacity and weak demand squeeze margins ([BCG](https://www.bcg.com/assets/2026/executive-perspectives-ai-as-new-performance-divide-chemicals.pdf), read). | Sell money saved in this budget year. Do not sell "AI". |
| **An energy management system, by law** | EU companies above 85 TJ per year need one by 11 October 2027. Above 10 TJ, the first energy audit was due by 11 October 2026. The action plan and its progress go into the annual report ([Mason Hayes & Curran](https://www.mhc.ie/latest/insights/changes-to-energy-audit-and-management-obligations), [DNV](https://www.dnv.com/assurance/Management-Systems/eu-directive-2023-1791-energy-efficiency-iso-50001/), read). | Our baselines and reports can be evidence for this system (I1, I5). |
| **Do what the audit says** | EU plants lose 20 % of their free CO2 allowances if they cannot prove that they carried out the audit recommendations. Exceptions exist, for example a payback above three years. A plant can win the allowances back later with verified proof ([Commission guidance 12](https://climate.ec.europa.eu/document/download/6bdefaa1-2aa8-4306-a4a2-4eb7d751f5ae_en?filename=12_gd12_eneff_conditionality_en.pdf&prefLang=et), read). The Commission proposed new rules in July 2026 ([EU page](https://climate.ec.europa.eu/areas-action/carbon-markets/eu-emissions-trading-system-eu-ets/free-allocation/allocation-industrial-installations_en), read). | Proof that an action was done and worked has a direct money value. |
| **Carbon numbers per product** | India set emission targets for refineries and petrochemicals in January 2026 ([ICAP](https://icapcarbonaction.com/en/news/india-notifies-emission-intensity-targets-nine-sectors-under-carbon-credit-trading-scheme), read). The chemical industry group TfS prepares a rule on the share of measured data in a product footprint. Reporting it is optional for now ([TfS](https://www.tfs-initiative.com/news/press-release-pact-catena-x-and-together-for-sustainability-to-improve-and-harmonize-primary-data-share-and-data-quality-rating-indicators), extract). | Steam per tonne of each grade is measured data. We already calculate it (I3). |
| **Secure suppliers** | The EU security law NIS2 lists chemicals as a sector ([Annex II](https://prighter.com/resources/laws/nis2/articles/annex-ii), extract). It makes these companies check their direct suppliers ([DLA Piper](https://www.dlapiper.com/en-eu/insights/publications/2025/12/nis2-directive-explained-part-3-supply-chain-security), read). Buyers often ask for a SOC 2 security report and a recent penetration test ([Vanta](https://vanta.com/resources/security-reviews-for-startups-how-to-navigate-questionnaires-third-party-audits), extract, sells this service). | L3 to L9 are sales requirements, not only technical work. |
| **Read-only access to plant data** | AVEVA offers a read-only interface that lets AI programs read its PI historian ([AVEVA](https://www.aveva.com/content/dam/aveva/documents/perspectives/brochures/Brochure_AIFramework.pdf), read). The process industry's NOA concept adds a second data path beside the control system ([Beckhoff](https://www.beckhoff.com/en-en/industries/process-industry/namur-open-architecture-noa/), extract). | Our read-only rule fits. Keep it, and say it early in each sales talk. |
| **Tools that people can use** | A survey of process companies says that missing knowledge and skills are a bigger barrier to AI than distrust ([Tech-Clarity](https://tech-clarity.com/ai-for-process-industries/23861), read, paid by a vendor). | A clear answer and simple steps beat a complex model. |
| **From pilot to many plants** | BCG tells chemical companies to move from isolated pilots to scale (same report, read). | Setup of the second column must be much faster than the first (I7, I9). |

The EU rule on sustainability reports (CSRD) now covers fewer companies: only those with more than 1,000 employees and more than EUR 450 million turnover ([Latham & Watkins](https://www.lw.com/en/insights/EU-Sustainability-Omnibus-Published-in-the-Official-Journal), extract). Do not build the sales story on it.

If the plant installs our software itself, the EU Cyber Resilience Act can apply. It applies in full from 11 December 2027. Software that is only used in a browser is not covered by itself ([Travers Smith](https://www.traverssmith.com/knowledge/knowledge-container/the-eu-cyber-resilience-acts-vulnerability-and-incident-reporting-requirements-are-now-live/), read). Ask a lawyer before you choose (Q28).

## 7. How large must a column be?

This is my own calculation. It uses 8,000 hours per year and the **invented** demo price of 34 EUR/t.

| Steam flow | Steam cost per year | A 5 % excess for 60 days costs | CO2 of this excess |
| --- | --- | --- | --- |
| 5 t/h | EUR 1.4 million | 360 t, about EUR 12,000 | about 50 t |
| 20 t/h | EUR 5.4 million | 1,440 t, about EUR 49,000 | about 210 t |
| 50 t/h | EUR 13.6 million | 3,600 t, about EUR 122,000 | about 520 t |

A plant can avoid only a part of this excess. Two conclusions follow:

- **One small column does not pay for an expensive tool.** Look for columns above about 20 t/h, or sell per site with many columns.
- **The law reaches small sites.** About 4 t/h of steam all year already needs about 85 TJ of fuel. So even one small column can put its company above the EU limit. How bought steam counts depends on national rules.

Basis: saturated steam at 10 bar(a), feedwater at 105 °C, boiler efficiency 90 %, natural gas with 56.1 kg CO2/GJ. This gives 2.6 GJ of fuel and 0.15 t of CO2 per tonne of steam.

## 8. Improvements worth building

Size: **S** changes one part of the app, **M** changes several parts, **L** needs a new service or an outside partner.

### First: turn a finding into a proven saving

| No. | Improvement | Why it is valuable | Size |
| --- | --- | --- | --- |
| I1 | **Action and result tracking.** Record the action, owner, and date. Then compare steam before and after, in similar operation. | The app ends at the conclusion today. A buyer pays for a confirmed saving, and an energy audit asks for the same proof. | M |
| I2 | **Cost of extra purity.** Calculate the steam used to make the product purer than its limit. | Purity and limits are already in the app. Reflux is something an engineer can change, so this may be the easiest saving. | M |
| I3 | **CO2 beside tonnes and EUR** | One factor per site. It serves carbon reports with almost no new data. | S |
| I4 | **Slow-fouling check** against a fixed clean period, not only recent periods | Removes the largest known weakness of the method. | M |
| I5 | **Monthly energy report per column:** steam per tonne, baseline, cases, actions, and excluded data | An energy management system needs this record. It also gives managers a reason to open the app each month. | M |

### Next: make it easy to use every week

| No. | Improvement | Why it is valuable | Size |
| --- | --- | --- | --- |
| I6 | **Scheduled read-only import from the historian** | File upload is enough for a pilot. Nobody will upload files every week for years. | L |
| I7 | **Setup templates:** reuse tag names, units, and rules for similar columns | Makes the second column much faster than the first. | M |
| I8 | **Message for a new case,** by email or Teams | Engineers do not open one more tool without a reason. | S |
| I9 | **Site overview:** all columns, ranked by estimated value | Serves the energy manager, who may be the buyer. | M |
| I10 | **Installation in the plant network** | Some plants do not allow a cloud. The app already runs in containers, so this is realistic. | M |
| I11 | **Record of all changes,** and preparation for ISO 27001 or SOC 2 | Helps to pass the supplier check. | L |

### Later: grow

| No. | Improvement | Why it is valuable | Size |
| --- | --- | --- | --- |
| I12 | **AI helper** that suggests tag meanings and drafts report text | Saves setup time. It must never calculate a result, as the PRD says. | M |
| I13 | **Results for the customer's own AI assistant,** through a read-only interface | Customers get such assistants from their historian supplier. Our checked results can be a source for them. | M |
| I14 | **Other steam users:** heat exchangers, dryers, evaporators, and steam traps | A larger saving per site with the same method. | L |

### Do not build now

- **Automatic control of the column.** It needs a safety case, and it breaks our read-only promise. Yokogawa already ran a column with AI for 35 days and reports 40 % less steam. The article does not say what this was compared with ([Chemical Processing](https://www.chemicalprocessing.com/automation/control-systems/article/55368486/how-close-is-the-chemical-industry-to-true-autonomy), read).
- **A general chat about plant data.** The historian and analytics suppliers already offer it.
- **A full digital twin or our own large AI model.** Other startups have far more money for this.

## 9. Competition, updated

| Company | News in 2026 |
| --- | --- |
| Schneider Electric (AVEVA) | Agreed to buy Cognite for USD 3.1 billion ([Cognite](https://www.cognite.com/en/company/newsroom/schneider-electric-announces-agreement-to-acquire-cognite), extract) |
| AspenTech (Emerson) | Showed an AI platform for plant operation ([ARC](https://www.arcweb.com/industry-best-practices/aspentech-optimize-26-signals-broader-industrial-ai-ambition), extract) |
| Seeq | Added AI agents to its analytics product ([Hydrocarbon Processing](https://www.hydrocarbonprocessing.com/news/2026/03/seeq-intelligence-bridging-industrial-ai-and-human-expertise-for-smarter-operational-decisions/), extract) |
| Gigaton | Raised USD 26 million for automatic plant control ([Tech.eu](https://tech.eu/2026/06/03/gigaton-lands-26m-to-scale-autonomous-industrial-control/), extract) |
| Archimetis | Raised USD 11.5 million for refineries and energy producers ([press release](https://www.accessnewswire.com/newsroom/en/industrial-and-manufacturing/archimetis-raises-11.5m-to-transform-industrial-operations-with-ai-pow-1136001), extract) |
| CVector | Raised USD 5 million ([TechCrunch](https://techcrunch.com/2026/01/26/ai-startup-cvector-raises-5m-for-its-industrial-nervous-system), read) |

**Our possible place:** the large suppliers sell platforms, and most of these startups sell AI for the whole plant. We can sell one checked answer: "This column used more steam than in similar operation. Here is the evidence, the cost, and the result of your action." An engineer can repeat the calculation by hand. Only interviews can show if buyers value this.

## 10. Proposed order

1. **You:** answer Q1 to Q4 and Q20 to Q22. Start the interviews and the data request at the same time.
2. **Me:** run the full app once (L1), when you allow it.
3. **Me:** build I3, I2, and I1. They need no plant data to build. They do need it to prove their value.
4. **Both:** load the real data, and reproduce one known case (D16).
5. **Decide:** build, improve, or stop, as Step 5 of the PRD says.
6. **Me:** finish L2 to L9, as far as the plant needs them. Then start a paid pilot.
7. **After the pilot:** I4 to I11, in the order that the plant asks for.

**Stop or change the product** if no plant shares data, or if the interviews show that high steam is rare or cheap.

## 11. What I could not check

- I could not open the official EU law texts. The EU dates come from a law firm and a certification company. Check them for your country, because each state writes its own version.
- No source gives the share of energy that distillation uses in chemical plants today. An older US paper says almost 12 % of all energy used inside US manufacturing plants ([Oak Ridge, 2007](https://www.aceee.org/files/proceedings/2007/data/papers/79_6_167.pdf), read).
- I found no public list of what BASF, Dow, or Shell ask from a software startup. Q29 must close this gap.
- Savings that suppliers publish are their own claims. Do not copy them into a sales document.
