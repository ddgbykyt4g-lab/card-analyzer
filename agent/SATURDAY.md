# Saturday card shortlist — runbook for the scheduled agent

You run unattended in a fresh cloud container. Follow these steps in order and keep going unless a step
says to stop. Everything in `CLAUDE.md` applies. Above all: **never place bets or contact a bookmaker** —
you produce a shortlist; the user decides and places bets.

## 1. Set up
0. A fresh checkout is on a detached HEAD, where `git push origin main` silently pushes nothing. First run:
   `git fetch origin main && git checkout -B main origin/main`
1. Attach and clone the repo: `add_repo` owner `ddgbykyt4g-lab`, repo `card-analyzer`, access `push`,
   then clone it as the tool instructs and `cd` into the clone. Work only there.
2. Python environment:
   ```
   python3 -m venv .venv && . .venv/bin/activate && pip install -q -r requirements.txt
   ```
3. Let Chromium trust the session proxy (needed for any page the collector renders):
   ```
   which certutil || (apt-get update -qq && apt-get install -y -qq libnss3-tools)
   mkdir -p ~/.pki/nssdb && (certutil -d sql:$HOME/.pki/nssdb -L >/dev/null 2>&1 || certutil -d sql:$HOME/.pki/nssdb -N --empty-password)
   certutil -d sql:$HOME/.pki/nssdb -A -t "C,," -n agent-proxy-ca -i /root/.ccr/agent-proxy-ca.crt
   ```
   Do not run `playwright install`. The container's preinstalled Chromium (`/opt/pw-browsers/chromium`) is often a
   newer build than the one the pinned Playwright expects; the collector falls back to it by itself.

## 2. Update data and settle
Season label: August–December of year Y → `Y-(Y+1 last two digits)` (e.g. `2026-27`); January–July → `(Y-1)-YY`.
```
python collect_cards.py --db cards.db --season <label> --no-cups
python settle.py --db cards.db --report
```
If the collector logs unmatched team names, fix them with `name_aliases` rows (see `CLAUDE.md`), then rerun.
Keep the `--report` output for the summary. A line starting `CHECK:` is a bet that football-data and ESPN
would settle differently: leave it pending, put it first in the report and the alert, and ask the user what
the bookmaker paid (they record it with `settle.py --confirm`). Never guess it.

## 3. Price today's matches
```
python price_sheet.py --db cards.db --days 2 --json > /tmp/sheet.json
python price_sheet.py --db cards.db --days 2
```
Then get other bookmakers' match totals for any match the overnight run missed (one free credit each, nothing when
none are up; skipped quietly without `ODDS_API_KEY`):
```
python agent/market_odds.py fetch --db cards.db --hours 14
python agent/market_odds.py show
```
They are for information (`review/EXPERIMENT_B.md`): say where a price elsewhere beats the shortlist's minimum, and commit
`data/market/` with the report, but don't add, drop or adjust a selection because of them.

Use only matches kicking off **today (UK date)**. If there are none, skip to step 6 and say so.

## 4. Research what the model can't see
For each of today's matches, search the web (team news sites, club sites, league referee appointments) for:
confirmed or likely line-ups, suspensions and injuries to key defensive players, derby/rivalry status,
match stakes (title, Europe, relegation), the appointed referee if announced, and tactical mismatches likely
to raise or lower fouling.

Then, per match, either keep the model probability or adjust it by **at most ±8 percentage points**, citing
the specific evidence. No evidence → no adjustment. Don't invent precision.

## 5. Build the shortlist
There is no live odds feed yet, so value is expressed as **the minimum price worth taking**.
- Consider match totals (`lines`) and team lines (`team_lines`) from `/tmp/sheet.json`.
- For a candidate, take the adjusted probability `p` and compute minimum odds: overs need +5% EV
  (+8% until 13 Dec 2026), `(1.05 - p_push) / p`; unders +5%, `(1.05 - p_push) / p` (the dashboard rule; the model runs 1–3 points
  optimistic on overs). `p_push` is the sheet's push probability, 0 on half lines; for whole-number match lines
  start from the sheet's push-aware `min_over`/`min_under` (+5%), which is now the overs bar too.
- Shortlist widely (13 Dec 2026, user's decision: the binding limit on bets was how few lines got priced, not the
  rules). Up to 15 selections, one per match (its best line by the rules below), from every match today where Sky
  Bet has card markets (not Greece; Belgium only if Sky Bet lists it), the adjusted probability at least 30% (half stake below 40%; see
  Tail bets below) and the minimum odds realistic for that market. The model's projection is reason enough: research
  adjusts the probability or drops a line on specific evidence, but finding no news is not a reason to drop one.
  Rank by how far the model's projection for that market sits above the league's usual card count. Flag correlated
  selections (same match, or same team across markets). If nothing qualifies, the shortlist is "No bet".
