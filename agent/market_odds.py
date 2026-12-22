#!/usr/bin/env python3
"""Other bookmakers' match-total card prices, beside Sky Bet's and the model's. For information: changes no verdict.

  python agent/market_odds.py fetch [--db cards.db] [--hours 20] [--match "Home v Away"]   # one credit a match
  python agent/market_odds.py show                                                          # the latest comparison
  python agent/market_odds.py score [--db cards.db]                                         # experiment B's read

Source: the-odds-api.com (user's go-ahead 22 Dec 2026; key in ODDS_API_KEY, never printed). It has no Sky Bet card
prices: those still come from screenshots. Free plan: 500 credits a month, one per match fetched, nothing when no
bookmaker has the market up. A match is fetched once unless --match asks again; RESERVE credits are always left.

Prices go to data/market/<YYYY-MM>.csv (not cards.db: no schema change, no clash with the workflows).
How they are read: the sharpest bookmaker's main line (Pinnacle, else Betfair Exchange, else the median of the rest)
with its margin removed gives the number of cards the market expects. Some bookmakers count a red as two and their
rules aren't confirmed, so the expectation is a range in Sky Bet's count: `low` if they do, `high` if they count as
Sky Bet does. Overs are judged on low and unders on high, so a price only looks good if it does on both readings.
"""
from __future__ import annotations

import argparse
import csv
import difflib
import json
import os
import sqlite3
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent"))
sys.path.insert(0, str(ROOT))
from value_finder import ISO, Config, Projector, Weights, make_pmf, side_probs  # noqa: E402

API = "https://api.the-odds-api.com/v4/"
MARKET = "alternate_totals_cards"
FOLDER = ROOT / "data" / "market"
SPORTS = {"EPL": "soccer_epl", "LALIGA": "soccer_spain_la_liga", "SERIEA": "soccer_italy_serie_a",
          "BUNDES": "soccer_germany_bundesliga", "LIGUE1": "soccer_france_ligue_one", "SPL": "soccer_spl"}
BOOKS = {"pinnacle": "Pinnacle", "betfair_ex_uk": "Betfair Exchange", "betway": "Betway", "unibet_uk": "Unibet",
         "virginbet": "Virgin Bet", "livescorebet": "LiveScore Bet", "paddypower": "Paddy Power",
         "williamhill": "William Hill", "betvictor": "BetVictor", "skybet": "Sky Bet"}  # ten cost one credit
SHARP = ("pinnacle", "betfair_ex_uk")
NO_UK = ("pinnacle",)            # a yardstick only: not open to UK customers
COMMISSION = {"betfair_ex_uk": 0.05}
MAX_MARGIN = 1.15                # a wider two-sided price says too little to read
RESERVE = 25
SKY, RED_TWO = Weights(1, 1, 1), Weights(1, 2, 2)
FIELDS = ["captured_at", "event_id", "league", "kickoff_utc", "home", "away", "book", "line", "over", "under",
          "mu_model", "mu_model_red2", "size"]


# ───────────────────────────── The feed ─────────────────────────────
class Feed:
    def __init__(self, key: str):
        self._key, self.left = key, None

    def get(self, path: str, **query):
        url = API + path + "?" + urllib.parse.urlencode(dict(query, apiKey=self._key))
        try:
            with urllib.request.urlopen(url, timeout=30) as r:
                left = r.headers.get("x-requests-remaining")
                self.left = int(float(left)) if left else self.left
                return json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"odds feed: HTTP {e.code} on {path}") from None  # never the URL: it holds the key
        except (OSError, ValueError) as e:
            raise RuntimeError(f"odds feed: {type(e).__name__} on {path}") from None


def names_match(a: str, b: str, aliases: dict[str, set[str]]) -> float:
    """How well two spellings of a team agree, 0 to 1. aliases: known spelling -> database names."""
    from collect_cards import norm
    if b in aliases.get(a, ()):
        return 1.0
    x, y = norm(a), norm(b)
    tx, ty = set(x.split()), set(y.split())
    if x == y or (tx and ty and (tx <= ty or ty <= tx)):
        return 1.0 if x == y else 0.9
    return difflib.SequenceMatcher(None, x, y).ratio()


