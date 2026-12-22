"""The lowest odds worth taking on every card line of a match, from price_sheet --json, under check_prices.py's rules.

Used by the phone alert (free_summary.py) and the dashboard (dashboard.py), so any match can be checked against Sky
Bet's screen without a screenshot. A line is listed when the model gives it 30-85%; the odds are what it needs for
+5% value, after the Serie A caution. Heavy underdogs' 3+ lines are left out, as are unders. Rules live in
check_prices.py: change them there. Odds are rounded UP to the next price Sky Bet shows, so the list never says
"take it" below the bar.
"""
from __future__ import annotations

import sys
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_prices import (FULL_STAKE_P, LONG_TEAM_LINE, OVER_EV, SHADE_LEAGUES, TAIL_P, UNDERDOG_P)  # noqa: E402
from glm_model import each_team_over, team_tail  # noqa: E402
from value_finder import make_pmf, side_probs  # noqa: E402

NOT_ON_SKY = ("GREEK",)   # Sky Bet has no card markets there; Belgium is unconfirmed, so it's listed and marked
UNCONFIRMED = ("BELG",)
MAX_P = 0.85              # shorter than about 1/4: nothing to win
LADDER = """1/5 2/9 1/4 2/7 3/10 1/3 4/11 2/5 4/9 1/2 8/15 4/7 6/10 4/6 7/10 8/11 4/5 5/6 20/23 10/11 19/20 1/1
21/20 11/10 23/20 6/5 5/4 13/10 11/8 7/5 6/4 8/5 17/10 7/4 9/5 15/8 19/10 2/1 21/10 11/5 9/4 12/5 5/2 13/5 27/10 14/5
29/10 3/1 10/3 7/2 4/1""".split()


def fraction(decimal: float) -> str:
    """The first price on Sky Bet's ladder that pays at least this."""
    return next((f for f in LADDER if 1 + float(Fraction(f)) >= decimal - 1e-9), f"{decimal:.2f}")


def nearest(decimal: float) -> str:
    """Another bookmaker's odds as the closest everyday fraction, or as a decimal when none is within 0.02."""
    f = min(LADDER, key=lambda x: abs(1 + float(Fraction(x)) - decimal))
    return f if abs(1 + float(Fraction(f)) - decimal) <= 0.02 else f"{decimal:.2f}"


def lines(m: dict) -> dict[str, list[dict]]:
    """{'total' | 'home' | 'away' | 'each': [dict(n=5, p, need, half)]} for one match of the sheet; n is "n or more"."""
    p = m.get("projection")
    if not p or p.get("model") != "glm" or m["league"] in NOT_ON_SKY:
        return {}
    mu, h, a = p["cards"], p["home_mu"], p["away_mu"]
    dist = p.get("distribution", "")
    size = float(dist.split("=")[1]) if dist.startswith("NB r=") else None
    cut = SHADE_LEAGUES.get(m["league"], 0)
    factor = (mu - cut) / mu if mu > cut else 1.0
    shape, rho = p.get("shape", 1.0), p.get("rho", 0.0)
    win = m.get("p_win") or (None, None)

    def total(f, line):
        return side_probs(make_pmf(mu * f, size), line, "over")[0]

    markets = {"total": (total, range(2, 9)),
               "home": (lambda f, line: team_tail(h * f, line, "over", shape)[0], range(1, 5)),
               "away": (lambda f, line: team_tail(a * f, line, "over", shape)[0], range(1, 5)),
               "each": (lambda f, line: each_team_over(h * f, a * f, rho, line), range(1, 4))}
    out = {}
    for market, (prob, counts) in markets.items():
        p_win = {"home": win[0], "away": win[1]}.get(market)
        rows = []
        for n in counts:
            line = n - 0.5
            q = prob(1.0, line)
            if not TAIL_P <= q <= MAX_P:
                continue
            if p_win is not None and p_win < UNDERDOG_P and line >= LONG_TEAM_LINE:
                continue
            rows.append(dict(n=n, p=q, need=(1 + OVER_EV) / prob(factor, line), half=q < FULL_STAKE_P))
        if rows:
            out[market] = rows
    return out


def text(rows: list[dict]) -> str:
    """'4+ 8/11, 5+ 7/5, 6+ 13/5*' (* = half stake)."""
    return ", ".join(f"{r['n']}+ {fraction(r['need'])}{'*' if r['half'] else ''}" for r in rows)


def elsewhere(m: dict, market: dict | None) -> str:
    """Other bookmakers on this match's total (agent/market_odds.py views()), or '' when there's nothing."""
    from market_odds import short_text
    v = (market or {}).get((m["kickoff_utc"][:10], *m["fixture"].split(" v ", 1)))
    return short_text(v, lines(m).get("total", [])) if v else ""


def match_text(m: dict, market: dict | None = None) -> str:
    """One match on one line, for the phone alert."""
    home, away = m["fixture"].split(" v ", 1)
    names = dict(total="Match", home=home, away=away, each="Each team")
    cells = [f"{names[k]} {text(v)}" for k, v in lines(m).items()]
    return " | ".join(cells + ([extra] if (extra := elsewhere(m, market)) else []))
