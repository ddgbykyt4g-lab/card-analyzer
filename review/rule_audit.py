#!/usr/bin/env python3
"""How the shortlist rules are doing: every Sky Bet price you screenshotted, scored against the result.

  python review/rule_audit.py [--db cards.db] [--log data/projections.csv] [--since 2026-11-10]

Started 3 Dec 2026, after a night (2 Dec) when the two closest calls (Everton 2+ at +6%, Aberdeen 3+ at +7%
blocked by the heavy-underdog rule) both won and the rules also stopped two losers. One night says nothing, so
this keeps the record of the lines each rule turns away, to judge the rules on 30+ cases each.

Each priced over (half lines; latest pre-kickoff screenshot of the line, the model's projection logged before
that screenshot, as experiment A scores them) goes into the first group that fits, in check_prices.py's order:
  bet             value at the bar (+5% from 13 Dec 2026, +8% before) or more and no rule against it (what the current rule would back)
  half_stake      the same, model 30-40%: backed at half stake from 22 Dec 2026, blocked as a tail bet before
  tail            value at the bar or more, model under 30% (under 40% before)      (rule: tail bets)
  underdog        value at the bar, team line 3+ for a team under 20% to win          (rule: heavy underdogs, 2+ only)
  serie_a         value at the bar, but not with the Serie A projection 0.1 lower (0.3 before 22 Dec)   (rule: Serie A caution)
  big_edge        value above +20% on a team line of 3+                        (warning: edge too big)
  near_miss       value +3% to the bar, model 40% or more                       (just short of the bar;
                  +5% to +8% before the bar moved on 13 Dec 2026)
  under           the under side, value +5% or more and model 40% or more    (rule: no unders while the model runs
                  low; added 6 Dec 2026 after Getafe v Valencia, where Sky Bet was a card above the model and the
                  under 5.5 won). Scored separately: a line can be both a blocked over and a backed under
Value is the model's: p x odds - 1. For each group: lines, matches, wins against the model's expected wins, and
the flat profit a line at 1 unit, with a 95% interval resampled by match (lines of one match move together).
Read-only. Several lines of one match can land in a group, so the match count is the real sample size.
"""
import argparse
import os
import sqlite3
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from experiment_a import cluster_ci, load_lines  # noqa: E402
from wf import ROOT, pois_over  # noqa: E402

from check_prices import BIG_EDGE, FULL_STAKE_P, LONG_TEAM_LINE, OVER_EV, SHADE_LEAGUES, TAIL_P  # noqa: E402
from glm_model import team_tail  # noqa: E402

NEAR = 0.03   # near misses start here (0.05 while the bar was +8%)
UNDER_EV = 0.05
GROUPS = ("bet", "half_stake", "tail", "underdog", "serie_a", "big_edge", "near_miss")
ALL_LEAGUES = ("EPL", "LALIGA", "SERIEA", "BUNDES", "LIGUE1", "SPL", "GREEK", "BELG")


def shaded_p(r: dict) -> float:
    """The model's probability with the league's shade taken off its projection (Poisson approximation for the
    total: the shaded Poisson tail times the model's own ratio to its Poisson tail)."""
    cut = SHADE_LEAGUES.get(r.get("league"), 0)
    if not cut:
        return r["p"]
    if r["side"] == "total":
        base = pois_over(r["mu"], r["line"])
        return r["p"] * pois_over(max(r["mu"] - cut, 0.01), r["line"]) / base if base > 0 else r["p"]
    total = r["mu_total"]
    return team_tail(r["mu"] * (total - cut) / total, r["line"], "over", r.get("shape", 1.0))[0]


def group(r: dict) -> str | None:
    """The rule a line falls under, in check_prices.py's order; None when the model saw no case for it."""
    p, odds = r["p"], r["over_odds"]
    value = p * odds - 1
    team = r["side"] != "total"
    if value >= OVER_EV:
        if p < TAIL_P:
            return "tail"
        if team and r.get("underdog") and r["line"] >= LONG_TEAM_LINE:
            return "underdog"
        if shaded_p(r) * odds - 1 < OVER_EV:
            return "serie_a"
        if team and r["line"] >= LONG_TEAM_LINE and value > BIG_EDGE:
            return "big_edge"
        return "bet" if p >= FULL_STAKE_P else "half_stake"
    if value >= NEAR and p >= FULL_STAKE_P:
        return "near_miss"
    return None


def is_under(r: dict) -> bool:
    """An under the model backs (blocked by the no-unders rule): under price quoted, model under 40% or more,
    and under value +5% or more (the unders bar in agent/SATURDAY.md)."""
    if not r.get("under_odds"):
        return False
    q = 1 - r["p"]
    return q >= FULL_STAKE_P and q * r["under_odds"] - 1 >= UNDER_EV


def summary(rows: list[dict], won, odds, p, rng) -> dict:
    if not rows:
        return dict(n=0)
    profit = np.array([won(r) * odds(r) - 1 for r in rows])
    matches = np.array([r["match_id"] for r in rows])
    lo, hi = cluster_ci(profit, matches, rng) if len(set(matches)) > 1 else (float("nan"), float("nan"))
    return dict(n=len(rows), matches=len(set(matches)), wins=int(sum(won(r) for r in rows)),
                expected=float(sum(p(r) for r in rows)), profit=float(profit.mean()), lo=lo, hi=hi)


def audit(lines: list[dict], rng) -> dict[str, dict]:
    half = [r for r in lines if abs(r["line"] % 1 - 0.5) < 1e-9]
    out = {g: summary([r for r in half if group(r) == g], lambda r: r["y"], lambda r: r["over_odds"],
                      lambda r: r["p"], rng) for g in GROUPS}
    out["under"] = summary([r for r in half if is_under(r)], lambda r: 1 - r["y"], lambda r: r["under_odds"],
                           lambda r: 1 - r["p"], rng)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--db", default=os.path.join(ROOT, "cards.db"))
    ap.add_argument("--log", default=os.path.join(ROOT, "data", "projections.csv"))
    ap.add_argument("--espn", default=os.path.join(ROOT, "data", "espn_cards.csv"))
    ap.add_argument("--since", default="2026-11-01")
    args = ap.parse_args()
    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    lines = load_lines(con, args.log, args.espn, args.since, leagues=ALL_LEAGUES)
    print(f"Rule audit: Sky Bet overs screenshotted since {args.since}, settled, with a projection logged first")
    print(f"  {'group':10s} {'lines':>5s} {'matches':>7s} {'won':>4s} {'model expected':>14s}  "
          f"{'profit a line (1u)':>18s}  95% interval")
    for g, a in audit(lines, np.random.default_rng(3)).items():
        if not a["n"]:
            print(f"  {g:10s} {0:5d}")
            continue
        print(f"  {g:10s} {a['n']:5d} {a['matches']:7d} {a['wins']:4d} {a['expected']:14.1f}  "
              f"{a['profit']:+18.2f}  {a['lo']:+.2f} to {a['hi']:+.2f}")
    print("  Judge a rule on 30+ matches in its group; until then these are notes, not evidence.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
