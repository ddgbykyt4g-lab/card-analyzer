# Post-freeze test list

**Freeze lifted 22 Nov 2026 (user's decision).** glm-v4 judged on 283 scored matches of `data/projections.csv`:
live log-loss -2.112 against -2.111 for the backtest's 2024-27 average (a different set of matches, so a
level check, not a match-by-match comparison), RMSE 2.03 against 2.05, so the live model performs about as
backtested; it runs 0.21 cards a match low (3.99 against 4.20). Weekend results of 21-22 Nov
were not yet on football-data; re-score when they are. glm-v4.1 stays live while the tests below run.

Each test: walk-forward on 2024-27 (seasons not tuned on), against the current model on the same matches.
Pass bar (user, 11 Nov): +0.004 log-loss per match; a pass is logged alongside glm-v4.1, not swapped in, until
a confirmation read on fresh matches.

## Results

- **Test 8, one team's cards tighter than Poisson: PASS, live from 22 Dec 2026 as `glm-v4.3`**
  (`review/test8_team_shape.py`, form fixed before running, after a calibration look at the same seasons prompted it).
  Test 2 looked for extra spread; there is too little: squared residual over mean 0.79-0.94 in all six leagues.
  Conway-Maxwell-Poisson, same mean, one nu a league fitted on earlier seasons only: +0.0076 a match on 4,814 matches
  of 2024-27 (CI +0.0044 to +0.0107), 2024-25 +0.0059, 2025-26 +0.0095, 2026-27 +0.0068; Serie A, Ligue 1 and SPL
  +0.015, EPL +0.004, La Liga +0.001, Bundesliga -0.001. Team 2+ 0.599 -> 0.610 (actual 0.611), 4+ 0.161 -> 0.152
  (0.142). Live log to 21 Dec: +0.0059 on 562 matches (CI -0.0040 to +0.0158). Match totals: no gain, unchanged.
  Went live ahead of its confirmation read (user: "take this approach as far as possible"), which
  `score_projections.py` prints: at 500 matches logged with a `shape`, below 0 sets `TEAM_SHAPE` back to 1.
- **Test 9, the same spread on each-team lines: FAIL** (22 Dec, `review/test9_each_team_shape.py`, fixed before running).
  +0.0028 a match (CI -0.0000 to +0.0055) against +0.004. The live each-team price stays, and stays cautious: 1+ 0.748
  projected v 0.779 actual, 2+ 0.381 v 0.396, 3+ 0.138 v 0.131.
- **Shortlist rules against 4,814 unseen matches (22 Dec).** Tail floor: the model is calibrated at 30-40% (totals 0.349
  v 0.351, team lines 0.348 v 0.345) and high below 30% (team lines 8-15%: 0.112 v 0.091), so the floor moved from 40%
  to 30%, half stake below 40%. Heavy underdogs' 3+ lines: 0.372 v 0.354, 5% high, the size of the whole bar, so the rule stays.
  Serie A caution: 0.1 cards fits 2026-27 best (0.3 now over-corrects), so it was cut to 0.1. Replayed on every
  screenshotted price since 1 Nov, one line a match: 23 bets, 15 won, +3.9 units before; 36 bets, 20 won, +4.2 after
  (+3.2 with half stakes). More bets at about the same total profit: not proof that the looser rules pay.
- **Test 3, fast league level: FAIL** (22 Nov, `review/test3_league_level.py`). A 30-day, 30-match-prior
  league correction on top of the fit: +0.0017 a match on 2024-27 (95% CI -0.0000 to +0.0035), positive in
  2024-25 only (+0.0052), slightly negative in 2025-26 and 2026-27; +0.0037 on the tuned seasons. No setting
  in the sensitivity grid reaches the bar (best +0.0023). The walk-forward 2026-27 league biases are small
  (EPL +0.26, La Liga +0.12, Serie A -0.31); the live log's larger gaps (La Liga +0.58, EPL +0.53 on 50
  matches each, standard error about 0.28) are mostly noise.
- **Test 7, player level (starting XI's card record): FAIL** (15 Dec, `review/test7_lineups.py`, fixed before
  running: ESPN line-ups for La Liga, Serie A, Bundesliga and Ligue 1, 2023-27, 4,632 matches; EPL and SPL have
  no past ESPN ids). Each team's XI rated by its starters' own recency-weighted cards (365-day half-life, 10-match
  prior), own and opponent XI as log ratios to the league. -0.0000 a match on 3,260 untuned 2024-27 matches
  (CI -0.0020 to +0.0020): 2024-25 +0.0004, 2025-26 -0.0008, 2026-27 +0.0008; La Liga -0.0015, Serie A +0.0033,
  Bundesliga -0.0026, Ligue 1 +0.0003. The coefficients are real (own XI +0.16, opponent +0.15) but add nothing:
  team discipline already carries who usually plays, and a changed XI moves the projection too little to matter.
  No line-up check is needed before a bet.
