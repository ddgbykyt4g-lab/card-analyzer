#!/usr/bin/env python3
"""Post-freeze test 7 (agent/POST_FREEZE.md): the starting XI's own card record.

  python review/test7_lineups.py fetch [cards.db]   # ESPN line-ups, resumable, at the collector's ESPN throttle
  python review/test7_lineups.py score [cards.db]   # the walk-forward test

Fixed before running (14 Dec 2026, before any line-up was fetched).
Data: ESPN match summaries (the source the collector already uses for referees and card events; no new source),
every finished match of La Liga, Serie A, Bundesliga and Ligue 1 from 2023-24: the leagues whose matches all carry
an ESPN event id. Each player's starter flag, yellow and red cards, fouls committed. Cached in review/out/lineups.csv.
Feature: for each team in a match, XI = the sum over its 11 starters of each player's card rate per appearance,
from that player's earlier matches only (any team, these four leagues), recency-weighted with a 365-day half-life and
shrunk toward the league's per-appearance rate by 10 appearances' worth; entered as log(XI / league mean XI) for the
team's own row (its discipline) and the opponent's XI for provocation, two features, 0 where no line-up is known
(EPL, SPL, Greece, Belgium and matches before a team's first known line-up). Everything else as the live model.
Walk-forward, refit weekly, against the unchanged model on the same matches. Pass bar: +0.004 log-loss a match on
match totals, on these four leagues' 2024-27 matches (2023-24 only warms up the player rates), better in every season.
Also reported: team-row Poisson log-loss and the fitted coefficients.
Live use, if it passes, needs line-ups, which are confirmed about an hour before kickoff: prices would be checked then.
Read-only on cards.db.
"""
import csv
import json
import math
import os
import random
import sys
import time
import urllib.error
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wf import OUT, SKY, UNTUNED, boot_ci, connect, total_pmf  # noqa: E402
from collect_cards import ESPN_BASE, HOST_INTERVAL, LEAGUES  # noqa: E402
from glm_model import CardGLM, Data, GLMConfig  # noqa: E402

CODES = ("LALIGA", "SERIEA", "BUNDES", "LIGUE1")
SEASONS = ("2023-24", "2024-25", "2025-26", "2026-27")
CACHE = os.path.join(OUT, "lineups.csv")
FIELDS = ["event", "side", "athlete", "starter", "yellow", "red", "fouls"]
HALF_LIFE, PRIOR, BAR = 365.0, 10.0, 0.004
GAP = HOST_INTERVAL["site.api.espn.com"]


def events(con):
    rows = con.execute("""SELECT l.code, m.external_id, m.kickoff_utc FROM matches m JOIN seasons s USING (season_id)
                          JOIN leagues l USING (league_id) WHERE m.status = 'finished' AND m.external_id LIKE 'espn%'
                          AND l.code IN (?, ?, ?, ?) AND s.label IN (?, ?, ?, ?) ORDER BY m.kickoff_utc""",
                       (*CODES, *SEASONS)).fetchall()
    return [(code, ext.split(":", 1)[1]) for code, ext, _ in rows]


def stat(p, name):
    return next((s.get("value") or 0 for s in p.get("stats") or [] if s.get("name") == name), 0)


def parse(summary):
    out = []
    for team in summary.get("rosters") or []:
        for p in team.get("roster") or []:
            ath = (p.get("athlete") or {}).get("id")
            if not ath or not (p.get("starter") or p.get("subbedIn")):
                continue
            out.append(dict(side=team.get("homeAway"), athlete=ath, starter=int(bool(p.get("starter"))),
                            yellow=int(stat(p, "yellowCards")), red=int(stat(p, "redCards")),
                            fouls=int(stat(p, "foulsCommitted"))))
    return out


