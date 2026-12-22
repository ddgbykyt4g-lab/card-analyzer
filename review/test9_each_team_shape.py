#!/usr/bin/env python3
"""Post-freeze test 9: each-team lines with test 8's tighter team spread. Form fixed before running (22 Dec 2026).

  python review/test9_each_team_shape.py cards.db

Live (glm-v4.2 on): P(each team N+) = common-shock bivariate Poisson with the league's link rho. It runs low (2+: 0.379
projected v 0.396 actual on 2024-27; that look prompted this test). Candidate: the live price times
(S_h x S_a) / (T_h x T_a), S and T being each team's chance of N+ under test 8's spread and under Poisson; capped at
the smaller S. rho and nu both come from the seasons before the one tested.
Score: the log-loss of "each team 1+", "2+" and "3+" added up. Pass: +0.004 a match, 95% interval above 0, better in
every untuned season.
"""
import math
import sys

import numpy as np

from test8_team_shape import SIX, fit, logpmf, team
from wf import UNTUNED, boot_ci, cached_walk

from glm_model import each_team_over

NS = (1, 2, 3)


def link(rows) -> float:
    cov = np.mean([(r["y_h"] - r["mu_h"]) * (r["y_a"] - r["mu_a"]) for r in rows])
    return max(float(cov / np.mean([math.sqrt(r["mu_h"] * r["mu_a"]) for r in rows])), 0.0)


def tails(mu, nu):
    p = np.exp(logpmf(np.asarray(mu), nu))
    return {n: 1 - p[:, :n].sum(1) for n in NS}


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return y * np.log(p) + (1 - y) * np.log(1 - p)


def main(db: str) -> int:
    rows = [r for s in (["2022-23", "2023-24"], UNTUNED) for r in cached_walk(db, s) if r["league"] in SIX]
    gains, by, cal = [], {}, {n: [[], [], []] for n in NS}
    for s in UNTUNED:
        for lg in SIX:
            old = [r for r in rows if r["season"] < s and r["league"] == lg]
            now = [r for r in rows if r["season"] == s and r["league"] == lg]
            nu, rho = fit(*team(old)), link(old)
            h, a = [r["mu_h"] for r in now], [r["mu_a"] for r in now]
            Th, Ta, Sh, Sa = tails(h, 1.0), tails(a, 1.0), tails(h, nu), tails(a, nu)
            g = np.zeros(len(now))
            for n in NS:
                live = np.array([each_team_over(x, y, rho, n - 0.5) for x, y in zip(h, a, strict=True)])
                new = np.minimum(live * Sh[n] * Sa[n] / (Th[n] * Ta[n]), np.minimum(Sh[n], Sa[n]))
                y = np.array([float(min(r["y_h"], r["y_a"]) >= n) for r in now])
                g += ll(new, y) - ll(live, y)
                for box, v in zip(cal[n], (live, new, y), strict=True):
                    box.extend(v.tolist())
            gains += g.tolist(); by.setdefault(s, []).extend(g.tolist())
    g = np.array(gains); lo, hi = boot_ci(g)
    print(f"{len(g)} matches: {g.mean():+.4f} a match (95% {lo:+.4f} to {hi:+.4f}); " +
          "  ".join(f"{s} {np.mean(v):+.4f}" for s, v in by.items()))
    for n in NS:
        print(f"  each team {n}+: live {np.mean(cal[n][0]):.3f}, candidate {np.mean(cal[n][1]):.3f}, actual {np.mean(cal[n][2]):.3f}")
    ok = g.mean() >= 0.004 and lo > 0 and all(np.mean(v) > 0 for v in by.values())
    print("PASS" if ok else "FAIL")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "cards.db"))
