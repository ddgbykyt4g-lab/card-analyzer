# Experiment B: do Sky Bet card totals that beat the wider market pay?

Written 22 December 2026, before any price was collected. Information only: no verdict, stake or shortlist uses it.

**Question.** Sky Bet's margin on card totals is about 9%. When its price is still longer than the fair price implied by
a sharper bookmaker, is it a good bet, whatever our model says?

**Data.** `agent/market_odds.py fetch` takes one snapshot a match (the-odds-api.com, match totals only, six leagues) into
`data/market/`. The market's expected cards come from Pinnacle's main line with its margin removed, else Betfair
Exchange's, else the median of the other bookmakers (Scotland has only those). Sky Bet's prices are the user's
screenshots, the latest before kickoff.

**Card counting.** Sky Bet counts every card as one. Some bookmakers count a red as two and their rules aren't confirmed,
so overs are judged as if the others do (fewer cards on Sky Bet's count) and unders as if they don't.

**Rule, fixed.** Paper bet of 1 unit when Sky Bet's odds times the market's fair chance is 1.02 or more, on a half line
the market gives 30% or more; over or under; one a match, the most value. `B_VALUE`, `B_MATCHES` in the script.

**Read.** At 50 matches with both prices: report paper profit, and the typical miss of the market and the model on total
cards. 50 matches can show the idea is bad or worth continuing, not that it wins: real money would need a separate
decision by the user. Changing the rule starts a new experiment.

**Known weak spots.** Prices are hours apart (the feed in the morning, the screenshot whenever it's taken): run
`fetch --match` next to a screenshot. Only screenshotted matches count, so the sample isn't random.
