#!/usr/bin/env python3
"""Adding Greece and Belgium to the live model (29 Nov 2026): does fitting them alongside the six live leagues
change the six leagues' projections? The model's coefficients other than league, team and referee effects are
shared, so the new leagues' data moves them a little.

  python review/gb_live_check.py BEFORE.db AFTER.db

Walk-forward (refit weekly) on 2024-27 for both databases, then the six live leagues' log-loss per match
compared on the same matches, and the two new leagues' gain over the league-average baseline (the Tier 1 gate,
+0.02). Bar, fixed before running: the six leagues must not get worse by more than the post-freeze bar
(0.004 a match). Read-only.
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf import TUNED, UNTUNED, boot_ci, cached_walk, climatology, total_pmf  # noqa: E402

SIX = {"EPL", "LALIGA", "SERIEA", "BUNDES", "LIGUE1", "SPL"}
NEW = {"GREEK", "BELG"}


def ll(r: dict) -> float:
    return math.log(max(total_pmf(r)(int(r["y_h"] + r["y_a"])), 1e-300))


def main(before: str, after: str) -> None:
    seasons = TUNED + UNTUNED
    b = {r["match_id"]: r for r in cached_walk(before, seasons, tag="gb_before")}
    a_rows = cached_walk(after, seasons, tag="gb_after")
    a = {r["match_id"]: r for r in a_rows}
    print("Six live leagues, 2024-27: log-loss per match with Greece and Belgium in the fit minus without")
    for lg in sorted(SIX) + ["ALL"]:
        ids = [m for m, r in b.items() if r["season"] in UNTUNED and m in a and (lg == "ALL" or r["league"] == lg)]
        g = np.array([ll(a[m]) - ll(b[m]) for m in ids])
        lo, hi = boot_ci(g)
        print(f"  {lg:7s} n={len(ids):5d}  {g.mean():+.4f} ({lo:+.4f} to {hi:+.4f})")
    six = np.mean([ll(a[m]) - ll(b[m]) for m, r in b.items() if r["season"] in UNTUNED and m in a])
    print(f"  -> {'OK' if six >= -0.004 else 'WORSE'}: the six leagues {'are not' if six >= -0.004 else 'are'} "
          f"hurt beyond the 0.004 bar")
    new = [r for r in a_rows if r["league"] in NEW]
    clim = {r["match_id"]: r for r in climatology(new, new)}
    print("\nNew leagues in the live fit, 2024-27: gain over the league-average baseline (Tier 1 gate +0.02)")
    for lg in sorted(NEW):
        rr = [r for r in new if r["league"] == lg and r["season"] in UNTUNED and r["match_id"] in clim]
        g = np.array([ll(r) - ll(clim[r["match_id"]]) for r in rr])
        lo, hi = boot_ci(g)
        hit = np.mean([r["y_h"] + r["y_a"] for r in rr])
        mu = np.mean([r["mu_h"] + r["mu_a"] for r in rr])
        print(f"  {lg:6s} n={len(rr):4d}  {g.mean():+.4f} ({lo:+.4f} to {hi:+.4f})  cards projected {mu:.2f}, actual {hit:.2f}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
