---
name: argue-against
description: Try to veto a card bet before it is placed (price gone, new facts, bad data, firm calibration), with numbers, and give a bet or no-bet verdict. Use when the user types /argue-against, asks to argue against a selection or to red-team a bet, or as the last gate of /card-check for any line that passes check_prices.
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
It marks a `VETO` where the numbers alone earn one.

## 2. What can veto the bet

`check_prices.py` has already judged the price, so a line it rates BET **is a bet unless one of these applies**:
1. **The price has gone:** at the odds on offer now the cushion is below 0.
2. **New facts the projection didn't have**, each with a source: a different referee from the one priced, the
   team's usual card-collectors out (team lines), a match moved or its context changed. Adjust the probability by
   at most 8 points; it is a veto only if the adjusted probability misses the bar.
3. **Bad data:** wrong fixture, line or transcription, recent results missing, the projection out of date.
   (No appointed referee is not a veto: say the price is provisional.)
4. **Firm calibration:** the script prints `VETO` (100+ lines, 2+ standard errors low, misses the bar corrected).

These are **not** vetoes, alone or added together, because the model or the bar already counts them:
- a thin cushion (the +5% bar is the safety margin);
- the gap to Sky Bet's price (every value line has one: until 22 Dec 2026 this skill demanded a cushion bigger
  than the gap, which no line can ever meet, and it turned down Hamburg 3+ at 5/4, a winner);
- team or opponent form this season (test 4: the model above a team's form is calibrated);
- the referee's figures this season (already in the projection), line-ups in general (test 7);
- calibration that is off by less than the veto needs.

## 3. Argue it

Look for each veto as hard as possible: check the referee, team news and prices again rather than assuming. Then
give the strongest remaining points against and for, with numbers, so the user knows the risk they're taking.

## 4. Verdict

Say plainly: **Bet** (the minimum odds, the format line
`Home v Away | market | over 2.5 @ <odds> | Sky Bet | model p | adjusted p | reason`, and the reminder to
screenshot the line in the 30 minutes before kick-off) or **No bet**, naming the veto and its evidence. If no
veto applies the verdict is Bet; don't invent another reason. Nothing has been placed; a placed bet is logged
with the "Log a bet" workflow.