def fetch(db):
    os.makedirs(OUT, exist_ok=True)
    done = set()
    if os.path.exists(CACHE):
        with open(CACHE, newline="") as f:
            done = {r["event"] for r in csv.DictReader(f)}
    todo = [(c, e) for c, e in events(connect(db)) if e not in done]
    print(f"{len(done)} matches cached, {len(todo)} to fetch (about {len(todo) * (GAP + 1.25) / 3600:.1f} h)", flush=True)
    new = not os.path.exists(CACHE)
    with open(CACHE, "a", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        for n, (code, eid) in enumerate(todo, 1):
            url = f"{ESPN_BASE}/{LEAGUES[code]['espn_slug']}/summary?event={eid}"
            rows = None
            for attempt in range(3):
                time.sleep(GAP + random.uniform(0.5, 2.0))  # the collector's per-host gap, not lowered
                try:
                    with urllib.request.urlopen(url, timeout=30) as r:
                        rows = parse(json.load(r))
                    break
                except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                    print(f"  {eid}: {exc!r}, retry {attempt + 1}", flush=True)
                    time.sleep(10 * (attempt + 1))
            for r in rows or [dict(side="", athlete="", starter=0, yellow=0, red=0, fouls=0)]:  # empty: tried, none
                w.writerow(dict(r, event=eid))
            f.flush()
            if n % 100 == 0:
                print(f"  {n}/{len(todo)}", flush=True)
    return 0


def xi_features(d, con):
    """Two feature columns per team row: log(own XI / league mean), log(opponent XI / league mean)."""
    by_event: dict[str, list] = {}
    with open(CACHE, newline="") as f:
        for r in csv.DictReader(f):
            if r["athlete"]:
                by_event.setdefault(r["event"], []).append(r)
    ext = {mid: (e or "").split(":", 1)[-1] for mid, e in con.execute("SELECT match_id, external_id FROM matches")}
    feat = np.zeros((len(d.y), 2))
    hist: dict[str, list] = {}  # athlete -> [(day, cards)]
    league_hist: dict[str, list] = {}  # league -> [(day, cards per appearance)]
    xi_hist: dict[str, list] = {}  # league -> [(day, XI)]
    order = np.argsort(d.day, kind="stable")
    day_groups: dict[int, list] = {}
    for i in order:
        day_groups.setdefault(int(d.day[i]), []).append(int(i))
    for day in sorted(day_groups):
        today = []
        for i in day_groups[day]:
            rows = by_event.get(ext.get(int(d.match_id[i]), ""))
            if not rows or not d.finished[i]:
                continue
            lg = d.league[i]
            lh = league_hist.get(lg, [])
            wts = [0.5 ** ((day - dd) / HALF_LIFE) for dd, _ in lh]
            r0 = sum(w * c for w, (_, c) in zip(wts, lh, strict=True)) / sum(wts) if wts else 0.18
            xi = {}
            for side in ("home", "away"):
                starters = [r for r in rows if r["side"] == side and r["starter"] == "1"]
                if len(starters) < 10:
                    continue
                tot = 0.0
                for r in starters:
                    h = hist.get(r["athlete"], [])
                    w = [0.5 ** ((day - dd) / HALF_LIFE) for dd, _ in h]
                    cards = sum(wi * c for wi, (_, c) in zip(w, h, strict=True))
                    tot += (cards + PRIOR * r0) / (sum(w) + PRIOR)
                xi[side] = tot
            xh = xi_hist.get(lg, [])
            mean = (sum(x for _, x in xh[-400:]) / len(xh[-400:])) if xh else None
            if mean and len(xi) == 2:
                own = {s: math.log(xi[s] / mean) for s in xi}
                feat[2 * i] = (own["home"], own["away"])
                feat[2 * i + 1] = (own["away"], own["home"])
            today.append((i, lg, rows, xi))
        for i, lg, rows, xi in today:  # results enter the history only after the day's features are built
            for r in rows:
                c = int(r["yellow"]) + int(r["red"])
                hist.setdefault(r["athlete"], []).append((day, c))
                league_hist.setdefault(lg, []).append((day, c))
            for x in xi.values():
                xi_hist.setdefault(lg, []).append((day, x))
    return feat


def extend(d, cols):
    k = cols.shape[1]
    d.feat = np.column_stack([d.feat, cols])
    d.n_feat += k
    d.o_disc += k
    d.o_prov += k
    d.o_ref += k
    d.n_par += k
    return d


def walk(d, test, cfg=GLMConfig()):
    model = CardGLM(d, cfg)
    weeks = (d.day[test] + 3) // 7
    out = {}
    for wk in sorted(set(weeks.tolist())):
        idx = test[weeks == wk]
        start = wk * 7 - 3
        model.fit(np.where(d.finished & (d.day < start))[0], start)
        mh, ma, sizes = model.predict(idx)
        for j, i in enumerate(idx):
            out[int(i)] = (float(mh[j]), float(ma[j]), sizes[j])
    return out, model


def score(db):
    con = connect(db)
    cfg = GLMConfig()
    mk = lambda: Data(con, weights=SKY, fouls=cfg.fouls, fouls_prior=cfg.fouls_prior, half_life=cfg.half_life_days)  # noqa: E731
    base_d = mk()
    feat = xi_features(base_d, con)
    cand_d = extend(mk(), feat)
    season_of = np.asarray(base_d.season)
    league_of = np.asarray(base_d.league)
    test = np.where(base_d.finished & np.isin(season_of, UNTUNED) & np.isin(league_of, CODES))[0]
    has = np.array([feat[2 * i].any() for i in test])
    print(f"Test matches: {len(test)} ({has.sum()} with both line-ups scored)")
    base, _ = walk(base_d, test)
    cand, model = walk(cand_d, test)
    o = cand_d.o_feat + cand_d.n_feat - 2
    print(f"Coefficients (last fit): own XI {model.beta[o]:+.3f}, opponent XI {model.beta[o + 1]:+.3f} "
          f"(a log-rate per log-XI)")

    def ll_tot(p, i):
        return math.log(max(total_pmf(dict(mu_h=p[0], mu_a=p[1], size=p[2]))(int(base_d.y[2 * i] + base_d.y[2 * i + 1])), 1e-300))

    def ll_team(p, i):
        return sum(k * math.log(m) - m - math.lgamma(k + 1) for m, k in ((p[0], base_d.y[2 * i]), (p[1], base_d.y[2 * i + 1]))) / 2

    g = np.array([ll_tot(cand[i], i) - ll_tot(base[i], i) for i in test])
    gt = np.array([ll_team(cand[i], i) - ll_team(base[i], i) for i in test])
    lo, hi = boot_ci(g)
    seasons = season_of[test]
    per = {s: float(g[seasons == s].mean()) for s in UNTUNED}
    print(f"Match totals: {g.mean():+.4f} a match (95% {lo:+.4f} to {hi:+.4f}); by season "
          + "  ".join(f"{s} {v:+.4f}" for s, v in per.items()))
    print(f"With both line-ups: {g[has].mean():+.4f} ({has.sum()} matches); team rows {gt.mean():+.4f}")
    for code in CODES:
        m = league_of[test] == code
        print(f"  {code:7} {g[m].mean():+.4f} ({m.sum()} matches)")
    ok = g.mean() >= BAR and all(v > 0 for v in per.values())
    print(f"{'PASS' if ok else 'FAIL'}: {g.mean():+.4f} a match against the +{BAR} bar")
    return 0


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "score"
    db = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "cards.db")
    sys.exit({"fetch": fetch, "score": score}[cmd](db))
