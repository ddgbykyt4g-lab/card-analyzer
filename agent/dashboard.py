#!/usr/bin/env python3
"""Phone dashboard: writes a Markdown page (reports/latest.md) that the GitHub app renders.

Today's and tomorrow's matches from price_sheet --json with the lowest odds worth taking per market
(agent/price_card.py, check_prices.py's rules), plus your pending bets and track record from cards.db.
Usage: python agent/dashboard.py /tmp/sheet.json [cards.db] [health.txt] > reports/latest.md
"""
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from market_odds import views  # noqa: E402
from price_card import NOT_ON_SKY, UNCONFIRMED, elsewhere, lines, text  # noqa: E402

UK = ZoneInfo("Europe/London")
ISO = "%Y-%m-%dT%H:%M:%SZ"
OVER_EV = 0.05  # +8% until 13 Dec 2026 (agent/check_prices.py)
REPO = "https://github.com/ddgbykyt4g-lab/card-analyzer"


def uk(iso: str) -> datetime:
    return datetime.strptime(iso, ISO).replace(tzinfo=timezone.utc).astimezone(UK)


def money(x: float) -> str:
    return f"{'+' if x >= 0 else '-'}£{abs(x):.2f}"


def match_block(m: dict, market: dict | None = None) -> list[str]:
    ko = uk(m["kickoff_utc"])
    out = [f"### {ko:%H:%M} {m['fixture']} · {m['league']}"]
    if m["referee"]:
        ref = f"Ref: {m['referee']} ({m['ref_matches']} past matches)"
        out.append(ref + (" ⚠️ thin referee history" if m.get("thin_ref") else ""))
    else:
        out.append("⚠️ No referee yet: league average used")
    p = m["projection"]
    if p is None:
        return out + ["", f"Not priced: {m.get('skipped', 'not enough history')}", ""]
    home, away = m["fixture"].split(" v ", 1)
    split = f" ({home} {p['home_mu']:.1f}, {away} {p['away_mu']:.1f})" if "home_mu" in p else ""
    out += [f"Projected cards **{p['cards']:.1f}**{split}", ""]
    if m["league"] in NOT_ON_SKY:
        return out + ["Sky Bet has no card markets for this league.", ""]
    if m["league"] in UNCONFIRMED:
        out += ["Only if Sky Bet lists card markets for this match.", ""]
    names = dict(total="Match", home=home, away=away, each="Each team")
    rows = lines(m)
    if rows:
        out += ["| Cards | Take only at or above |", "|---|---|"]
        out += [f"| {names[k]} | {text(v)} |" for k, v in rows.items()]
    if extra := elsewhere(m, market):
        out += ["", f"{extra} (match total; ✓ = already pays our price; some count a red as two)"]
    return out + [""]


def bets_section(db: str) -> list[str]:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    rows = con.execute("""
        SELECT vb.bet_id, m.kickoff_utc, h.name || ' v ' || a.name, mk.code, vb.selection, o.line, vb.taken_odds,
               vb.stake, vb.result, vb.profit
        FROM value_bets vb JOIN odds_snapshots o USING (snapshot_id) JOIN markets mk ON mk.market_id = o.market_id
        JOIN matches m ON m.match_id = o.match_id
        JOIN teams h ON h.team_id = m.home_team_id JOIN teams a ON a.team_id = m.away_team_id
        WHERE vb.notes LIKE 'manual entry%' ORDER BY m.kickoff_utc DESC""").fetchall()
    con.close()
    market = {"TOTAL_CARDS": "match", "HOME_CARDS": "home team", "AWAY_CARDS": "away team",
              "EACH_TEAM_CARDS": "each team"}
    settled = [r for r in rows if r[8] not in ("pending", "void")]
    pending = [r for r in rows if r[8] == "pending"]
    staked = sum(r[7] for r in settled)
    profit = sum(r[9] or 0 for r in settled)
    won = sum(r[8] == "won" for r in settled)
    out = ["## Your bets", ""]
    if settled:
        roi = f"{profit / staked:+.0%}" if staked else "–"
        out.append(f"**{len(settled)} settled: {won} won, staked £{staked:.2f}, profit {money(profit)} ({roi})**")
        out.append("A few hundred settled bets are needed before this means much.")
    else:
        out.append("No settled bets yet.")
    out.append("")
    if pending:
        out += ["Pending:", ""]
        out += [f"- {uk(r[1]):%a %d %b} {r[2]}: {market.get(r[3], r[3])} {r[4]} {r[5]:g} @ {r[6]:.2f}, £{r[7]:g}"
                for r in pending]
        out.append("")
    recent = settled[:5]
    if recent:
        out += ["Latest results:", ""]
        out += [f"- {uk(r[1]):%d %b} {r[2]}: {market.get(r[3], r[3])} {r[4]} {r[5]:g} @ {r[6]:.2f} "
                f"→ **{r[8]}** ({money(r[9] or 0)})" for r in recent]
        out.append("")
    return out


def main() -> int:
    with open(sys.argv[1]) as f:
        sheet = json.load(f)
    db = sys.argv[2] if len(sys.argv) > 2 else "cards.db"
    made = uk(sheet["generated_at"])
    book = sheet.get("book", "Sky Bet")
    out = [f"# Card prices · {made:%a %d %b}", "",
           f"Updated {made:%H:%M} UK · priced for {book} · overs need +{OVER_EV:.0%} value. "
           "Team news not checked.", "",
           f"**[➕ Log a bet]({REPO}/actions/workflows/log-bet.yml)** (tap *Run workflow*)", ""]
    health = "OK"
    if len(sys.argv) > 3:
        with open(sys.argv[3]) as f:
            health = f.read().strip()
    if health != "OK":
        out += ["> ⚠️ **Data problem: check before betting**", ">"] + [f"> - {l}" for l in health.splitlines()] + [""]
    days, market = {}, views()
    for m in sheet["matches"]:
        days.setdefault(uk(m["kickoff_utc"]).date(), []).append(m)
    if not days:
        out += ["No matches in the next two days.", ""]
    for day, ms in sorted(days.items()):
        label = "Today" if day == made.date() else f"{day:%A %d %b}"
        out += [f"## {label}", ""]
        for m in ms:
            out += match_block(m, market)
    out += bets_section(db)
    out += ["---", "Odds shown are the **lowest worth taking**: take a price at or above them, skip anything "
            "below. Prefer the shortest line that pays, one bet a match. £10 flat; * means half stake (model under "
            "40%). Nothing here places bets."]
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
