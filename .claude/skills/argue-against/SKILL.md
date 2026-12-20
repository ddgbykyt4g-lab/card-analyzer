---
name: argue-against
description: Argue as hard as possible against a card bet before it is placed, with numbers, and give a bet or no-bet verdict. Use when the user types /argue-against, asks to argue against a selection or to red-team a bet, or as the last gate of /card-check for any line that passes check_prices.
---

# Argue against

The user's standing instruction: argue as hard as possible against the selection; **if it survives, it should
be bet; if it doesn't, don't.** Never place bets.

`$ARGUMENTS` names the selection, e.g. `Elversberg v Hamburg: Hamburg 3+ at 5/4`. With no argument, take every
line `check_prices.py` currently rates BET.

## 1. Get the numbers

1. The line's model and market probability from `check_prices.py` (log fresh screenshots first if there are any):
   ```
   python agent/check_prices.py --db cards.db data/prices/<YYYY-MM>.txt
   ```
   Model p is the `model` column; market p is the `Sky` column (margin removed; `*` means only overs were shown
   and the usual margin was assumed: say so).
2. The rest from the database (read-only):
   ```
   python agent/argue_against.py --db cards.db "Home v Away" <total|home|away> <line> <decimal odds> \
       --model-p <p> --market-p <p>
   ```
   A team's "N+ cards" is line N-0.5 (3+ = 2.5). Use the database's team names, as `check_prices.py` prints them.

It prints the cushion (model p minus the p the odds need at the +5% bar), the model's live calibration on lines
it priced near the same probability, the market gap, the team's and its opponent's opponents' record this season
(totals: both teams' match totals), and the referee's cards a match this season and long-run against the league.

## 2. The case against

Put each argument with its number, strongest first:
- **How thin the edge is:** the cushion in probability points. Under 2 points, almost any doubt sinks it.
- **Calibration:** if the model has run high in this band, the shifted probability and whether it still clears
  the bar. Give the ± so the user sees how firm it is.
- **The market:** the user treats Sky Bet as the stronger forecaster until shown otherwise. How far the model
  sits above it, with no news to explain the gap.
- **Form:** the team's rate of clearing this line this season, and what its opponents allow.
- **Referee:** this season against long-run and league; a small season sample is weak evidence.
- Anything from research: line-ups, suspensions, stakes, derbies, heavy-underdog risk (under 20% to win),
  the Serie A caution, edges above 20% on 3+ team lines.

## 3. The case for

Then the strongest case for, including what earlier tests settled (`agent/POST_FREEZE.md`): test 4, the model
above a team's season form is calibrated (2.56 projected, 2.58 actual on 800 team-matches), so form alone
doesn't sink a line; test 7, line-ups add nothing. Cross out any argument against that these answer.

## 4. Verdict

It survives only if the cushion is bigger than every argument against that still stands. Say plainly:
**Bet** (give the minimum odds, the format line
`Home v Away | market | over 2.5 @ <odds> | Sky Bet | model p | adjusted p | reason`, and the reminder to
screenshot the line in the 30 minutes before kick-off) or **No bet**, with the one or two arguments that
decided it. Nothing has been placed; a placed bet is logged with the "Log a bet" workflow.
