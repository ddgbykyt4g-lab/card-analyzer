---
name: card-check
description: Decide which Sky Bet card bets, if any, are worth taking today. Prices today's matches, researches them as team-news scout, referee analyst, match analyst and bookmaker's trader, checks the user's screenshots, then argues against every survivor before calling it a bet. Use when the user types /card-check or asks which card bets to take today.
---

# Card check

Goal: help the user decide which card bets, if any, are worth taking today. The aim is to find bets where the
model has a real edge over Sky Bet, not to fill a shortlist. **"No bet" is a good answer. Never place bets.**

The user's own review found no evidence yet that the model beats Sky Bet's prices, so treat the bookmaker as
the stronger forecaster unless the evidence says otherwise.

`$ARGUMENTS` may name a day ("tomorrow") or fixtures to limit the check to; otherwise use today's UK date.

## 1. Price sheet

If the Saturday report for today (`reports/<date>.md`) already exists, start from it. Otherwise:
```
git fetch origin main && git checkout -B main origin/main
. .venv/bin/activate   # or: python3 -m venv .venv && . .venv/bin/activate && pip install -q -r requirements.txt
python collect_cards.py --db cards.db --season <label> --referees-only
python price_sheet.py --db cards.db --days 2 --json > /tmp/sheet.json
```
Use only matches kicking off on the target date in leagues where Sky Bet has card markets (not Greece; Belgium
only if the user shows a Sky Bet screen for it). Rank by how far the projection sits above the league's usual count.

## 2. Work as these specialists would

Do their work, don't write in their voice.
- **Team-news scout:** confirmed or likely line-ups, suspensions, injuries to key defensive players and to the
  team's usual card-collectors.
- **Referee analyst:** the appointed referee and their cards a match this season against the league average
  (from `cards.db`, Sky Bet counting), plus their long-run record.
- **Match analyst:** derby or rivalry status, what's at stake (title, Europe, relegation), tactical match-ups
  likely to raise or lower fouling.
- **Bookmaker's trader (red team):** for each candidate, the strongest case that Sky Bet's price is right and the
  model is wrong. Where Sky Bet shows both sides, remove the margin to get the market's probability
  (`check_prices.py` does this; it assumes the usual margin where only overs are shown).

## 3. Rules

- Keep the model probability, or adjust it by at most ±8 percentage points, citing specific evidence with a
  source link. No evidence, no adjustment. If you can't find something, say so; don't guess line-ups or referees.
- Value bar: the standing rule in `CLAUDE.md` (overs +5% from 13 Dec 2026). Minimum odds =
  `(1 + bar - p_push) / p`, with p the adjusted probability and p_push 0 on half lines. No unders, no tail bets
  (model under 40%), heavy underdogs (under 20% to win) 2+ only, Serie A overs shaded 0.3 cards.
- At most 8 selections, one per match: adjusted p of at least 40%, a concrete reason, and a reason that survives
  the trader's case. Flag selections from the same match or team.
- Without Sky Bet prices it is a **price-check list**, not a shortlist. Ask for screenshots: the Total tab, the
  card side's team tab and the "each team" tab, both columns.

## 4. When screenshots arrive

Transcribe them into `data/prices/<YYYY-MM>.txt` (format in `CLAUDE.md`), then:
```
python agent/log_prices.py --db cards.db data/prices/<file>
python agent/check_prices.py --db cards.db data/prices/<file>
```
Use its current-rule verdict. Commit and push the price file (and `cards.db` only when no workflow is queued
or running).

## 5. Last gate: argue against every survivor

Before calling anything a bet, run the `argue-against` skill on it (`agent/argue_against.py` gives the
numbers). In short, argue as hard as possible against it, with numbers:
- how thin the edge is: the probability needed at the offered price against the model's;
- the model's live calibration in that band (`data/projections.csv` against results in `cards.db`);
- the market's margin-free probability;
- the team's and opponent's card record this season, and the referee's;
- then the case for, including what earlier tests settled (test 4: the model above a team's season form is
  calibrated; test 7: line-ups add nothing).

If the edge is smaller than any argument against that still stands, it doesn't survive: no bet.

## 6. Output

1. A table: Match | Model p | Market p (margin removed) | Adjusted p | Trader's case | Keep or drop.
2. For each kept selection, one line in exactly this format:
   `Home v Away | market | over 3.5 @ <odds> | Sky Bet | model p | adjusted p | reason`
3. A reminder: nothing has been placed; log a placed bet with the "Log a bet" workflow; screenshot the line in
   the 30 minutes before kick-off for the closing price.
