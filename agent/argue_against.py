"""The numbers for arguing against a selection before it is called a bet (the /argue-against skill).

    python agent/argue_against.py --db cards.db "Elversberg v Hamburg" away 2.5 2.25 --model-p 0.475 --market-p 0.41

market is total, home or away; line is the over line (2.5 = 3+ cards); odds are decimal. Take --model-p and
--market-p from check_prices.py's row for the line. Read-only. Prints:
- the cushion: model probability minus the probability the odds need at the value bar. At or above 0 the line
  passes; its size is context, not a reason to turn a passing line down;
- the model's live calibration on lines it priced near the same probability (data/projections.csv);
- the market gap;
- the team's (and, for team lines, the opponent-facing) card record this season, and the referee's.
Of these only two can veto a line: a cushion below 0, and calibration that is firmly off (calibration_veto). The
market gap can't: a line only clears the bar when the model sits above Sky Bet's margin-free price by more than the
cushion, so "cushion must beat the market gap" (the rule from 20 to 22 Dec 2026) turned down every bet there is.
"""
from __future__ import annotations

import argparse
import csv
import math
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from glm_model import TEAM_SHAPE, team_tail  # noqa: E402

CARDS = "t.yellows + t.second_yellows + t.straight_reds"  # Sky Bet counting
VETO_LINES, VETO_SE = 100, 2.0


def needed_p(odds: float, bar: float = 0.05, push: float = 0.0) -> float:
    return (1 + bar - push) / odds


def team_over(mu: float, line: float, league: str | None = None) -> float:
    """One team over the line, with its league's card spread, as team lines are priced now (glm-v4.3)."""
    return team_tail(mu, line, "over", TEAM_SHAPE.get(league, 1.0))[0]


def pmf_over(pmf: list[float], line: float) -> float:
    return sum(p for i, p in enumerate(pmf) if i > line)


def actuals(con: sqlite3.Connection) -> dict[tuple[int, int], int]:
    return {(m, h): c for m, h, c in con.execute(
        f"SELECT t.match_id, t.is_home, {CARDS} FROM match_team_cards t JOIN matches m ON m.match_id = t.match_id "
        "WHERE m.status = 'finished'")}


def calibration(rows: list[dict], cards: dict[tuple[int, int], int], market: str, line: float, model_p: float,
                width: float = 0.05) -> dict:
    """Lines the model priced within `width` of model_p, latest projection before kickoff per match."""
    last: dict[str, dict] = {}
    for r in rows:
        if r["logged_at"] < r["kickoff_utc"]:
            last[r["match_id"]] = r
    n = hits = 0
    ps = 0.0
    for mid, r in last.items():
        m = int(mid)
        if market == "total":
            if (m, 1) not in cards or (m, 0) not in cards:
                continue
            p = pmf_over([float(x) for x in r["pmf"].split()], line)
            got = cards[(m, 1)] + cards[(m, 0)] > line
            sides = [(p, got)]
        else:
            sides = [(team_over(float(r["mu_home" if h else "mu_away"]), line, r.get("league")), cards[(m, h)] > line)
                     for h in (1, 0) if (m, h) in cards]
        for p, got in sides:
            if abs(p - model_p) <= width:
                n += 1
                hits += got
                ps += p
    if not n:
        return {"n": 0}
    rate, mean = hits / n, ps / n
    return {"n": n, "actual": rate, "model": mean, "shift": rate - mean, "se": math.sqrt(rate * (1 - rate) / n)}


def calibration_veto(cal: dict, model_p: float, need: float) -> bool:
    """Firm evidence the model runs high here: VETO_LINES+ lines, at least VETO_SE standard errors below the model
    (measured at the model's own rate, so 0 of 5 isn't "no error"), and the corrected probability misses the bar."""
    if cal["n"] < VETO_LINES:
        return False
    se = math.sqrt(cal["model"] * (1 - cal["model"]) / cal["n"])
    return cal["shift"] <= -VETO_SE * se and model_p + cal["shift"] < need


def find_match(con: sqlite3.Connection, fixture: str):
    home, away = (s.strip() for s in fixture.split(" v ", 1))
    return con.execute(
        """SELECT m.match_id, m.home_team_id, m.away_team_id, r.name, l.code, s.label FROM matches m
           JOIN teams h ON h.team_id = m.home_team_id JOIN teams a ON a.team_id = m.away_team_id
           JOIN seasons s ON s.season_id = m.season_id JOIN leagues l ON l.league_id = s.league_id
           LEFT JOIN referees r ON r.referee_id = m.referee_id
           WHERE h.name = ? AND a.name = ? ORDER BY m.status = 'finished', m.kickoff_utc DESC LIMIT 1""",
        (home, away)).fetchone()


def team_cards(con: sqlite3.Connection, team_id: int, season: str, against: bool = False) -> list[int]:
    """Cards the team got this season, or (against=True) the cards its opponents got."""
    side = "t.team_id != ?" if against else "t.team_id = ?"
    return [c for (c,) in con.execute(
        f"""SELECT {CARDS} FROM match_team_cards t JOIN matches m ON m.match_id = t.match_id
            JOIN seasons s ON s.season_id = m.season_id
            WHERE s.label = ? AND m.status = 'finished' AND {side}
              AND t.match_id IN (SELECT match_id FROM match_team_cards WHERE team_id = ?)
            ORDER BY m.kickoff_utc""", (season, team_id, team_id))]


