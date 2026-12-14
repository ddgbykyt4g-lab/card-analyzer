#!/usr/bin/env python3
"""Records bookmaker card prices read off screenshots into odds_snapshots, so the model can later be
compared with the market on every logged match, bet on or not.

Input file, one block per screen:
    @ 2026-10-24 10:28 | Valencia v Villarreal | total        (UK time | fixture | total, home, away or each)
    3.5 1/8 4/1          line, over odds, under odds ("-" where a price is missing)
    4+ 2/5               "4 or more cards" screens: over-only, stored as line 3.5
    2+ 15/8              in an "each" block: each team 2 or more cards (line 1.5)
Odds are fractional or decimal. Re-running a file is harmless (duplicates are ignored).
A block whose match can't be found within 7 days of its time, or that is timed after kickoff, is skipped
with a SKIPPED line; the rest of the file is still loaded.
Usage: python agent/log_prices.py --db cards.db prices.txt [--book "Sky Bet"]
"""
import argparse
import os
import re
import sqlite3
import sys
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from collect_cards import DB  # noqa: E402
from price_sheet import MARKETS, find_match, parse_odds  # noqa: E402
from value_finder import ISO  # noqa: E402

UK = ZoneInfo("Europe/London")
DAYS_AHEAD = 7  # how far after the screenshot the match may be (check_prices and experiment A's pick: 7)
HEADER = re.compile(r"^@\s*(?P<when>\d{4}-\d\d-\d\d \d\d:\d\d)\s*\|\s*(?P<home>.+?)\s+v\s+(?P<away>.+?)\s*\|\s*"
                    r"(?P<market>total|home|away|each)\s*$", re.I)


def parse_price(text: str) -> float | None:
    if text.strip() in ("-", ""):
        return None
    odds = parse_odds(text.strip())
    if not odds > 1:  # also catches nan: decimal odds of 1 or less can't be a price
        raise ValueError(f"odds {text.strip()!r} aren't a price: decimal odds must exceed 1")
    return odds


def parse_row(text: str) -> tuple[float, float | None, float | None]:
    """'3.5 1/8 4/1' -> (3.5, 1.125, 5.0); '4+ 2/5' -> (3.5, 1.4, None)."""
    parts = text.split()
    if len(parts) > (2 if parts[0].endswith("+") else 3):
        raise ValueError(f"{len(parts)} fields: a row is a line then the over (and under) price")
    if parts[0].endswith("+"):
        return int(parts[0][:-1]) - 0.5, parse_price(parts[1]), None
    return float(parts[0]), parse_price(parts[1]), parse_price(parts[2]) if len(parts) > 2 else None


def parse_file(text: str, errors: list[str] | None = None) -> list[dict]:
    """The file's blocks. A line that can't be read raises SystemExit naming it, unless `errors` is given: then the
    problem is appended there and only that block is dropped, so one typo doesn't stop the rest of the month loading.
    A mistyped header drops the rows under it too: they must never land on the block above."""
    blocks, cur, bad = [], None, False

    def fail(n: int, raw: str, why: str) -> None:
        msg = f"line {n}: {why}: {raw.strip()!r}"
        if errors is None:
            raise SystemExit(msg)
        errors.append(msg)

    for n, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        if m := HEADER.match(line):
            try:
                when = datetime.strptime(m["when"], "%Y-%m-%d %H:%M").replace(tzinfo=UK).astimezone(timezone.utc)
            except ValueError as exc:
                fail(n, raw, f"bad date ({exc})")
                cur, bad = None, True
                continue
            cur = dict(when=when, home=m["home"].strip(), away=m["away"].strip(), market=m["market"].lower(), rows=[])
            blocks.append(cur)
            bad = False
        elif line.startswith("@"):
            fail(n, raw, "header not understood (expected '@ YYYY-MM-DD HH:MM | Home v Away | total|home|away|each')")
            cur, bad = None, True
        elif bad:
            continue  # rows of a block already reported
        elif cur is None:
            fail(n, raw, "price row before any '@ ...' header")
            bad = True
        else:
            try:
                cur["rows"].append(parse_row(line))
            except (ValueError, IndexError, ZeroDivisionError) as exc:
                fail(n, raw, f"row not understood ({exc})")
                blocks.remove(cur)
                cur, bad = None, True
    return blocks


def market_id(con: sqlite3.Connection, kind: str) -> int:
    m = MARKETS[kind]
    con.execute("INSERT OR IGNORE INTO markets (code, unit, scope, period) VALUES (?, ?, ?, ?)",
                (m["code"], m["unit"], m["scope"], m["period"]))
    return con.execute("SELECT market_id FROM markets WHERE code = ?", (m["code"],)).fetchone()[0]


def log_blocks(db: DB, blocks: list[dict], book: str) -> int:
    con = db.con
    con.execute("INSERT OR IGNORE INTO bookmakers (name) VALUES (?)", (book,))
    book_id = con.execute("SELECT bookmaker_id FROM bookmakers WHERE name = ?", (book,)).fetchone()[0]
    added = 0
    for b in blocks:
        try:  # one block that can't be placed (a typo, a postponed match) mustn't stop the rest of the file
            fx = find_match(db, dict(home=b["home"], away=b["away"]), b["when"], DAYS_AHEAD, b["when"])
        except SystemExit as exc:
            print(f"SKIPPED {b['home']} v {b['away']} {b['market']} at {b['when']:%Y-%m-%d %H:%M} UTC: {exc}")
            continue
        if fx["kickoff_utc"] <= b["when"].strftime(ISO):
            print(f"SKIPPED {fx['home']} v {fx['away']}: kicked off before {b['when']:%Y-%m-%d %H:%M} UTC")
            continue
        mid = market_id(con, b["market"])
        for line, over, under in b["rows"]:
            if over is None and under is None:
                continue
            cur = con.execute("""INSERT OR IGNORE INTO odds_snapshots
                                 (match_id, bookmaker_id, market_id, line, over_odds, under_odds, captured_at)
                                 VALUES (?, ?, ?, ?, ?, ?, ?)""",
                              (fx["match_id"], book_id, mid, line, over, under, b["when"].strftime(ISO)))
            added += cur.rowcount
        print(f"{fx['home']} v {fx['away']} {b['market']}: {len(b['rows'])} lines at {b['when']:%Y-%m-%d %H:%M} UTC")
    con.commit()
    return added


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("file")
    ap.add_argument("--db", default="cards.db")
    ap.add_argument("--book", default="Sky Bet")
    args = ap.parse_args()
    db = DB(args.db, None)
    db.con.row_factory = sqlite3.Row
    with open(args.file) as f:
        errors: list[str] = []
        blocks = parse_file(f.read(), errors)
    for e in errors:
        print(f"ERROR {args.file} {e} (block not loaded)", file=sys.stderr)
    added = log_blocks(db, blocks, args.book)
    print(f"{added} new price rows")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
