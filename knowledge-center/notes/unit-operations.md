# Unit operations used in the simulator

Methods are standard. See the reading list in `../README.md`. Symbols: x liquid and y vapor mole fraction of methanol, F feed, D distillate, B bottoms, R reflux ratio (reflux / distillate).

## Vapor-liquid equilibrium

Methanol and water do not form an ideal mixture, so use an activity coefficient:

    y P = x g1 P1sat(T)          (1 - y) P = (1 - x) g2 P2sat(T)

NRTL gives g1 and g2, with tau_ij = b_ij / T and G_ij = exp(-alpha tau_ij):

    ln g1 = (1-x)^2 [ tau21 (G21 / (x + (1-x) G21))^2 + tau12 G12 / ((1-x) + x G12)^2 ]
    ln g2 = x^2     [ tau12 (G12 / ((1-x) + x G12))^2 + tau21 G21 / (x + (1-x) G21)^2 ]

**Checked on 25 December 2026** against 27 measured points at 1 atm (Gmehling and Onken, 1977):

| Parameters | Mean error in T | Largest | Mean error in y | Largest |
| --- | --- | --- | --- | --- |
| As published | 0.20 °C | 0.55 °C | 0.004 | 0.017 |
| Indices swapped by mistake | 0.98 °C | 1.82 °C | 0.018 | 0.039 |

A test must fail when the indices are swapped.

## Balances

    F = D + B                    F z = D xD + B xB

Plants measure mass, and equilibrium uses moles. Convert with 32.04 and 18.02 g/mol.

## Minimum stages, minimum reflux, actual reflux

- Fenske: `Nmin = ln[ (xD/(1-xD)) ((1-xB)/xB) ] / ln(alpha_mean)`. This is the limit at total reflux.
- Pinch: `Rmin = (xD - y') / (y' - x')`, where the feed line meets the equilibrium curve. Also check for a tangent pinch above the feed, because the mixture is not ideal.
- Gilliland, in Eduljee's form: `(N - Nmin)/(N + 1) = 0.75 [1 - X^0.5668]` with `X = (R - Rmin)/(R + 1)`. The tray count is fixed in a real column, so solve it for R.
- Rule of thumb from Halvorsen and Skogestad: about twice the minimum stages.

## Heat balance

    Q_reboiler = Q_condenser + D hD + B hB - F hF + Q_loss
    steam = Q_reboiler / (h_steam - h_condensate)

Specific steam goes up when reflux goes up, when the feed gets colder, when the feed has less methanol, and when the product must be purer. It also goes up at low feed, because heat loss and minimum vapor load do not shrink with the feed.

## Flooding and weeping

Souders and Brown limit, with Fair's capacity factor C and surface tension s in mN/m:

    u_flood = C (s / 20)^0.2 sqrt( (rho_L - rho_V) / rho_V )
    F_LV = (L / V) sqrt( rho_V / rho_L )        L and V as mass flows

- Near flooding, liquid collects on the trays. Pressure drop rises fast and tray efficiency falls.
- At low vapor flow, liquid drops through the holes. This is weeping, and efficiency falls too.
