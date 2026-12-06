# Tier 1 leagues: backtest result (24 Nov 2026)

`python review/tier1_backtest.py tier1.db`. Walk-forward on 2023-27, the live model and settings fitted on the
five leagues together, no referees (as these leagues would be priced live: ESPN lists no officials from Oct 2026).
Gate fixed before running: +0.02 log-loss a match over the league-average baseline, 95% interval above 0.

| League | Matches | Gain | 95% CI | By season (23-24 .. 26-27) | Verdict |
|---|---|---|---|---|---|
| Greece (GREEK) | 784 | +0.0356 | +0.016 to +0.056 | +0.050 +0.030 +0.032 +0.021 | PASS |
| Belgium (BELG) | 1,042 | +0.0233 | +0.010 to +0.037 | +0.021 +0.027 +0.030 +0.001 | PASS |
| Portugal (PRIM) | 1,016 | +0.0185 | +0.004 to +0.033 | +0.026 +0.015 +0.008 +0.036 | fail (just short) |
| Netherlands (ERED) | 1,035 | +0.0114 | -0.000 to +0.024 | +0.000 +0.012 +0.016 +0.026 | fail |
| Turkey (SUPERLIG) | 1,134 | +0.0101 | +0.001 to +0.021 | +0.008 +0.010 +0.010 +0.018 | fail |

For scale: the six live leagues gain +0.036 together (with referees); the Championship +0.008. Calibration is
close in all five (over 3.5 projected v actual within 1.1 points). Caveat: ESPN marks no second yellows in Belgium,
Greece or Turkey, so two-yellow dismissals there count as one straight red (at most about 0.07 cards a match low;
model and baseline see the same data). Next: Sky Bet must offer card markets for Greece and Belgium, then a few
weeks of price checks against `tier1.db` before any bet.

## Greek referees (24 Nov 2026)

Every finished Greek match from 2022-23 now has its referee: ESPN summaries to Sept 2026 (976 matches), then
epo.gr, the Hellenic FA's appointment pages (45 matches from Oct 2026; also upcoming rounds once announced,
`collect_cards.load_greek_referees`, names transliterated as ESPN spells them). Split records merged by alias:
Spyridon Zabalas (ESPN also "Zamplalas", epo.gr "Zampalas"), Konstantinos Katikos (ESPN also "Katoikos").
worldfootball.net, another historical source, refuses automated requests (403) and was left alone.

Backtest with referees: Greece +0.0357 a match (CI +0.014 to +0.059) against +0.0356 without. Referees add
nothing measurable in Greece, unlike the six live leagues (where they improved every untuned season). The Greek
edge comes from team discipline, provocation, fouls and match odds.

## Live from 29 Nov 2026 (branch greece-belgium)

Greece and Belgium joined `cards.db` and the live model (migration 003; 2022-27 loaded, referees from ESPN and,
for Greece, epo.gr). `python review/gb_live_check.py BEFORE.db AFTER.db`, walk-forward 2024-27, fixed bar: the six
live leagues must not lose more than 0.004 log-loss a match.

| | Matches | Change / gain | 95% CI |
|---|---|---|---|
| Six live leagues, with the new leagues in the fit | 4,590 | -0.0002 | -0.0008 to +0.0004 (OK) |
| Belgium, gain over league average | 730 | +0.0333 | +0.014 to +0.054 (projected 4.01, actual 4.03) |
| Greece, gain over league average | 545 | +0.0303 | +0.001 to +0.059 (projected 5.67, actual 5.52) |

Experiment A keeps its six original leagues. No referee alerts for the new leagues (Belgium has no feed).

## Sky Bet coverage (6 Dec 2026)

Greece: Sky Bet lists **no card markets** for Super League matches (checked on four fixtures, 6 Dec). The league stays
in the fit (it costs the six leagues nothing, `gb_live_check.py`) in case Sky Bet adds them; no Greek bets meanwhile.
Belgium: not yet checked.
