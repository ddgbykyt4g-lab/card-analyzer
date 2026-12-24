# Card-market value betting analyzer

EPL, La Liga, Serie A, Bundesliga, Ligue 1, Scottish Premiership, Greek Super League and Belgian Pro League
yellow/red card markets (league codes EPL, LALIGA, SERIEA, BUNDES, LIGUE1, SPL, GREEK, BELG; Greece and Belgium
from 29 Nov 2026, `review/TIER1.md`; Sky Bet has no Greek card markets as of 6 Dec 2026, so Greece is model-only). SQLite DB: `cards.db`, schema in `card_value_schema.sql`.

## Pipeline (run in order)
1. Collect data:
   `python collect_cards.py --db cards.db --season 2026-27 --ref-url <appointments page>`
   - First run only: add `--init-schema card_value_schema.sql`
   - Loads the 2 previous seasons too (`--history N`) for lookback averages
   - Loads ESPN league fixtures for the next 10 days (`--days N`), with ESPN's bookmaker 1X2 line as
     model context until football-data publishes its market average. Fixtures are matched on ESPN's
     event id (`external_id` 'espn-fx:<id>', 'espn:<id>' once referee-checked), so a moved fixture
     updates its row
   - Loads appointed referees for upcoming fixtures every run from each league's own feed (ESPN lists
     officials only after the match): Premier League API, Scottish FA appointments API, DFB data centre
     referee schedule, Lega Serie A API, Ligue 1 API, LaLiga API, and for Greece the Hellenic FA's epo.gr (Belgium has
     no feed: its matches use the league-average referee). Usually published days ahead; La Liga's
     the day before each match (by 16:00 Madrid). Until then a match uses the league-average referee. The LaLiga API's
     public key is read from laliga.com's page every run (`laliga_key`): a hard-coded one expired on 22 Dec 2026
   - Add `--headed` if an appointments page shows a bot challenge
   - Splits red cards into second yellows and straight reds from ESPN match events; `yellows_1h`/`reds_1h`
     mark checked teams. football-data counts a two-yellow dismissal as one red, and its yellow count holds
     neither of that player's yellows (England to 2025-26), the first only, or both (the four continental
     leagues; England from 2026-27). `two_yellow_split` picks whichever matches ESPN's yellow events, so
     stored yellows always include the first yellow once. `--resplit` (with `--history N`) redoes every split
   - Writes ESPN's player-card counts for matches finished in the last 14 days to `data/espn_cards.csv`
     (keyed on ESPN's event id; staff cards counted apart). football-data is the model's card source, but
     where its count for a match in that file differs from ESPN's, ESPN's is stored (`apply_espn_counts`, every
     run after football-data reloads): not for a difference its two-yellow counting explains, nor while a staked
     bet on the match is pending (that stays a `CHECK` until confirmed)
   - Settles pending bets automatically at the end of every run, voiding bets on matches not played
     within 3 days of the original kickoff date (`python settle.py --db cards.db` to run it alone)
2. Find value:
   `python value_finder.py --db cards.db --json`
   - Add `--dry-run` to evaluate without writing to `value_bets`
3. Price sheet for the next 7 days: `python price_sheet.py --db cards.db` (`--json` available)

## Two card sources
football-data and ESPN disagree on about 3% of team card counts, and either can be wrong (football-data had
the wrong yellows for all four Premier League matches of 7 Nov 2026, which settled a winning bet as lost).
On 7 Nov 2026 football-data's card columns slid one match down in 18 matches across five leagues (fouls were
right); ESPN was right in all 18, so from 2026-11-11 the database takes ESPN's count where the two differ.
- `settle.py` checks every bet with a stake against `data/espn_cards.csv`: same result from both sources,
  it settles; different results, the bet stays pending and is listed as `CHECK` until the user says what the
  bookmaker paid (`python settle.py --db cards.db --confirm BET_ID won|lost|push|void`); only ESPN has the
  match yet (football-data lags a day or two), it settles on ESPN's count and is listed later if
  football-data differs. Paper bets settle on football-data alone. A confirmed bet is never touched again.
