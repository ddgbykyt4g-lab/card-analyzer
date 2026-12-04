#!/usr/bin/env python3
"""Post-freeze test 3b (agent/POST_FREEZE.md): a season-to-date league level.

  python review/test3b_season_level.py [cards.db]

Fixed before running (4 Dec 2026). Test 3 (a 30-day, 30-match-prior correction) failed on 22 Nov. Since then the
live log's league gaps held up (EPL +0.53, La Liga +0.62, Serie A -0.41 cards a match on 70-80 matches each, about
2-2.5 standard errors), and the Serie A caution already applies a season-level shade by hand. Candidate: the fitted
model unchanged, each league's projections multiplied by its actual over fitted cards on the CURRENT SEASON's
training matches only (no recency weighting), shrunk toward 1 by PRIOR matches' worth of evidence. Walk-forward,
refit weekly, against the unchanged model on the same matches. Pass bar: +0.004 log-loss a match on 2024-27.
Also reported: 2026-27 bias by league before and after, and a sensitivity table (reported, not used to choose).
Read-only.
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf import SKY, TUNED, UNTUNED, boot_ci, connect, total_pmf  # noqa: E402
from glm_model import CardGLM, Data, GLMConfig  # noqa: E402

PRIOR = 60.0
BAR = 0.004


def walk(con, seasons, priors, cfg=GLMConfig()):
    d = Data(con, weights=SKY, fouls=cfg.fouls, fouls_prior=cfg.fouls_prior, half_life=cfg.half_life_days)
    model = CardGLM(d, cfg)
    season_of = np.asarray(d.season)
    test = np.where(d.finished & np.isin(season_of, seasons))[0]
    weeks = (d.day[test] + 3) // 7
    out = []
    for wk in sorted(set(weeks.tolist())):
        idx = test[weeks == wk]
        start = wk * 7 - 3
        train = np.where(d.finished & (d.day < start))[0]
        model.fit(train, start)
        th, ta, _ = model.predict(train)
        fit_t, y_t = th + ta, d.y[2 * train] + d.y[2 * train + 1]
        lg_t, se_t = d.lg[2 * train], season_of[train]
        mh, ma, sizes = model.predict(idx)
        for j, i in enumerate(idx):
            lg, season = int(d.lg[2 * i]), season_of[i]
            m = (lg_t == lg) & (se_t == season)
            n, fit, y = int(m.sum()), float(fit_t[m].sum()), float(y_t[m].sum())
            fac = {p: ((y / fit if fit > 0 else 1.0) * n + p) / (n + p) for p in priors}
            out.append(dict(league=d.league[i], season=season, mu=float(mh[j] + ma[j]), size=sizes[j],
                            y=float(d.y[2 * i] + d.y[2 * i + 1]), n_season=n, fac=fac))
    return out


def ll(mu, size, y):
    return math.log(max(total_pmf(dict(mu_h=mu / 2, mu_a=mu / 2, size=size))(int(y)), 1e-300))


def gain(rows, p):
    g = np.array([ll(r["mu"] * r["fac"][p], r["size"], r["y"]) - ll(r["mu"], r["size"], r["y"]) for r in rows])
    lo, hi = boot_ci(g)
    return g.mean(), lo, hi


def main(db):
    priors = [PRIOR, 20.0, 40.0, 100.0, 200.0]
    rows = walk(connect(db), TUNED + UNTUNED, priors)
    print(f"Test 3b, season-to-date league level, prior {PRIOR:.0f} matches (fixed in advance)")
    for name, ss in (("tuned 2022-24", TUNED), ("untuned 2024-27", UNTUNED)) + tuple((s, [s]) for s in UNTUNED):
        g, lo, hi = gain([r for r in rows if r["season"] in ss], PRIOR)
        print(f"  {name:16s} {g:+.4f} ({lo:+.4f} to {hi:+.4f})")
    g, _, _ = gain([r for r in rows if r["season"] in UNTUNED], PRIOR)
    print(f"  -> {'PASS' if g >= BAR else 'FAIL'} against the +{BAR} bar")
    print("\n  2026-27 bias by league (actual minus projected cards a match), current -> candidate:")
    cur = [r for r in rows if r["season"] == "2026-27"]
    for lg in sorted({r["league"] for r in cur}):
        rr = [r for r in cur if r["league"] == lg]
        y = np.mean([r["y"] for r in rr])
        b = np.mean([r["mu"] for r in rr])
        c = np.mean([r["mu"] * r["fac"][PRIOR] for r in rr])
        resid = np.array([r["y"] - r["mu"] for r in rr])
        print(f"    {lg:7s} n={len(rr):3d}  {y - b:+.2f} (se {resid.std() / math.sqrt(len(rr)):.2f})  ->  {y - c:+.2f}")
    print("\n  Sensitivity, untuned 2024-27 (reported, not used to choose):")
    for p in priors:
        g, lo, hi = gain([r for r in rows if r["season"] in UNTUNED], p)
        print(f"    prior {p:5.0f}: {g:+.4f} ({lo:+.4f} to {hi:+.4f})")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "cards.db")