- **Test 4, early-season shrinkage as a season-boundary weight: FAIL** (14 Dec, `review/test4_season_boundary.py`,
  fixed before running: matches from earlier seasons weighted B times, B = 2 as listed and B = 0.5 the opposite).
  B = 2: +0.0021 a match on 2024-27 (CI +0.0009 to +0.0032), better in every season but half the +0.004 bar, and
  the gain is not early-season (first 10 matches +0.0002, later +0.0030): it acts like a longer memory, not the
  shrinkage the test was for. B = 0.5 (form counts more): -0.0025, worse every season; B = 0.25 -0.0048. Teams the
  model held 0.5+ cards above their own season-to-date rate after 10+ games (800 team-matches, the Coventry and
  Motherwell pattern of 13 Dec): actual 2.58 cards, model 2.56. The model is right there and season form is the
  noise, so "the model is far above the team's form" is not a reason to drop a line.
- **Test 3b, season-to-date league level: FAIL** (4 Dec, `review/test3b_season_level.py`, fixed before running:
  each league scaled by its actual/fitted cards on the current season's training matches, 60-match prior).
  -0.0026 a match on 2024-27 (CI -0.0039 to -0.0014): it makes projections worse, in every untuned season and at
  every prior from 20 to 200. The fit already absorbs the season's level on its training matches (factors near 1),
  so the leftover gap on new matches can't be predicted from them. Walk-forward 2026-27 biases: EPL +0.32
  (se 0.17), La Liga +0.24 (0.17), Serie A -0.35 (0.15), Belgium +0.17, Greece +0.01, the rest within 0.13.
  The live log's larger EPL/La Liga gaps (+0.53/+0.62) are about one standard error above these: no correction.
  Serie A's backtest bias (-0.35) keeps supporting the Serie A caution.
- **Test 1, curved underdog term: FAIL** (22 Nov, `review/test1_curved_underdog.py`). gap x |gap| added to
  the 1X2 terms: match totals -0.0000 a match on 2024-27 (CI -0.0001 to +0.0000), team rows -0.0004; gap cubed
  the same. Heavy underdogs (own win probability under 20%, 1,619 team rows) are not over-projected: actual
  minus projected -0.03 cards, the same as every other band (-0.03 to -0.07). The shortlist caution on heavy
  underdogs' long team lines has no calibration basis in the backtest; whether to keep it is a rule question
  for the user, not a model change.
- **Test 6b, match stakes: FAIL** (22 Nov, `review/test6b_stakes.py`, form fixed before running: late = 8 or
  fewer games left; fight = late and within 3 points of the title, Europe or relegation line; dead = late and
  unable to cross any line). Amended the same day, before any 2026-27 final round: ties break on goal
  difference then goals, and "can't cross" uses the right side's games left (the first version assumed equal
  games left and broke ties arbitrarily; its figures were within 0.01 of these). All matches +0.0018 a match
  on 2024-27 (CI -0.0001 to +0.0036). Late matches only (868, from 2024-25 and 2025-26): +0.0101 (CI +0.0017 to
  +0.0183), but +0.0153 then +0.0048, so not stable. The usable finding: in the final 8 rounds the model
  over-projects teams with nothing to play for, **-0.32 cards per team** (415 team rows, CI -0.44 to -0.19),
  while teams in a fight are about right (-0.03). The check still uses only the team just across each line,
  not one further away with games in hand.
  Not a model change. Proposed for the user: from the final 8 rounds (about April), a shortlist caution against
  overs where a team is mathematically dead, checked on 2026-27's final rounds as a fresh test (fixed now:
  dead team rows under-run the live projection, mean below 0 with a CI excluding 0).
