#!/usr/bin/env python3
"""Are the shortlist rules too conservative? Every Sky Bet over/under you screenshotted, scored against the result.

  python review/conservatism_audit.py [--db cards.db] [--log data/projections.csv] [--since 2026-11-10]

Started 13 Dec 2026. rule_audit.py scores the lines each rule turned away; this asks the questions underneath:
  1. Skill: on two-sided prices, does the model forecast better than Sky Bet's margin-removed price (log loss)?
     And how much of a disagreement turns out right: outcome ~ logit(market) + b * (logit(model) - logit(market)),
     b = 0 means the market is right every time, b = 1 the model.
  2. Profit by the model's value at Sky Bet's actual price, over and under, regardless of the rules.
  3. Rule sweep: flat profit per line for value thresholds and with each rule switched off.
  4. Benchmark matches only (experiment A, chosen without the model), where screenshot selection can't flatter it.
Value = p x odds - 1. Intervals resample matches (lines of one match move together). Read-only.
"""
import argparse
import math
import os
import sqlite3
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from experiment_a import START, cluster_ci, is_benchmark, load_lines  # noqa: E402
from rule_audit import ALL_LEAGUES, shaded_p  # noqa: E402
from wf import ROOT  # noqa: E402

from check_prices import BIG_EDGE, LONG_TEAM_LINE, SHADE_LEAGUES, TAIL_P  # noqa: E402

BUCKETS = (-1.0, -0.10, 0.0, 0.05, 0.08, 0.15, 0.30, 9.0)


def logit(p):
    p = np.clip(p, 1e-4, 1 - 1e-4)
    return np.log(p / (1 - p))


def under_p(r: dict) -> float:
    return 1 - r["p"]


def fit_b(y, lm, d):
    """Logistic fit of y on logit(market) offset with slope 1, intercept a and disagreement slope b (Newton)."""
    a, b = 0.0, 0.0
    for _ in range(50):
        z = lm + a + b * d
        q = 1 / (1 + np.exp(-z))
        g = np.array([np.sum(y - q), np.sum((y - q) * d)])
        w = q * (1 - q)
        h = np.array([[np.sum(w), np.sum(w * d)], [np.sum(w * d), np.sum(w * d * d)]])
        step = np.linalg.solve(h + 1e-9 * np.eye(2), g)
        a, b = a + step[0], b + step[1]
        if np.abs(step).max() < 1e-8:
            break
    return a, b


def stake_rows(lines, take, side="over"):
    """(profit at 1 unit, match id, won, model p) for every line `take` accepts, on the given side."""
    out = []
    for r in lines:
        odds = r["over_odds"] if side == "over" else r["under_odds"]
        if not odds:
            continue
        p = r["p"] if side == "over" else under_p(r)
        won = r["y"] if side == "over" else 1 - r["y"]
        if take(r, p, odds):
            out.append((won * odds - 1, r["match_id"], won, p))
    return out


def show(label, rows, rng, width=46):
    if not rows:
        print(f"  {label:{width}} lines   0")
        return
    prof = np.array([x[0] for x in rows]); g = np.array([x[1] for x in rows])
    won = sum(x[2] for x in rows); exp = sum(x[3] for x in rows)
    lo, hi = cluster_ci(prof, g, rng) if len(set(g)) >= 3 else (float("nan"), float("nan"))
    print(f"  {label:{width}} lines {len(rows):3}  matches {len(set(g)):3}  won {won:3.0f} (model {exp:5.1f})  "
          f"profit {prof.mean():+.2f}/unit  95% {lo:+.2f} to {hi:+.2f}")


