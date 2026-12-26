# Steam problems and their signs

The app says "associated with", never "caused by". An engineer confirms the cause.

| Problem | Steam | Reflux ratio | Feed temperature | Condensate temperature | Pressure drop | Purity |
| --- | --- | --- | --- | --- | --- | --- |
| Too much reflux | Up | **Up** | Same | Same | Slightly up | Up |
| Leaking steam trap | Up | Same | Same | **Up** | Same | Same |
| Fouled feed preheater | Up slowly | Same | **Down** | Same | Slightly up | Same |
| Flooding | Up | Often up | Same | Same | **Up fast** | **Down** |

Basis:

- Flooding signs come from the [Emerson white paper](https://s1-live.emerson.com/documents/automation/white-paper-distillation-column-flooding-diagnostic-dp-transmitter-rosemount-en-87404.pdf) and the Trieste slides.
- The other rows follow from the heat balance in `unit-operations.md`. No public plant data confirms them yet. Ask an engineer in Step 3.

## Real situations that can look like a steam problem

- Lower feed, wetter feed, higher purity, or lower feed temperature
- A flow meter that drifts, sticks, or loses signal
- A shutdown, a start-up, or a grade change
- A laboratory sample that belongs to an earlier period
- The repeated hour when daylight saving ends

## Real case: feed preheater on an aromatics column

Alfa Laval reports this case for PTT Global Chemical. It is the supplier's own account, not an independent audit. [Case story](https://www.alfalaval.com/globalassets/documents/products/heat-transfer/plate-heat-exchangers/welded-plate-and-block-heat-exchangers/compabloc-cuts-steam-consumption-in-aromatics-plant-_case-story_en.pdf)

| | Old exchanger | New exchanger |
| --- | --- | --- |
| Feed after the preheater | 118 °C | 128 °C |
| Steam, kg per kg feed | 0.105 | 0.093 |

- We confirmed the steam figures at the source. The temperatures come from the project owner's notes.
- The supplier says about 10 % less steam. The two figures give 11.4 %. Seen the other way, poor preheating costs 12.9 % more steam.
- Heat balance check: 10 °C x 2.5 kJ/(kg K) / 2,100 kJ/kg = 0.012 kg/kg, equal to the reported difference. The heat capacity is our assumption for aromatics.
- The case does not show how much came from fouling alone.

## Size of a trap leak

A 3/8 inch orifice that is stuck open at 100 psig loses about 475 lb/h, or 215 kg/h, to atmosphere. Compare that with the total steam flow before you call a leak large. In systems without maintenance for 3 to 5 years, 15 to 30 % of traps may have failed, according to the same DOE tip sheet.