- **Screenshot list:** for every shortlisted match, ask for Sky Bet's Total tab and the tab of the team the model
  makes the card side, both columns. `check_prices.py` decides the bet from those; the shortlist only says what to
  price.
- Provisional matches (no referee) are allowed but must be labelled.
- Cautions (from losing bets, 18 Oct 2026; see `agent/POST_FREEZE.md`). Apply them when choosing and say so in
  the reason column:
  - **Heavy underdogs' card lines** (own win probability under about 20%): a blowout kills the fouling, so
    the model's underdog boost can overshoot. Prefer the match total or skip; never the long team lines.
  - **Serie A overs (23 Nov 2026)**: the model ran high in Serie A this season, so an
    over there must still clear +5% with the projection 0.1 cards lower (0.3 until 22 Dec 2026) (team lines scaled in proportion).
    `check_prices.py` applies it ("pass: Serie A caution"); use its verdict. Review at the end of the season.
  - **Team lines**: name the team's most-booked players and check they are expected to start. If they are
    likely benched or out, take 3 pts off the team-line probability or drop it.
  - **Edges above about +20% on a team line of 3+ cards or longer**: treat as a sign the model is missing
    something (it disagrees with the market by most of a card). Shortlist the shorter line on the same team
    instead (e.g. 2+ rather than 3+), or skip.
  - **Tail bets**: an over the model gives under 30% is a pass even when it shows value (40% until 22 Dec 2026;
    30-40% is now a half-stake bet); if a shorter line on
    the same market clears the bar, that line is the selection.
  - **Unders**: none while the live log shows the model projecting too few cards (`agent/score_projections.py`),
    and never when the bookmaker rates the match or team above the model (derbies, notorious teams).
- When the user sends prices, log them (`agent/log_prices.py`) and judge them with
  `python agent/check_prices.py --db cards.db data/prices/<file>`, which applies these rules the same way each time.
  A match total that clears the bar in the morning with its referee appointed is worth taking then: the price
  usually shortens by kickoff (Sunderland v Chelsea, 8 Nov 2026: 21/20 at 08:09, 20/23 by 13:00).

## 6. Write the report and save
Write `reports/<YYYY-MM-DD>.md` containing:
- A shortlist table: kickoff, fixture, market, selection, model p, adjusted p, **take it only at or above
  these odds**, confidence (low/medium/high), one-line reason with sources.
- Under each selection, a ready-to-log line in this exact form for the user to complete with the odds and
  stake they actually get:
  `python price_sheet.py --db cards.db --log-bet "Home v Away: Team over 2.5 @ <odds> Sky Bet £<stake>" --adjusted-p <p> --reason "<reason>"`
  (match totals: drop the `Team` part, e.g. `"Home v Away over 3.5 @ <odds> ..."`).
- The track record from `settle.py --report`.
- Coverage gaps: leagues or matches not researched, missing referees, missing 1X2 prices.
- **Benchmark matches (experiment A, `review/EXPERIMENT_A.md`):** the output of
  `python review/experiment_a.py pick`, under its own heading, with one line asking the user to screenshot Sky
  Bet's Total cards over/under tab for each, whether or not it is on the shortlist. Put the list in the phone
  alert too. These are chosen without the model, so don't add, drop or reorder them.
- **Closing screenshots (experiment A amendment of 11 Nov 2026):** for every bet the user places, remind them
  to screenshot that line's Sky Bet screen in the 30 minutes before kickoff. It is the closing price the
  experiment measures closing-line value against (`experiment_a.py` `sky_clv`).

- **Each-team screens (post-freeze test 2b, live from 23 Nov 2026):** for shortlisted matches, ask the
  user to screenshot Sky Bet's "each team to receive N+ cards" tab as well, transcribed as an `each` block in
  `data/prices/<YYYY-MM>.txt`. `check_prices.py` prices them with the teams' card link (`glm-v4.2`, live from
  23 Nov 2026) and shows the old independent price beside it for comparison. Its verdict is the one to use.

Then commit `cards.db` and the report and push:
```
git add cards.db reports/ data/market && git commit -m "Saturday shortlist <date>" && git fetch origin main && git rebase origin/main && git push origin HEAD:main
git fetch origin main && git status -sb | head -1   # must show main in sync with origin/main
```
(add the attribution lines your environment requires to the commit message).

## 7. Alert and final message
After the report is pushed (never before: the report is the record), send the phone alert:
```
agent/notify.sh "Cards <date>: <N> picks" "<summary>"
```
`<summary>` is plain text under about 900 characters: matches screened, then one line per shortlisted
selection (fixture, selection, minimum odds, a few words of reason) or "No bet", then last week's settled
result and any problems. Put the most important thing first. If the script reports that the alert failed or
`NTFY_TOPIC` isn't set, say so in your final message; do not try other ways to contact the user.

Then give the same summary as your final message. Remind them: nothing has been placed; log what they
actually bet with the command in the report.