def pair(event: dict, fixtures: list[dict], aliases: dict[str, set[str]]) -> dict | None:
    """Our fixture for a feed event: same kickoff (within 2 hours) and one team clearly the same, which is enough as a
    team plays once at a time; the other must not look like nobody. None if two fixtures fit equally well."""
    ko = datetime.strptime(event["commence_time"], ISO).replace(tzinfo=timezone.utc)
    scored = []
    for f in fixtures:
        if abs((datetime.strptime(f["kickoff_utc"], ISO).replace(tzinfo=timezone.utc) - ko).total_seconds()) > 7200:
            continue
        h, a = (names_match(event[f"{s}_team"], f[s], aliases) for s in ("home", "away"))
        if max(h, a) >= 0.85 and min(h, a) >= 0.25:
            scored.append((h + a, f))
    scored.sort(key=lambda s: -s[0])
    if not scored or (len(scored) > 1 and scored[0][0] - scored[1][0] < 0.1):
        return None
    return scored[0][1]


def parse(event: dict) -> list[dict]:
    """One row per bookmaker and line from an event's odds."""
    out = []
    for b in event.get("bookmakers", []):
        lines: dict[float, dict] = defaultdict(dict)
        for m in b["markets"]:
            if m["key"] != MARKET:
                continue
            for o in m["outcomes"]:
                if o.get("point") is not None and o["name"] in ("Over", "Under") and o["price"] > 1:
                    lines[float(o["point"])][o["name"].lower()] = float(o["price"])
        out += [dict(book=b["key"], line=line, over=p.get("over", ""), under=p.get("under", ""))
                for line, p in sorted(lines.items())]
    return out


def fetch(con: sqlite3.Connection, feed: Feed, now: datetime, hours: float, folder: Path = FOLDER,
          only: str | None = None) -> str:
    from price_sheet import fixtures
    todo = [dict(f) for f in fixtures(con, now, hours / 24) if f["league"] in SPORTS]
    if only:
        todo = [f for f in todo if only.lower() == f"{f['home']} v {f['away']}".lower()]
    else:
        have = {(r["kickoff_utc"][:10], r["home"], r["away"]) for r in read(folder)}
        todo = [f for f in todo if (f["kickoff_utc"][:10], f["home"], f["away"]) not in have]
    if not todo:
        return "no match to fetch"
    aliases = defaultdict(set)
    for alias, name in con.execute("""SELECT a.alias, t.name FROM name_aliases a JOIN teams t ON t.team_id = a.entity_id
                                      WHERE a.entity_type = 'team'"""):
        aliases[alias].add(name)
    projector, rows, empty, lost = None, [], [], []
    by_id = {f["match_id"]: f for f in fixtures(con, now, hours / 24)}
    for league in sorted({f["league"] for f in todo}):
        mine = [f for f in todo if f["league"] == league]
        events = feed.get(f"sports/{SPORTS[league]}/events", commenceTimeFrom=now.strftime(ISO),
                          commenceTimeTo=(now + timedelta(hours=hours + 2)).strftime(ISO))
        found = {}
        for e in events:
            if (f := pair(e, mine, aliases)) is not None:
                found[f["match_id"]] = e
        for f in mine:
            label = f"{f['home']} v {f['away']}"
            if f["match_id"] not in found:
                lost.append(label)
                continue
            if feed.left is not None and feed.left <= RESERVE:
                return finish(rows, folder, now, empty, lost, feed, "stopped: the month's free credits are nearly used")
            odds = parse(feed.get(f"sports/{SPORTS[league]}/events/{found[f['match_id']]['id']}/odds",
                                  bookmakers=",".join(BOOKS), markets=MARKET, oddsFormat="decimal"))
            if not odds:
                empty.append(label)
                continue
            projector = projector or Projector(con, Config(ref_fallback_league_avg=True), now)
            sky, two = (projector.price(by_id[f["match_id"]], w) for w in (SKY, RED_TWO))
            dist = sky.detail.get("distribution", "") if sky else ""
            rows += [dict(o, captured_at=now.strftime(ISO), event_id=found[f["match_id"]]["id"], league=league,
                          kickoff_utc=f["kickoff_utc"], home=f["home"], away=f["away"],
                          mu_model=round(sky.rating, 3) if sky else "", mu_model_red2=round(two.rating, 3) if two else "",
                          size=dist.split("=")[1] if dist.startswith("NB r=") else "") for o in odds]
    return finish(rows, folder, now, empty, lost, feed)


