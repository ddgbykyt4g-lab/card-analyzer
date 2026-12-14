#!/usr/bin/env python3
"""Post-freeze test 4 (agent/POST_FREEZE.md): early-season shrinkage, as a season-boundary weight.

  python review/test4_season_boundary.py [cards.db]

Fixed before running (14 Dec 2026). The model fits every effect on all past matches with a 120-day recency
half-life, so a new season's first games are weighed against last season's only through that decay. Candidate:
the same fit with every match from an earlier season than the one being predicted weighted B times its usual
weight. Two directions, both fixed in advance:
  B = 2    test 4 as listed: last season counts double, so a team's first ~10 games move it less.
  B = 0.5  the opposite, raised by Coventry (13 Dec: model 2.2 cards, season 1.1) and Motherwell (3.0 v 1.9):
           this season's form counts more.
It reweights the whole fit (league, referee and team effects); team effects are what move most. Walk-forward,
refit weekly, against the unchanged model on the same matches. Pass bar: +0.004 log-loss a match on match totals
on 2024-27 (the bar every post-freeze test uses); with two candidates, the winner must also gain in each untuned
season. Also reported: team-row Poisson log-loss, the first 10 matches of each team's season, teams the model
held above their season-to-date rate by more than half a card, and B = 0.25 and 4 (sensitivity, not chosen).
Read-only.
"""
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf import SKY, UNTUNED, boot_ci, connect, total_pmf  # noqa: E402
from glm_model import CardGLM, Data, GLMConfig  # noqa: E402

BAR = 0.004
CANDIDATES = (2.0, 0.5)
SENSITIVITY = (0.25, 4.0)