- **Test 5, referee card-per-foul conversion: FAIL** (22 Nov, `review/test5_ref_conversion.py`, form fixed
  before running: referee cards per foul from earlier matches, shrunk by 20 matches toward the league, as a log
  ratio, times the teams' foul terms). -0.0003 a match on 2024-27 (CI -0.0008 to +0.0003), no season above
  +0.0001. Referees differ little in conversion once shrunk (sd 0.07 on the log scale) and the referee's flat
  card level already carries it.
- **Test 2, team-level dispersion: FAIL** (22 Nov, `review/test2_team_dispersion.py`). A, a shared gamma
  match effect (negative multinomial, shape = the match-total NB size): joint (home, away) log-loss +0.0004 a
  match on 2024-27 (CI -0.0006 to +0.0015), team rows -0.0017. B, NB per team: identical to Poisson, because
  team rows show no overdispersion around the model in any league (method of moments finds none). What the
  calibration does show: home and away residuals correlate +0.17, so the each-team market is under-projected
  (each team 2+: 0.363 projected v 0.396 actual; 1+: 0.745 v 0.776; top fifth of each-team 2+: 0.504 v 0.539),
  while long single-team lines are over-projected (one team 4+: 0.162 v 0.141). That supports the shortlist
  cautions on long team lines, and says each-team prices are conservative. Candidate for a new, pre-specified
  test 2b: Poisson marginals with positive dependence (e.g. a common shock or a copula), which A could not give
  without widening the marginals.
  Parked, then reopened on the user's point that few each-team bets reflects where we looked, not the market.
- **Test 2b, common-shock bivariate Poisson: PASS** (22 Nov, `review/test2b_each_team.py`, form and settings
  fixed before running). Each team stays Poisson(mu); a shared Poisson part l3 = rho x sqrt(mu_h x mu_a) with
  rho per league from the training residuals (2024-27 means: EPL 0.19, La Liga 0.17, Bundesliga 0.15, SPL 0.09,
  Ligue 1 0.08, Serie A 0.06). Joint (home, away) log-loss +0.0127 a match on 2024-27 (CI +0.0090 to +0.0165),
  positive every season (+0.0159, +0.0106, +0.0090), +0.0129 on the tuned seasons. Each team 2+ gap to actual
  +0.033 -> +0.015 (halved, the second check); each team 3+ 0.118 -> 0.136 v 0.131 actual; single-team lines
  and match totals unchanged by construction. Each team 2+ probability rises 1.8 points on average (0.6-3.0).
  Per the rules: log alongside glm-v4.1, not swapped in, until a confirmation read on fresh matches.
  **In shadow from 22 Nov 2026:** rho logged per match in `data/projections.csv`; `check_prices.py` shows the 2b
  each-team price and verdict beside the live one. **Confirmation read (tightened 22 Nov 2026, before any
  match was logged with rho):** on 500+ finished matches logged with rho (about 10 weeks, late January),
  `score_projections.py` must show the joint (home, away) log-loss gain with its 95% interval above 0, and an
  each team 2+ gap to actual narrower than the live pricing's. If the gain is positive but the interval still
  includes 0, one further look at 1,000 matches (about the end of the season) is final. The first version
  ("gain above 0" on 300) would have passed about half the time with no real effect: at 300 the standard
  error (about 0.007) is near the gain being confirmed. Power for the backtest's gain: about 60% at 500,
  about 90% by 1,000; two looks put a false pass at about 8%. Passing, it goes live for each-team prices only,
  with the user's agreement.
  **Live from 23 Nov 2026 (user: "it's a net positive"), ahead of the confirmation read:** `glm-v4.2` prices
  each-team lines with the link (`--log-bet`, `check_prices.py`); totals and single-team lines unchanged. The
  confirmation read above still runs on the logged rho and decides whether it stays; a FAIL means each-team
  pricing goes back to independent.
  **On the yardstick:** the +0.004 bar was set for match-total log-loss; 2b is scored on the joint outcome,
  where gains run larger. The size is still what real dependence predicts: a residual correlation of 0.17
  is worth about -0.5 x ln(1 - 0.17^2) = 0.015 a match, against +0.0127 measured.

Already tried and rejected out-of-sample: rest days, referee foul rate, the interaction terms listed in
CLAUDE.md.

## Evidence so far

- **Live log level (to 17 Oct):** 53 scored matches averaged 4.28 cards against 3.90 projected. The season
  started low (Aug–Oct 2026 3.86 a match against 4.29 a year earlier), October rebounded to 4.28; the model
  lags both moves by about a month (120-day half-life on every term).
- **Bet #10, Nott'm Forest 2+ v Arsenal (18 Oct, lost):** model 2.48 Forest cards, Sky Bet about 1.7. Forest
  committed 14 fouls (as the model's foul term expected) with 26% possession but got 1 card (referee M Oliver).
  Card-prone Sangaré and Yates were benched; the price drifted 6/10 → 4/6 after the line-ups. Forest's 2.5 rested
  on six 2026-27 games (1.58 a match in 2025-26).
- **Bet #9, Sevilla 3+ at Real Madrid (18 Oct, lost):** model 3.22 Sevilla cards, Sky Bet about 2.7. Sevilla
  committed 14 fouls, got 2 cards; 0–3 down by 63' (lost 1–4), so the game was dead for the last half-hour.
- **17 Oct shortlist:** Sky Bet priced all four shortlisted matches 0.5–1.4 cards above the model; actual
  cards across 11 finished matches averaged 5.1 against 4.0 projected.

- **Card data fix (10 Nov, glm-v4.1):** two-yellow dismissals were stored 2 cards too high in La Liga, Serie A,
  Bundesliga and Ligue 1 (every season) and in the EPL from 2026-27: football-data's yellow count already
  holds both yellows there, and the collector added one back. 582 team rows, about 6% of matches; three-season
  averages fall 0.11-0.15 a match in the four continental leagues. A data bug fix, not a model change.
  Walk-forward backtest (2024-27), both fits scored against the corrected outcomes: RMSE 2.062 -> 2.054,
  log-loss -2.1153 -> -2.1109, a small real gain. (Scored against their own data the figures are 2.202 -> 2.054,
  but most of that drop is the outcomes losing their +2 outliers, not a better model; don't quote it as a gain.)
  The `glm-v4.1` label is only true once `collect_cards.py --resplit` has run on main: the normal collector
  keeps rows it has already split, so merging the code alone fixes nothing in `cards.db`. Rows logged before
  the resplit carry `glm-v4`, after it `glm-v4.1`; both are scored against the corrected counts.
- **Live log by league (to 9 Nov, 283 scored matches, corrected counts):** 4.19 cards against 3.99 projected,
  but not evenly: La Liga +0.62 a match (50 matches), EPL +0.51 (50), SPL +0.26, Bundesliga and Ligue 1 +0.12,
  Serie A -0.29 (60). Those projections were fitted on the inflated continental data, so from glm-v4.1 the
  continental projections drop about 0.1-0.15 and their gaps widen by as much (Serie A's narrows). By projected
  level the gap sits in the 3.5-4.5 band; under 3.5 is about right. `agent/score_projections.py` now prints
  both tables. Points at test 3 (fast league level), not a flat lift.
- **Two card sources:** football-data and ESPN differ on about 3% of team counts. Where they differ the model
  still trains on football-data. Whether to prefer ESPN's count on those rows is a question for the review:
  compare the two against Sky Bet's settlements in `value_bets` notes ("confirmed by user").
- **Bet #13, Liverpool v Arsenal over 4.5 (1 Nov, won):** no cards in the first half on 8 fouls, 5 after it.
  A referee's leniency in top-of-the-table games isn't in the model (only his 108-match average).
- **Prices move toward the model:** Sunderland v Chelsea over 4.5 was 21/20 at 08:09 on 8 Nov (+9%) and 20/23
  by 13:00 (-1%); the match had 9 cards. Sky Bet's two-sided card markets otherwise sit on or above the model
  on Sundays and for derbies (Athletic v Real Sociedad priced 1.4 cards above it).

## Tests, in order

1. **Curved underdog term.** The win-probability gap enters linearly, so big underdogs get ever more cards.
   Add a curvature term (gap × |gap|, or a spline on own win probability) and check whether heavy underdogs
   (own win probability < 20%) are over-projected in the backtest. Data: already in `cards.db`.
2. **Team-level dispersion.** Team and each-team lines are priced with independent Poisson counts. Fit a
   negative binomial per team row (and a shared match effect for the each-team market) and compare log-loss
   and calibration on team lines 1.5–3.5. Data: already in `cards.db`.
3. **Fast league level.** A separate short half-life (about 30 days) on the league intercepts so season-wide
   shifts are picked up within weeks, while team and referee effects keep 120 days. Judge on the live log's
   mean bias as well as the backtest. Data: already in `cards.db`.
4. **Early-season shrinkage.** Stronger pull of team effects toward the long-run level in the first ~10 matches
   of a season (or a season-boundary prior), so six games can't move a team by most of a card.
5. **Referee card-per-foul conversion.** Each referee's cards per foul (shrunk), interacting with the teams'
   foul rates. Distinct from the rejected referee foul-rate term. Data: fouls already stored.
6. **Derby flag and match stakes.** A small fixed derby list; stakes from league tables built from stored
   results (relegation, title, Europe, final 8 rounds).
7. **Player level.** Card propensity per player summed over the confirmed line-up. Needs a player and
   line-up source; ask before adding any new data source.

## Betting cautions until then

Applied in `agent/SATURDAY.md` step 5: be wary of heavy underdogs' card lines, check team lines' card-prone
players start, treat team-line edges above about +20% on 3+ lines as a warning, pass on overs the model gives
under 40%, and back no unders while the live log runs above the model. `agent/check_prices.py` applies them.