- `agent/health.py` reports those bets, and any league where the sources differ in 4 or more matches from
  the last 10 days (one or two is normal). The daily workflow sends a "Bet needs checking" phone alert.
- `python agent/espn_match.py "Home v Away" [--lineups]`: ESPN's line-ups and running player-card count
  (a booked manager is listed apart: it doesn't count for Sky Bet). Read-only, for checking a bet by hand.

## Saturday agent
- A scheduled routine runs `agent/SATURDAY.md` each Saturday morning: updates data, settles bets,
  prices the day's matches, researches team news and writes `reports/<date>.md` with a shortlist of
  minimum acceptable odds (up to 15, one per match, from 13 Dec 2026) and the Sky Bet tabs to screenshot. It never places bets.
  It then sends a phone alert with `agent/notify.sh` (ntfy.sh; private topic in the `NTFY_TOPIC`
  environment variable, never written to files).

- `/card-check` (`.claude/skills/card-check/SKILL.md`): the user's daily "which card bets, if any" prompt as a skill:
  price sheet, specialist research, screenshot check, then an argue-against gate before anything is called a bet.
- `/argue-against` (`.claude/skills/argue-against/SKILL.md`, numbers from `agent/argue_against.py`, read-only): tries
  to veto a line `check_prices.py` rates BET: price gone, new sourced facts, bad data, or calibration firmly off (100+
  lines, 2+ standard errors). No veto means bet (user's rule: if it survives, bet it). Redesigned 22 Dec 2026: the
  first version needed a cushion bigger than the gap to Sky Bet's price, which no line can meet.

## Free Saturday run (GitHub Actions)
- `.github/workflows/saturday.yml` runs once per weekend without Claude, first of four attempts (Fri 22:47, Sat 01:17,
  03:17, 05:17 UTC; GitHub started scheduled runs 6-8 hours late in Nov 2026). A `due` job outside the `cards-db`
  group skips attempts once `data/last_run/saturday` holds that Saturday's date; a Friday run is for the next day:
  collector, settle, price sheet saved to `reports/<date>-prices.md`, push, then a phone alert built by
  `agent/free_summary.py` (every match's lowest odds worth taking). No team-news research. Needs the `NTFY_TOPIC` repo secret;
  run it by hand from the Actions tab (`workflow_dispatch`). It also writes the phone dashboard
  `reports/latest.md` (`agent/dashboard.py`).
- `.github/workflows/log-bet.yml`: logs a bet from the GitHub app (inputs: bet, placed, adjusted_p,
  reason), loading appointed referees first (`collect_cards.py --referees-only`) so the bet is priced with them, refreshes `reports/latest.md`, pushes and confirms by phone alert.
  The bet is first committed to `data/bet_queue/` by a job outside the lock, then logged by one inside it
  (`agent/bet_queue.py`): GitHub cancels a waiting run when a newer one arrives, and the newer run logs both.
  With no placed time, the time it was queued is used. Both workflows share the
  `cards-db` concurrency group so they never push `cards.db` at the same time.
  A queued run in that group replaces a waiting one, so the daily and Saturday runs also log any queued bets.
  Sessions (Claude) are outside the group: a `cards.db` pushed from a session while a workflow runs makes that
  workflow's push fail (binary conflict) and its data is lost. From a session, log bets with the "Log a bet"
  workflow (`actions_run_trigger`), not by pushing `cards.db`; push `cards.db` directly only after checking no
  workflow is queued or running.
- Backup scheduled tasks in the Claude session (07:13 UK Sun-Fri, 06:31 UK Sat) start `projections.yml` /
  `saturday.yml` by `workflow_dispatch` if `data/last_run/<name>` isn't today's date and no run is queued or
  running (GitHub's scheduler ran 10-16 hours late in Nov 2026). Manual runs skip the `due` guard.

- `.github/workflows/projections.yml` (Sunday-Friday, first of three attempts at 02:47, 04:47, 07:47 UTC, guarded by
  `data/last_run/projections` the same way) and the Saturday run append the model's
  pre-kickoff projection for every match in the next 2 days to `data/projections.csv` (`agent/log_projections.py`:
  model version, card weights, expected cards, pmf 0-20). It pushes that file, `reports/latest.md` and `cards.db` (every day since 24 Dec 2026, so later bets price on current results). Score it with
  `python agent/score_projections.py cards.db data/projections.csv` (latest projection before kickoff per match).

- `agent/health.py` checks the data after each Saturday collect (results missing for recent matches,
  source errors in the collector log, bets stuck pending, matches about to kick off with no referee: 48 hours ahead, La Liga 18). Any problem changes the phone alert title to
  "DATA PROBLEM, check first" and puts a warning at the top of `reports/latest.md`.

- Referees: football-data gives them for EPL only; SPL and the other four leagues get them from ESPN match
  summaries (available from about April 2022, `ESPN_FIRST_MONTH`). The 2022-26 gap was backfilled once
  with `agent/backfill_referees.py` (CSV kept on the `referee-backfill` branch); out-of-sample it improved
  every untuned season (all-league RMSE 2.221 -> 2.206). Bets priced after this carry model `glm-v3`; with fouls, `glm-v4`; with the each-team link, `glm-v4.2`.
  `glm-v4.1` (from 2026-11-10) is the same model on corrected card data: two-yellow dismissals had been stored
  2 cards too high outside England (and in England from 2026-27), about 6% of matches. Existing rows are only
  corrected by a one-off `collect_cards.py --history 5 --resplit`; the normal collector keeps rows it has split.

## Tests
- `scripts/check.sh` (about 2 s): `ruff check .` (syntax errors and pyflakes, `ruff.toml`) then `pytest tests` (bet parsing,
  odds/push maths, settlement, void rules, the two card sources, price-check verdicts). Same gates as the GitHub
  workflow `tests.yml`, which runs on every push that touches Python. Add a test with any change to parsing, pricing or
  settlement. Needs only `requirements-test.txt` (no Playwright: `collect_cards.py` imports it inside `run()`, and
  `tests/test_repo_health.py` keeps it that way). `pytest.ini` turns an unclosed file into an error.

## Model
- **Model freeze lifted 22 Nov 2026** (it ran from 2026-10-06): glm-v4 judged on 283 scored matches, live
  log-loss equal to the backtest's. Candidate changes run in order from `agent/POST_FREEZE.md`, each walk-forward
  on 2024-27 against the current model; keep one only at +0.004 log-loss a match or better, logged alongside
  the live model until a confirmation read. Results are recorded there.
- **Each-team link (post-freeze test 2b; live from 23 Nov 2026 as `glm-v4.2`, user's decision):** home and away
  cards move together (residual correlation about +0.17). `glm_model.team_link` estimates each league's link (rho)
  at fit time; `each_team_over` / `each_team_under` price "each team N+" with a common-shock bivariate Poisson
  (each team still Poisson(mu)). Used by `--log-bet` and `check_prices.py` for each-team lines (which also shows
  the old independent price as `indep`); match totals and single-team lines are unchanged. Gone live ahead of
  its confirmation read, which still runs: `score_projections.py` compares linked with independent on matches
  logged with `rho` (500+ matches, gain's 95% interval above 0, each team 2+ gap narrower; one final look at
  1,000). If it fails, each-team pricing goes back to independent.
- **Tighter team cards (test 8; live from 22 Dec 2026 as `glm-v4.3`):** single-team lines use a Conway-Maxwell-Poisson
  with each league's `TEAM_SHAPE` (`glm_model.team_tail`), same projections; match totals and each-team lines are
  unchanged (test 9 failed; each-team prices are known to be cautious). +0.0076 a match on 2024-27. Confirmation read at
  500 matches logged with `shape`: `score_projections.py` prints it; below 0, set `TEAM_SHAPE` back to 1.
- Default `--model glm` (`glm_model.py`): team-level card regression with team discipline, opponent
  provocation, referee and home effects (shrunk toward the league average, 120-day recency half-life)
  plus pre-match 1X2 market odds as match context, and team foul rates (fouls committed and drawn,
  pre-match, shrunk toward the league; `--no-fouls` to drop). Needs the `match_prices` table (migration 001).
- Tried and rejected out-of-sample: rest days, referee foul rate, interaction terms (league x home,
  league x odds, referee x venue, referee x closeness, team x venue, provocation x venue); and after the freeze
  (22 Nov 2026, `agent/POST_FREEZE.md`, scripts in `review/test*.py`): a fast league level (test 3) and a season-to-date
  league level (3b, 4 Dec), a season-boundary weight (4, 14 Dec: model above a team's season form is
  calibrated, 2.56 projected v 2.58 actual on 800 team-matches), a curved
  underdog term (1), team-level overdispersion (2), referee card-per-foul conversion x team fouls (5), match
  stakes as features (6b; dead rubbers run low, a possible April caution). The starting XI's own card record from ESPN line-ups (7, 15 Dec: zero gain on
  3,260 matches; team discipline already covers it). The derby flag (6a) is parked on the
  `test6-derby` branch: derbies are judged on the day.
- `--model pcr`: the original three-way average of home team, away team and referee.
- Backtests: `python glm_model.py --db cards.db --backtest` (GLM vs PCR, walk-forward) and
  `python backtest.py --db cards.db` (PCR diagnostics). Keep a change only if it wins on seasons it
  wasn't tuned on.

## Migrations
- `migrations/001_match_prices.sql` — applied to `cards.db` (pre-match 1X2 market averages).
- `migrations/003_greece_belgium.sql` — applied to `cards.db` (league rows for GREEK and BELG; data only).
- `migrations/002_team_fixtures.sql` — NOT applied. Cup/European fixtures for rest-day features
  (`glm_model.py --rest`); backtest showed no gain on match totals. The collector step is a no-op
  until it's applied.

## Rules
- Never place bets. You may record bets and stakes the user reports, via `price_sheet.py --log-bet`
  (stake defaults to 1 unit; odds decimal or fractional):
  - match total: `"Home v Away over 4.5 @ 2.20 bet365 £10"`
  - one team: `"Home v Away: Rangers over 2.5 @ 5/2 Sky Bet £10"`
  - each team: `"Home v Away: each team 2+ @ 15/8 Sky Bet £10"`
  - research-prompt line: `"Home v Away | market | over 3.5 @ 2.15 | Sky Bet | model p | adjusted p | reason"`
  - past bets: add `--placed "YYYY-MM-DD HH:MM"` (UK time); also `--adjusted-p 0.45 --reason "..."`.
  Bets that `value_finder.py` logs itself stay paper bets with stake 0.
- Real money (user's decision, 11 Nov 2026): £10 flat per bet (half stake where the model gives 30-40%: added with the looser tail floor on 22 Dec 2026, not the
  user's own figure), following the current-rule verdict of
  `check_prices.py` (model value +5% from 13 Dec 2026, +8% before; user's decision after
  `review/conservatism_audit.py`, adopted as the standing rule); the blend rule is scored as paper bets for experiment A. Revisit if the
  experiment passes or fails.
- Sky Bet card markets (total, home, away, each team) settle with `settlement_rules` yellow 1, second
  yellow 1, straight red 1, no staff cards (two yellows = 2, yellow then straight red = 2). Pricing refits
  the GLM in the bookmaker's card units; `price_sheet.py` prices for Sky Bet by default (`--book NAME`).
- Track record: `python settle.py --db cards.db --report` (user's bets vs model view vs paper bets).
- Prices to beat (22 Dec 2026; only 98 of 279 matches had been priced since 10 Nov): the daily and Saturday runs alert
  the phone (held until 08:30 UK on the daily run) with the lowest odds worth taking on every match that day, and
  refresh `reports/latest.md`. `agent/price_card.py` applies `check_prices.py`'s rules and rounds up to Sky Bet's odds.
- Checking logged prices: `python agent/check_prices.py --db cards.db data/prices/<file>` prints value, the
  minimum odds and a verdict per line for matches not yet kicked off, applying the shortlist rules of
  `agent/SATURDAY.md` step 5 (overs +5%, no tail bets under 30%, half stake at 30-40%, long team lines, heavy underdogs,
  no unders for now, Serie A overs must clear the bar with the projection 0.1 cards lower). The tail floor (was 40%) and
  Serie A cut (was 0.3) moved on 22 Dec 2026, on 4,814 unseen matches (`agent/POST_FREEZE.md`). It reads only; the user decides and places.
- Rule audit (from 3 Dec 2026): `python review/rule_audit.py` scores every screenshotted Sky Bet over by the rule that
  turned it away (tail, heavy underdog, Serie A caution, edge above 20%, near misses at +3-5% (+5-8% while the bar was +8%), and from 6 Dec the
  unders the model would back at +5%) against the result,
  with the bets the rules allowed for comparison; the Saturday price sheet appends it. Judge a rule on 30+ matches.
  `python review/conservatism_audit.py` (13 Dec): model against Sky Bet's margin-free price, profit by model value,
  and a sweep of the bar and each rule.
- Experiment A (from 2026-11-10, plan and pass marks in `review/EXPERIMENT_A.md`; background in `REVIEW.md`):
  Experiment A covers the six original leagues only (`experiment_a.LEAGUES`): Greece and Belgium never enter it.
  `check_prices.py` also prints the model blended 50/50 with Sky Bet's de-vigged price and a second "blend
  rule" verdict (blended value +2%). The current-rule verdict is unchanged. `python review/experiment_a.py pick`
  lists the week's benchmark matches (about a quarter of fixtures, fixed by a hash of the ESPN id, chosen
  without the model); `... score` reports blend against Sky Bet. Don't change `BLEND_W`, `BLEND_EV`, the
  start date or the benchmark rule while it runs: a change is a new experiment.
  `... remind` lists screenshots due in the next 48 hours (benchmark matches with no two-sided Sky Bet total price,
  closing screenshots for pending bets); the daily run sends it as a "Screenshots needed" alert when non-empty, the
  Saturday alert appends it, and each "Bet logged" alert reminds about the closing screenshot.
  Amended 11 Nov 2026, before any benchmark match was scored: closing-line value is measured against Sky Bet's
  own closing price (a screenshot of the bet's line in the 30 minutes before kickoff, `sky_clv`), not Betfair's;
  the Betfair logger (PR #1) is shelved until an edge is shown.
  From 29 Nov 2026 `settle.py` stores each staked bet's closing price and that CLV in `value_bets.closing_odds`/`clv`
  (`--report` prints the mean), and the daily and Saturday runs load every `data/prices/*.txt` into `cards.db` first.
  CLV is against the fair (margin-removed) close, so a price that didn't move shows about -8%: Sky Bet's margin.
- Don't change the schema without asking; propose migrations as new `.sql` files.
- Don't lower the per-host throttles in `HOST_INTERVAL`.
- Fix unmatched team or referee names by inserting rows into `name_aliases`, not by editing code.
- Other bookmakers' match totals (user's go-ahead, 22 Dec 2026): `agent/market_odds.py fetch|show|score`, from
  the-odds-api.com with `ODDS_API_KEY` (never print it; the workflows need it as a repo secret and skip without it). Free
  plan, 500 credits a month, one a match; match totals only, six leagues, **no Sky Bet card prices**. Saved to `data/market/`,
  not `cards.db`; shown in the phone list, dashboard and `check_prices.py`. Information only: experiment B
  (`review/EXPERIMENT_B.md`, rule fixed before any data) scores it at 50 matches and no verdict or stake uses it.
- `odds_snapshots`, `bookmakers` and `markets` have no automatic collector; ask before adding an odds source.
  Prices the user sends as screenshots are transcribed into `data/prices/<YYYY-MM>.txt` (blocks `total`, `home`,
  `away`, or `each` for "each team N+" screens, rows like `2+ 15/8`) and loaded with
  `python agent/log_prices.py --db cards.db data/prices/<file>` (UK times; re-running is harmless).

## Reporting
After a run, summarise flagged bets: fixture, referee, bookmaker, market, line, odds,
model vs fair probability, EV, and the PCR components.