class BoundaryGLM(CardGLM):
    """CardGLM whose fit weights matches from seasons other than `current` by `boost`."""

    def __init__(self, data, cfg, boost, season_of):
        super().__init__(data, cfg)
        self.boost, self.season_of, self.current = boost, season_of, None

    def fit(self, train_matches, asof_day):
        if self.boost == 1.0 or self.current is None:
            return super().fit(train_matches, asof_day)
        old = self.season_of[train_matches] != self.current
        # team rows are laid out home, away per match, so each match's factor is repeated twice
        return self._fit_weighted(train_matches, asof_day, np.repeat(np.where(old, self.boost, 1.0), 2))

    def _fit_weighted(self, train_matches, asof_day, extra):
        d, cfg = self.d, self.cfg
        tr = np.column_stack([2 * train_matches, 2 * train_matches + 1]).ravel()
        X, y = d.design(tr), d.y[tr]
        w = 0.5 ** ((asof_day - d.day[tr // 2]) / cfg.half_life_days) * extra
        beta = self.beta.copy()
        if not beta[:d.o_home].any():
            for i in d.l_ix.values():
                m = d.lg[tr] == i
                beta[i] = math.log(max(y[m].mean(), 0.1)) if m.any() else 0.0
        for _ in range(cfg.iters):
            mu = np.exp(np.clip(X @ beta, -10, 5))
            g = X.T @ (w * (y - mu)) - self.pen * beta
            H = (X * (w * mu)[:, None]).T @ X + np.diag(self.pen)
            step = np.linalg.solve(H, g)
            beta += step
            if np.abs(step).max() < 1e-6:
                break
        self.beta = beta
        mu = np.exp(np.clip(X @ beta, -10, 5))
        mu_t, y_t, w_t = mu[0::2] + mu[1::2], y[0::2] + y[1::2], w[0::2]
        lg_t = d.lg[tr][0::2]
        self.size = {}
        for i in set(lg_t.tolist()):
            m = lg_t == i
            excess = np.sum(w_t[m] * ((y_t[m] - mu_t[m]) ** 2 - mu_t[m]))
            self.size[i] = float(np.sum(w_t[m] * mu_t[m] ** 2) / excess) if excess > 0 else None
        return self


def walk(d, seasons, boost, cfg=GLMConfig()):
    season_of = np.asarray(d.season)
    model = BoundaryGLM(d, cfg, boost, season_of)
    test = np.where(d.finished & np.isin(season_of, seasons))[0]
    weeks = (d.day[test] + 3) // 7
    out = {}
    for wk in sorted(set(weeks.tolist())):
        idx = test[weeks == wk]
        start = wk * 7 - 3
        train = np.where(d.finished & (d.day < start))[0]
        for season in sorted(set(season_of[idx].tolist())):  # a boundary week can hold two seasons' matches
            part = idx[season_of[idx] == season]
            model.current = season
            model.fit(train, start)
            mh, ma, sizes = model.predict(part)
            for j, i in enumerate(part):
                out[int(i)] = (float(mh[j]), float(ma[j]), sizes[j])
    return out


def ll_total(mh, ma, size, y):
    return math.log(max(total_pmf(dict(mu_h=mh, mu_a=ma, size=size))(int(y)), 1e-300))


def ll_pois(mu, k):
    return k * math.log(mu) - mu - math.lgamma(k + 1)


def context(d, idx):
    """For each test match: each team's matches so far this season and its season-to-date cards a match."""
    season_of = np.asarray(d.season)
    seen: dict[tuple, list] = {}
    order = np.argsort(d.day, kind="stable")
    ctx = {}
    for i in order:
        if not d.finished[i]:
            continue
        rows = []
        for side in (0, 1):
            key = (int(d.own[2 * i + side]), season_of[i])
            hist = seen.get(key, [])
            rows.append((len(hist), float(np.mean(hist)) if hist else None))
        ctx[int(i)] = rows
        for side in (0, 1):
            seen.setdefault((int(d.own[2 * i + side]), season_of[i]), []).append(float(d.y[2 * i + side]))
    return {i: ctx[i] for i in idx}


def main(db):
    con = connect(db)
    cfg = GLMConfig()
    d = Data(con, weights=SKY, fouls=cfg.fouls, fouls_prior=cfg.fouls_prior, half_life=cfg.half_life_days)
    season_of = np.asarray(d.season)
    base = walk(d, UNTUNED, 1.0)
    idx = sorted(base)
    ctx = context(d, idx)
    y_h = {i: float(d.y[2 * i]) for i in idx}
    y_a = {i: float(d.y[2 * i + 1]) for i in idx}

    def scores(pred):
        tot = np.array([ll_total(*pred[i], y_h[i] + y_a[i]) for i in idx])
        team = np.array([(ll_pois(pred[i][0], y_h[i]) + ll_pois(pred[i][1], y_a[i])) / 2 for i in idx])
        return tot, team

    b_tot, b_team = scores(base)
    seasons = np.array([season_of[i] for i in idx])
    early = np.array([min(c[0] for c in ctx[i]) < 10 for i in idx])
    print(f"Walk-forward {', '.join(UNTUNED)}: {len(idx)} matches. Gain = candidate minus unchanged model, log-loss a match.")
    results = {}
    for boost in CANDIDATES + SENSITIVITY:
        pred = walk(d, UNTUNED, boost)
        c_tot, c_team = scores(pred)
        g, gt = c_tot - b_tot, c_team - b_team
        lo, hi = boot_ci(g)
        per = {s: float(g[seasons == s].mean()) for s in UNTUNED}
        results[boost] = (float(g.mean()), lo, hi, per)
        tag = "candidate" if boost in CANDIDATES else "sensitivity"
        print(f"\nB = {boost:g} ({tag})")
        print(f"  match totals  {g.mean():+.4f} (95% {lo:+.4f} to {hi:+.4f})   by season "
              + "  ".join(f"{s} {v:+.4f}" for s, v in per.items()))
        print(f"  team rows     {gt.mean():+.4f}   first 10 matches of a team's season {g[early].mean():+.4f} "
              f"({early.sum()} matches), later {g[~early].mean():+.4f}")
        # the motivating case: the model well above a team's own season rate after 10+ games
        gap_rows = [(i, s) for i in idx for s in (0, 1)
                    if ctx[i][s][0] >= 10 and base[i][s] - ctx[i][s][1] > 0.5]
        if gap_rows:
            yv = np.array([y_h[i] if s == 0 else y_a[i] for i, s in gap_rows])
            bm = np.array([base[i][s] for i, s in gap_rows])
            cm = np.array([pred[i][s] for i, s in gap_rows])
            print(f"  teams held 0.5+ cards above their season rate (10+ games): {len(gap_rows)} team-matches, "
                  f"actual {yv.mean():.2f}, model {bm.mean():.2f}, candidate {cm.mean():.2f}")
    print()
    for boost in CANDIDATES:
        gain, lo, hi, per = results[boost]
        ok = gain >= BAR and all(v > 0 for v in per.values())
        print(f"B = {boost:g}: {'PASS' if ok else 'FAIL'} ({gain:+.4f} a match against the +{BAR} bar"
              f"{'' if all(v > 0 for v in per.values()) else ', not better in every season'})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "..", "cards.db")))