def match_totals(con: sqlite3.Connection, team_id: int, season: str) -> list[int]:
    """Total cards in each of the team's matches this season."""
    return [c for (c,) in con.execute(
        f"""SELECT SUM({CARDS}) FROM match_team_cards t JOIN matches m ON m.match_id = t.match_id
            JOIN seasons s ON s.season_id = m.season_id
            WHERE s.label = ? AND m.status = 'finished'
              AND t.match_id IN (SELECT match_id FROM match_team_cards WHERE team_id = ?)
            GROUP BY m.match_id ORDER BY m.kickoff_utc""", (season, team_id))]


def match_cards(con: sqlite3.Connection, where: str, args: tuple) -> tuple[int, float]:
    n, total = con.execute(
        f"""SELECT COUNT(DISTINCT m.match_id), SUM({CARDS}) FROM matches m
            JOIN seasons s ON s.season_id = m.season_id JOIN leagues l ON l.league_id = s.league_id
            LEFT JOIN referees r ON r.referee_id = m.referee_id
            JOIN match_team_cards t ON t.match_id = m.match_id WHERE m.status = 'finished' AND {where}""",
        args).fetchone()
    return n, (total / n if n else float("nan"))


def record(name: str, xs: list[int], line: float) -> str:
    if not xs:
        return f"{name}: no matches this season"
    over = sum(x > line for x in xs)
    return (f"{name}: {sum(xs) / len(xs):.2f} a match, over {line} in {over} of {len(xs)} ({over / len(xs):.0%}); "
            f"last 6 {xs[-6:]}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--db", default="cards.db")
    ap.add_argument("--projections", default="data/projections.csv")
    ap.add_argument("fixture", help='"Home v Away" as the database names them')
    ap.add_argument("market", choices=("total", "home", "away"))
    ap.add_argument("line", type=float)
    ap.add_argument("odds", type=float, help="decimal odds offered")
    ap.add_argument("--model-p", type=float, required=True)
    ap.add_argument("--market-p", type=float, help="Sky Bet's margin-free probability (check_prices.py)")
    ap.add_argument("--push", type=float, default=0.0, help="push probability on whole-number lines")
    ap.add_argument("--bar", type=float, default=0.05)
    a = ap.parse_args(argv)

    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    m = find_match(con, a.fixture)
    if not m:
        print(f"No match '{a.fixture}' in {a.db}", file=sys.stderr)
        return 1
    match_id, home_id, away_id, referee, code, season = m

    need = needed_p(a.odds, a.bar, a.push)
    cushion = a.model_p - need
    print(f"{a.fixture} · {a.market} over {a.line} @ {a.odds:.2f} · {code} {season}")
    print(f"Cushion: model {a.model_p:.1%}, needs {need:.1%} at +{a.bar:.0%} -> {cushion * 100:+.1f} pts "
          f"(value {a.model_p * a.odds - 1 + a.push:+.1%}){'' if cushion >= 0 else ' VETO: below the bar'}")

    with open(a.projections, newline="") as f:
        rows = list(csv.DictReader(f))
    cal = calibration(rows, actuals(con), a.market, a.line, a.model_p)
    if cal["n"]:
        kind = "match total" if a.market == "total" else "team (home and away)"
        print(f"Calibration: {cal['n']} {kind} lines the model priced {a.model_p - 0.05:.0%}-{a.model_p + 0.05:.0%}:"
              f" actual {cal['actual']:.1%}, model {cal['model']:.1%}, shift {cal['shift'] * 100:+.1f} pts "
              f"(± {cal['se'] * 100:.1f})")
        if calibration_veto(cal, a.model_p, need):
            print(f"  VETO: firmly off, and corrected to {a.model_p + cal['shift']:.1%} it misses the bar")
        else:
            print(f"  no veto (needs {VETO_LINES}+ lines, {VETO_SE:g}+ standard errors low, and a miss once corrected)")
    else:
        print("Calibration: no logged lines near this probability yet")
    if a.market_p is not None:
        gap = a.model_p - a.market_p
        print(f"Market: Sky Bet {a.market_p:.1%}, model {gap * 100:+.1f} pts from it (context, not a veto)")

    if a.market == "total":
        print(record("Home team's matches", match_totals(con, home_id, season), a.line))
        print(record("Away team's matches", match_totals(con, away_id, season), a.line))
    else:
        team, opp = (home_id, away_id) if a.market == "home" else (away_id, home_id)
        print(record("Team this season", team_cards(con, team, season), a.line))
        print(record("Opponent's opponents", team_cards(con, opp, season, against=True), a.line))

    n_l, avg_l = match_cards(con, "l.code = ? AND s.label = ?", (code, season))
    if referee:
        n_s, avg_s = match_cards(con, "r.name = ? AND s.label = ?", (referee, season))
        n_a, avg_a = match_cards(con, "r.name = ?", (referee,))
        print(f"Referee {referee}: {avg_s:.2f} a match this season ({n_s}), {avg_a:.2f} long-run ({n_a}); "
              f"league {avg_l:.2f}")
    else:
        print(f"Referee: not appointed (league {avg_l:.2f})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
