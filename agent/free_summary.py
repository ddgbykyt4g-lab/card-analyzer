#!/usr/bin/env python3
"""Phone alert with the day's prices to beat: every match from price_sheet --json, one line each.

Each line gives the lowest Sky Bet odds worth taking per market (agent/price_card.py, check_prices.py's rules): the
match total, each team's own cards, and both teams. Sent by the daily run and the free Saturday run, so every match
can be checked by eye. DAY is the date the run is for: a Friday-night run lists Saturday's matches.
Usage: python agent/free_summary.py /tmp/sheet.json [settle report file] [--day YYYY-MM-DD]
Exit code 3 with nothing printed when --quiet is given and no match can be priced that day.
"""
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from market_odds import views  # noqa: E402
from price_card import NOT_ON_SKY, UNCONFIRMED, match_text  # noqa: E402

UK = ZoneInfo("Europe/London")
OVER_EV = 0.05  # +8% until 13 Dec 2026 (agent/check_prices.py)
MAX_CHARS = 9500  # notify.sh sends a long list as up to three alerts of 3,500


def main() -> int:
    args = sys.argv[1:]
    day = None
    quiet = "--quiet" in args
    args = [a for a in args if a != "--quiet"]
    if "--day" in args:
        i = args.index("--day")
        day = date.fromisoformat(args[i + 1])
        del args[i:i + 2]
    with open(args[0]) as f:
        sheet = json.load(f)
    today = day or datetime.now(UK).date()
    out, market = [], views()
    for m in sheet["matches"]:
        ko = datetime.strptime(m["kickoff_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).astimezone(UK)
        if ko.date() != today or m["projection"] is None or m.get("league") in NOT_ON_SKY:
            continue
        flags = (" PROV" if m["provisional"] else "") + (" THIN-REF" if m.get("thin_ref") else "") \
            + (" IF SKY LISTS IT" if m.get("league") in UNCONFIRMED else "")
        out.append(f"{ko:%H:%M} {m['fixture']} ({m['projection']['cards']:.1f}){flags}: {match_text(m, market)}")
    if quiet and not out:
        return 3
    when = "today" if today == datetime.now(UK).date() else f"{today:%A %d %b}"
    head = (f"{len(out)} matches {when}. Take a price only at these odds or longer (+{OVER_EV:.0%} value; * = half "
            "stake; shortest line that pays, one bet a match). Then send me the screenshot.")
    if any("✓" in row for row in out):
        head += " ✓ = another bookmaker already pays it (some count a red as two)."
    shown, size = [], len(head)
    for row in out:
        if size + len(row) + 1 > MAX_CHARS - 200:
            break
        shown.append(row); size += len(row.encode()) + 1
    body = [head] + shown if out else [f"No matches priced for {when}."]
    if len(shown) < len(out):
        body.append(f"+{len(out) - len(shown)} more in reports/latest.md")
    if len(args) > 1:
        lines = [l.strip() for l in open(args[1]) if l.strip().startswith("Your bets")]
        body += lines[:1]
    body.append("Full list in reports/latest.md. Nothing placed; team news not checked.")
    print("\n".join(body))
    return 0


if __name__ == "__main__":
    sys.exit(main())
