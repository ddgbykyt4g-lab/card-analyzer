#!/usr/bin/env python3
"""Post-freeze test 8: are one team's cards more bunched than Poisson? Form and settings fixed before running (22 Dec 2026).

  python review/test8_team_shape.py cards.db

Team lines are priced as Poisson(mu). Test 2 looked for extra spread and found none; it couldn't see too little.
On 2024-27 the squared residual over the mean is 0.79-0.94 in all six leagues (that look prompted this test, so the
size of the effect is not news; whether a shape fitted on EARLIER seasons improves later ones is).
Candidate: Conway-Maxwell-Poisson with the same mean, one nu per league (nu 1 = Poisson, above 1 = tighter), fitted by
maximum likelihood on the walk-forward rows of every season before the one tested (from 2022-23). mu is unchanged.
Pass: team-row log-loss at least +0.004 a match better on 2024-27, and better in every untuned season.
Reported only: one nu for all leagues; the same shape on match totals against the live negative binomial / Poisson.
"""
import math
import sys

import numpy as np

from wf import UNTUNED, boot_ci, cached_walk, total_pmf

BAR = 0.004
SIX = ("EPL", "LALIGA", "SERIEA", "BUNDES", "LIGUE1", "SPL")
KMAX = 40
K = np.arange(KMAX + 1)
LGAMMA = np.array([math.lgamma(k + 1) for k in K])
LAM = np.linspace(-6.0, 9.0, 1501)  # log lambda grid
NUS = np.round(np.arange(0.70, 1.81, 0.02), 2)
_cache: dict[float, tuple] = {}


def table(nu: float):
    """(means, log normalisers) over the lambda grid, for turning a mean into the lambda that gives it."""
    if nu not in _cache:
        lp = LAM[:, None] * K[None, :] - nu * LGAMMA[None, :]
        z = np.logaddexp.reduce(lp, axis=1)
        _cache[nu] = ((np.exp(lp - z[:, None]) * K).sum(1), z)
    return _cache[nu]


def logpmf(mu: np.ndarray, nu: float) -> np.ndarray:
    """log P(k) for every mean in mu (rows) and k = 0..KMAX (columns), COM-Poisson with mean mu."""
    means, _ = table(nu)
    lam = np.interp(mu, means, LAM)
    lp = lam[:, None] * K[None, :] - nu * LGAMMA[None, :]
    return lp - np.logaddexp.reduce(lp, axis=1)[:, None]


def ll(mu, y, nu):
    return logpmf(mu, nu)[np.arange(len(y)), y.astype(int)]


def fit(mu, y) -> float:
    return float(max(NUS, key=lambda nu: ll(mu, y, nu).sum()))


def team(rows):
    return (np.array([v for r in rows for v in (r["mu_h"], r["mu_a"])]),
            np.array([v for r in rows for v in (r["y_h"], r["y_a"])]))


def main(db: str) -> int:
    rows = [r for s in (["2022-23", "2023-24"], UNTUNED) for r in cached_walk(db, s) if r["league"] in SIX]
    gains, pooled_gain, tot_gain, tests = [], [], [], []
    seasons = {}
    for s in UNTUNED:
        past = [r for r in rows if r["season"] < s]
        nu_all = fit(*team(past))
        nus = {}
        for lg in SIX:
            now = [r for r in rows if r["season"] == s and r["league"] == lg]
            old = [r for r in past if r["league"] == lg]
            nus[lg] = fit(*team(old))
            mu, y = team(now)
            base = ll(mu, y, 1.0)
            g = (ll(mu, y, nus[lg]) - base).reshape(-1, 2).sum(1)
            gains += g.tolist(); seasons.setdefault(s, []).extend(g.tolist())
            pooled_gain += (ll(mu, y, nu_all) - base).reshape(-1, 2).sum(1).tolist()
            tests += [(r, nus[lg], lg) for r in now]
            nu_t = fit(np.array([r["mu_h"] + r["mu_a"] for r in old]), np.array([r["y_h"] + r["y_a"] for r in old]))
            t, ty = np.array([r["mu_h"] + r["mu_a"] for r in now]), np.array([r["y_h"] + r["y_a"] for r in now])
            live = np.array([math.log(max(total_pmf(r)(int(v)), 1e-300)) for r, v in zip(now, ty, strict=True)])
            tot_gain += (ll(t, ty, nu_t) - live).tolist()
        print(f"{s}: nu fitted on earlier seasons " + "  ".join(f"{k} {v:.2f}" for k, v in nus.items()) +
              f"  | all {nu_all:.2f}")
    g = np.array(gains); lo, hi = boot_ci(g)
    by = {s: float(np.mean(v)) for s, v in seasons.items()}
    print(f"\nTeam rows, {len(g)} matches: {g.mean():+.4f} a match (95% {lo:+.4f} to {hi:+.4f}); " +
          "  ".join(f"{s} {v:+.4f}" for s, v in by.items()))
    for lg in SIX:
        x = [v for v, t in zip(gains, tests, strict=True) if t[2] == lg]
        print(f"  {lg:7s} {np.mean(x):+.4f} ({len(x)})")
    print(f"One nu for all leagues: {np.mean(pooled_gain):+.4f}")
    lo, hi = boot_ci(np.array(tot_gain))
    print(f"Match totals, same shape v the live one: {np.mean(tot_gain):+.4f} (95% {lo:+.4f} to {hi:+.4f})")
    print("\nTeam lines, projected Poisson / tighter shape / actual")
    mu = np.array([v for r, _, _ in tests for v in (r["mu_h"], r["mu_a"])])
    y = np.array([v for r, _, _ in tests for v in (r["y_h"], r["y_a"])])
    nu = np.repeat([t[1] for t in tests], 2)
    P1 = np.exp(logpmf(mu, 1.0)); P2 = np.zeros_like(P1)
    for v in np.unique(nu):
        P2[nu == v] = np.exp(logpmf(mu[nu == v], float(v)))
    for line in range(5):
        a, b = 1 - P1[:, :line + 1].sum(1), 1 - P2[:, :line + 1].sum(1)
        print(f"  {line + 1}+  {a.mean():.3f} / {b.mean():.3f} / {(y > line).mean():.3f}")
    ok = g.mean() >= BAR and all(v > 0 for v in by.values())
    print(f"\n{'PASS' if ok else 'FAIL'}: {g.mean():+.4f} a match against the +{BAR} bar"
          f"{'' if all(v > 0 for v in by.values()) else ', not better in every season'}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "cards.db"))