def finish(rows, folder: Path, now, empty, lost, feed, note: str = "") -> str:
    if rows:
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{now:%Y-%m}.csv"
        fresh = not path.exists()
        with open(path, "a", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            if fresh:
                w.writeheader()
            w.writerows(rows)
    out = [f"{len({(r['home'], r['away']) for r in rows})} matches with other bookmakers' card prices, {len(rows)} prices"]
    if empty:
        out.append(f"no card prices up yet: {', '.join(empty)}")
    if lost:
        out.append(f"not found on the feed: {', '.join(lost)}")
    if feed.left is not None:
        out.append(f"{feed.left} free credits left this month")
    return "; ".join(out + ([note] if note else []))


# ───────────────────────────── Reading the market ─────────────────────────────
def read(folder: Path = FOLDER) -> list[dict]:
    out = []
    for path in sorted(folder.glob("*.csv")) if folder.exists() else []:
        with open(path, newline="") as f:
            for r in csv.DictReader(f):
                r["line"] = float(r["line"])
                for k in ("over", "under", "mu_model", "mu_model_red2", "size"):
                    r[k] = float(r[k]) if r[k] else None
                out.append(r)
    return out


def over_share(mean: float, size: float | None, line: float) -> float:
    """The over's share of a margin-free two-sided price at this line: P(over) on a half line; whole lines push and
    quarter lines split the stake between their neighbours."""
    pmf = make_pmf(mean, size)
    parts = [line - 0.25, line + 0.25] if abs((line * 4) % 2 - 1) < 1e-9 else [line]
    probs = [(*side_probs(pmf, x, "over"), side_probs(pmf, x, "under")[0]) for x in parts]
    stake = len(parts) - sum(push for _, push, _ in probs)
    over, under = sum(o for o, _, _ in probs) / stake, sum(u for _, _, u in probs) / stake
    return over / (over + under)


def implied_mean(over: float, under: float, line: float, size: float | None) -> float:
    """The expected cards at which this two-sided price would be fair."""
    target = (1 / over) / (1 / over + 1 / under)
    lo, hi = 0.2, 15.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if over_share(mid, size, line) < target else (lo, mid)
    return (lo + hi) / 2


def view(rows: list[dict]) -> dict | None:
    """What the market expects in one match, from its rows of one fetch: dict(source, low, high, size, best).
    best: {n: (odds after any commission, bookmaker)} for "n or more" at bookmakers open to UK customers."""
    size = rows[0]["size"]
    means = {}
    for book in {r["book"] for r in rows}:
        two = [(abs(1 / r["over"] / (1 / r["over"] + 1 / r["under"]) - 0.5), r) for r in rows
               if r["book"] == book and r["over"] and r["under"] and 1 / r["over"] + 1 / r["under"] <= MAX_MARGIN]
        if two:
            r = min(two, key=lambda t: t[0])[1]
            means[book] = implied_mean(r["over"], r["under"], r["line"], size)
    source = next((b for b in SHARP if b in means), None)
    mean = means[source] if source else statistics.median(means.values()) if means else None
    best: dict[int, tuple[float, str]] = {}
    for r in rows:
        if r["over"] and r["book"] not in NO_UK and abs(r["line"] % 1 - 0.5) < 1e-9:
            odds = 1 + (r["over"] - 1) * (1 - COMMISSION.get(r["book"], 0))
            n = int(r["line"] + 0.5)
            if n not in best or odds > best[n][0]:
                best[n] = (odds, BOOKS.get(r["book"], r["book"]))
    if mean is None and not best:
        return None
    ratio = rows[0]["mu_model"] / rows[0]["mu_model_red2"] if rows[0]["mu_model"] and rows[0]["mu_model_red2"] else 1.0
    return dict(source=BOOKS.get(source, "other bookmakers") if mean else None, best=best, size=size,
                low=mean * min(ratio, 1.0) if mean else None, high=mean, captured_at=rows[0]["captured_at"],
                model=rows[0]["mu_model"])


def views(folder: Path = FOLDER, before: str | None = None) -> dict[tuple[str, str, str], dict]:
    """The latest view of every match, keyed (kickoff date, home, away)."""
    groups = defaultdict(lambda: defaultdict(list))
    for r in read(folder):
        if before is None or r["captured_at"] <= before:
            groups[(r["kickoff_utc"][:10], r["home"], r["away"])][r["captured_at"]].append(r)
    out = {k: view(g[max(g)]) for k, g in groups.items()}
    return {k: v for k, v in out.items() if v}


def fair(v: dict, line: float) -> tuple[float, float] | None:
    """(over, under) chances on Sky Bet's count, each on the reading that is harsher to it."""
    if v["low"] is None:
        return None
    return (side_probs(make_pmf(v["low"], v["size"]), line, "over")[0],
            side_probs(make_pmf(v["high"], v["size"]), line, "under")[0])


def short_text(v: dict, needs: list[dict]) -> str:
    """For the phone list: best over prices elsewhere on the lines the model lists, * where they beat its price."""
    from price_card import nearest
    cells = []
    for r in needs:
        if r["n"] in v["best"]:
            odds, book = v["best"][r["n"]]
            cells.append(f"{r['n']}+ {nearest(odds)} {book}{' ✓' if odds >= r['need'] - 1e-9 else ''}")
    out = f"Elsewhere {', '.join(cells)}" if cells else ""
    if v["high"]:
        out += f"{'; ' if out else ''}{v['source']} expects {v['high']:.1f}"
    return out


def compare(v: dict, rows: list[dict]) -> list[str]:
    """Under a Sky Bet match-total screen: its prices against the market. rows: dicts of line, over, under."""
    out = [f"  Other bookmakers ({v['captured_at'][5:16].replace('T', ' ')} UTC, for information): "
           + (f"{v['source']} expects {v['low']:.1f}-{v['high']:.1f} cards on Sky Bet's count, the model {v['model']:.1f}"
              if v["high"] and v["model"] else "no two-sided price to read")]
    for r in rows:
        f, cells = fair(v, r["line"]), []
        if abs(r["line"] % 1 - 0.5) > 1e-9:
            continue
        if f and r.get("over") and 0.15 <= f[0] <= 0.85:
            cells.append(f"over {r['over']:.2f}, market fair {1 / f[0]:.2f} ({f[0] * r['over'] - 1:+.0%})")
        if f and r.get("under") and 0.15 <= f[1] <= 0.85:
            cells.append(f"under {r['under']:.2f}, fair {1 / f[1]:.2f} ({f[1] * r['under'] - 1:+.0%})")
        n = int(r["line"] + 0.5)
        if cells and r.get("over") and n in v["best"] and v["best"][n][0] > r["over"] + 0.005:
            cells.append(f"better over: {v['best'][n][0]:.2f} {v['best'][n][1]}")
        if cells:
            out.append(f"    {r['line']:g}: " + "; ".join(cells))
    return out


# ───────────────────────────── Experiment B ─────────────────────────────
B_VALUE, B_MATCHES = 0.02, 50


def score(con: sqlite3.Connection, folder: Path = FOLDER) -> str:
    """Experiment B (review/EXPERIMENT_B.md): would Sky Bet prices that beat the market's fair price have paid?"""
    cards = {(d[:10], h, a): c for d, h, a, c in con.execute(
        """SELECT m.kickoff_utc, h.name, a.name, SUM(t.yellows + t.second_yellows + t.straight_reds)
           FROM matches m JOIN teams h ON h.team_id = m.home_team_id JOIN teams a ON a.team_id = m.away_team_id
           JOIN match_team_cards t USING (match_id) WHERE m.status = 'finished' GROUP BY m.match_id""")}
    sky = defaultdict(dict)
    for d, h, a, line, over, under, at in con.execute(
            """SELECT m.kickoff_utc, h.name, a.name, o.line, o.over_odds, o.under_odds, o.captured_at
               FROM odds_snapshots o JOIN bookmakers b USING (bookmaker_id) JOIN markets k USING (market_id)
               JOIN matches m ON m.match_id = o.match_id JOIN teams h ON h.team_id = m.home_team_id
               JOIN teams a ON a.team_id = m.away_team_id
               WHERE b.name = 'Sky Bet' AND k.code = 'TOTAL_CARDS' AND o.captured_at < m.kickoff_utc
               ORDER BY o.captured_at"""):
        sky[(d[:10], h, a)][line] = (over, under)
    bets, seen, error = [], 0, {"market": [], "model": []}
    for key, v in views(folder).items():
        if key not in cards or v["high"] is None:
            continue
        if v["model"]:
            error["market"].append((cards[key] - (v["low"] + v["high"]) / 2) ** 2)
            error["model"].append((cards[key] - v["model"]) ** 2)
        if key not in sky:
            continue
        seen += 1
        options = []
        for line, (over, under) in sky[key].items():
            if abs(line % 1 - 0.5) > 1e-9:
                continue
            po, pu = fair(v, line)
            if over and po >= 0.3 and po * over - 1 >= B_VALUE:
                options.append((po * over - 1, over if cards[key] > line else 0))
            if under and pu >= 0.3 and pu * under - 1 >= B_VALUE:
                options.append((pu * under - 1, under if cards[key] < line else 0))
        if options:
            bets.append(max(options)[1] - 1)  # one a match: the most value
    out = [f"Experiment B: {seen} of {B_MATCHES} matches with a Sky Bet total and a market price, finished"]
    if error["model"]:
        rmse = {k: (sum(x) / len(x)) ** 0.5 for k, x in error.items()}
        out.append(f"  typical miss on total cards, {len(error['model'])} matches: market {rmse['market']:.2f}, model {rmse['model']:.2f}")
    if bets:
        out.append(f"  Sky Bet prices {B_VALUE:.0%} or more over the market's fair price: {len(bets)} paper bets, "
                   f"{sum(b > 0 for b in bets)} won, {sum(bets):+.1f} units")
    if seen < B_MATCHES:
        out.append("  Too few to judge: no effect on real bets.")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("what", choices=("fetch", "show", "score"))
    ap.add_argument("--db", default=str(ROOT / "cards.db"))
    ap.add_argument("--hours", type=float, default=20)
    ap.add_argument("--match", help='fetch this one again, e.g. "Everton v Sunderland"')
    args = ap.parse_args()
    if args.what == "show":
        for (day, home, away), v in sorted(views().items())[-40:]:
            print(day, f"{home} v {away}: "
                  + (f"{v['source']} {v['low']:.1f}-{v['high']:.1f}, model {v['model'] or 0:.1f}" if v["high"] else "one-sided")
                  + " | " + ", ".join(f"{n}+ {o:.2f} {b}" for n, (o, b) in sorted(v["best"].items())))
        return 0
    con = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    if args.what == "score":
        print(score(con))
        return 0
    key = os.environ.get("ODDS_API_KEY", "").strip()
    if not key:
        print("ODDS_API_KEY not set: no comparison with other bookmakers this run")
        return 0
    feed = Feed(key)
    try:
        print(fetch(con, feed, datetime.now(timezone.utc), args.hours, only=args.match))
        if feed.left is None:  # nothing to fetch, so the key went unused: a free call shows whether it still works
            feed.get("sports/")
            print(f"key accepted, {feed.left} free credits left this month")
    except RuntimeError as e:  # information only: a feed problem must not fail the run
        print(f"WARNING {e}; carrying on without other bookmakers' prices")
    return 0


if __name__ == "__main__":
    sys.exit(main())