def is_half(r):
    return abs(r["line"] - math.floor(r["line"]) - 0.5) < 1e-9


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=os.path.join(ROOT, "cards.db"))
    ap.add_argument("--log", default=os.path.join(ROOT, "data", "projections.csv"))
    ap.add_argument("--espn", default=os.path.join(ROOT, "data", "espn_cards.csv"))
    ap.add_argument("--since", default=START)
    args = ap.parse_args()
    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    rng = np.random.default_rng(13)
    lines = [r for r in load_lines(con, args.log, args.espn, args.since, ALL_LEAGUES) if is_half(r)]
    print(f"Sky Bet half-lines screenshotted since {args.since}, settled, with a projection logged first: "
          f"{len(lines)} lines on {len({r['match_id'] for r in lines})} matches")

    print("\n1. Skill on two-sided prices (market 10-90%), log loss per line, lower is better")
    two = [r for r in lines if not r["assumed"] and 0.10 <= r["mkt"] <= 0.90]
    for name, sub in (("all", two), ("benchmark matches only", [r for r in two if is_benchmark(r["external_id"])])):
        if len({r["match_id"] for r in sub}) < 5:
            print(f"  {name}: too few"); continue
        y = np.array([r["y"] for r in sub]); g = np.array([r["match_id"] for r in sub])
        p = np.clip([r["p"] for r in sub], 1e-4, 1 - 1e-4); m = np.clip([r["mkt"] for r in sub], 1e-4, 1 - 1e-4)
        llp = -(y * np.log(p) + (1 - y) * np.log(1 - p)); llm = -(y * np.log(m) + (1 - y) * np.log(1 - m))
        lo, hi = cluster_ci(llm - llp, g, rng)
        a, b = fit_b(y, logit(m), logit(p) - logit(m))
        bs = []
        ids = np.unique(g)
        for _ in range(1000):
            pick = np.concatenate([np.where(g == i)[0] for i in rng.choice(ids, len(ids))])
            bs.append(fit_b(y[pick], logit(m[pick]), logit(p[pick]) - logit(m[pick]))[1])
        print(f"  {name}: {len(sub)} lines, {len(set(g))} matches. model {llp.mean():.4f}, Sky Bet {llm.mean():.4f}, "
              f"model better by {(llm - llp).mean():+.4f} (95% {lo:+.4f} to {hi:+.4f})")
        print(f"     share of the disagreement that comes true b = {b:.2f} "
              f"(95% {np.percentile(bs, 2.5):.2f} to {np.percentile(bs, 97.5):.2f}); bias a = {a:+.2f}")
        print(f"     mean outcome {y.mean():.3f}, model {p.mean():.3f}, Sky Bet {m.mean():.3f}")

    print("\n2. Profit by the model's value at Sky Bet's price, no rules applied")
    for side in ("over", "under"):
        for lo_, hi_ in zip(BUCKETS[:-1], BUCKETS[1:]):
            show(f"{side} value {lo_:+.0%} to {hi_:+.0%}" if hi_ < 9 else f"{side} value above {lo_:+.0%}",
                 stake_rows(lines, lambda r, p, o, lo_=lo_, hi_=hi_: lo_ <= p * o - 1 < hi_, side), rng)

    print("\n3. Rule sweep (overs; one row per line, so a match can count more than once)")
    tail = lambda r, p: p < TAIL_P  # noqa: E731
    dog = lambda r, p: r["side"] != "total" and r.get("underdog") and r["line"] >= LONG_TEAM_LINE  # noqa: E731
    serie = lambda r, p, o, ev=0.08: r.get("league") in SHADE_LEAGUES and shaded_p(r) * o - 1 < ev  # noqa: E731
    big = lambda r, p, o: r["side"] != "total" and r["line"] >= LONG_TEAM_LINE and p * o - 1 > BIG_EDGE  # noqa: E731
    for ev in (0.0, 0.03, 0.05, 0.08, 0.12):
        show(f"value >= {ev:+.0%}, all current rules",
             stake_rows(lines, lambda r, p, o, ev=ev: p * o - 1 >= ev and not tail(r, p) and not dog(r, p)
                        and not serie(r, p, o, ev) and not big(r, p, o)), rng)
    for ev in (0.05, 0.08):
        show(f"value >= {ev:+.0%}, no rules at all", stake_rows(lines, lambda r, p, o, ev=ev: p * o - 1 >= ev), rng)
        show(f"value >= {ev:+.0%}, rules but tail off",
             stake_rows(lines, lambda r, p, o, ev=ev: p * o - 1 >= ev and not dog(r, p) and not serie(r, p, o)
                        and not big(r, p, o)), rng)
        show(f"value >= {ev:+.0%}, rules but underdog off",
             stake_rows(lines, lambda r, p, o, ev=ev: p * o - 1 >= ev and not tail(r, p) and not serie(r, p, o)
                        and not big(r, p, o)), rng)
        show(f"value >= {ev:+.0%}, rules but big-edge off",
             stake_rows(lines, lambda r, p, o, ev=ev: p * o - 1 >= ev and not tail(r, p) and not dog(r, p)
                        and not serie(r, p, o)), rng)
    print("\n   by the model's probability (overs, value >= 0, no other rule)")
    for lo_, hi_ in ((0.0, 0.25), (0.25, 0.40), (0.40, 0.55), (0.55, 0.70), (0.70, 1.0)):
        show(f"model p {lo_:.0%} to {hi_:.0%}", stake_rows(lines, lambda r, p, o, lo_=lo_, hi_=hi_: lo_ <= p < hi_
                                                            and p * o - 1 >= 0), rng)
    print("\n   by market (overs, value >= +5%, no rules)")
    for name, f in (("match totals", lambda r: r["side"] == "total"),
                    ("team 2+ (line 1.5)", lambda r: r["side"] != "total" and r["line"] == 1.5),
                    ("team 3+ (line 2.5)", lambda r: r["side"] != "total" and r["line"] == 2.5),
                    ("team 4+ and longer", lambda r: r["side"] != "total" and r["line"] >= 3.5)):
        show(name, stake_rows(lines, lambda r, p, o, f=f: f(r) and p * o - 1 >= 0.05), rng)

    print("\n4. Benchmark matches only (chosen without the model)")
    bench = [r for r in lines if is_benchmark(r["external_id"])]
    show("overs, value >= +5%", stake_rows(bench, lambda r, p, o: p * o - 1 >= 0.05), rng)
    show("overs, value < 0", stake_rows(bench, lambda r, p, o: p * o - 1 < 0), rng)
    show("unders, value >= +5%", stake_rows(bench, lambda r, p, o: p * o - 1 >= 0.05, "under"), rng)
    return 0


if __name__ == "__main__":
    sys.exit(main())
