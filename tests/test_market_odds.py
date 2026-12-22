"""Other bookmakers' card totals (agent/market_odds.py): matching, reading prices, and never leaking the key."""
import csv
import subprocess
import sys
from datetime import datetime, timezone

import pytest

from conftest import ROOT, finish

sys.path.insert(0, str(ROOT / "agent"))
import market_odds as mo  # noqa: E402

NOW = datetime(2026, 10, 10, 7, 0, tzinfo=timezone.utc)
EVENT = dict(id="e1", commence_time="2026-10-10T11:30:00Z", home_team="Arsenal", away_team="Leeds United")
ODDS = dict(EVENT, bookmakers=[
    dict(key="pinnacle", markets=[dict(key="alternate_totals_cards", outcomes=[
        dict(name="Over", point=4.5, price=2.10), dict(name="Under", point=4.5, price=1.80)])]),
    dict(key="betway", markets=[dict(key="h2h", outcomes=[]), dict(key="alternate_totals_cards", outcomes=[
        dict(name="Over", point=3.5, price=1.70), dict(name="Over", point=4.5, price=2.25)])])])


class FakeFeed:
    def __init__(self, odds=ODDS, left=400):
        self.odds, self.left, self.calls = odds, left, []

    def get(self, path, **query):
        self.calls.append(path)
        return [EVENT] if path.endswith("/events") else self.odds


class Proj:
    def __init__(self, *a):
        pass

    def price(self, fx, w):
        from types import SimpleNamespace
        return SimpleNamespace(rating=4.0 if w == mo.SKY else 4.2, detail=dict(distribution="Poisson"))


@pytest.fixture
def ready(db, monkeypatch):
    import sqlite3
    db.row_factory = sqlite3.Row
    monkeypatch.setattr(mo, "Projector", Proj)
    return db


def test_fetch_saves_prices_once_and_again_only_when_asked(ready, tmp_path):
    feed = FakeFeed()
    assert "1 matches" in mo.fetch(ready, feed, NOW, 20, tmp_path)
    rows = mo.read(tmp_path)
    assert [(r["book"], r["line"], r["over"], r["under"]) for r in rows] == [
        ("pinnacle", 4.5, 2.10, 1.80), ("betway", 3.5, 1.70, None), ("betway", 4.5, 2.25, None)]
    assert rows[0]["home"] == "Arsenal" and rows[0]["mu_model_red2"] == 4.2
    assert mo.fetch(ready, feed, NOW, 20, tmp_path) == "no match to fetch"
    mo.fetch(ready, feed, NOW, 20, tmp_path, only="arsenal v leeds")
    assert len([c for c in feed.calls if c.endswith("/odds")]) == 2


def test_nothing_is_saved_when_no_card_prices_are_up(ready, tmp_path):
    out = mo.fetch(ready, FakeFeed(dict(EVENT, bookmakers=[])), NOW, 20, tmp_path)
    assert "no card prices up yet: Arsenal v Leeds" in out and mo.read(tmp_path) == []


def test_the_reserve_of_credits_is_never_spent(ready, tmp_path):
    feed = FakeFeed(left=mo.RESERVE)
    assert "stopped" in mo.fetch(ready, feed, NOW, 20, tmp_path)
    assert not any(c.endswith("/odds") for c in feed.calls)


def test_events_pair_on_kickoff_and_a_clear_team():
    f = lambda h, a, ko="2026-10-10T15:00:00Z": dict(home=h, away=a, kickoff_utc=ko)
    e = lambda h, a: dict(commence_time="2026-10-10T15:00:00Z", home_team=h, away_team=a)
    fx = [f("Dundee", "St Mirren"), f("Falkirk", "Dundee United"), f("Milan", "Como"), f("Torino", "Inter")]
    assert mo.pair(e("Dundee FC", "St Mirren"), fx, {}) is fx[0]
    assert mo.pair(e("Falkirk F.C.", "Dundee United"), fx, {}) is fx[1]
    assert mo.pair(e("Torino", "Inter Milan"), fx, {}) is fx[3]
    assert mo.pair(e("Schalke 04", "Borussia Monchengladbach"), fx, {}) is None
    assert mo.pair(e("Dundee FC", "St Mirren"), [f("Dundee", "St Mirren", "2026-10-11T15:00:00Z")], {}) is None


@pytest.mark.parametrize("line", [3.5, 4.0, 4.25, 4.75])
def test_implied_mean_undoes_a_fair_price_on_any_kind_of_line(line):
    share = mo.over_share(4.3, None, line)
    assert mo.implied_mean(1 / share / 1.05, 1 / (1 - share) / 1.05, line, None) == pytest.approx(4.3, abs=1e-3)


def view(tmp_path, ready):
    mo.fetch(ready, FakeFeed(), NOW, 20, tmp_path)
    return mo.views(tmp_path)[("2026-10-10", "Arsenal", "Leeds")]


def test_view_uses_the_sharp_book_and_the_harsher_card_count(ready, tmp_path):
    v = view(tmp_path, ready)
    assert v["source"] == "Pinnacle" and v["low"] == pytest.approx(v["high"] * 4.0 / 4.2)
    assert v["best"] == {4: (1.70, "Betway"), 5: (2.25, "Betway")}  # Pinnacle isn't open to UK customers
    over, under = mo.fair(v, 4.5)
    assert over < (1 / 2.10) / (1 / 2.10 + 1 / 1.80) and over + under < 1


def test_exchange_odds_are_shown_after_commission():
    rows = [dict(book="betfair_ex_uk", line=4.5, over=3.0, under=1.45, size=None, mu_model=4.0, mu_model_red2=4.1, captured_at="x")]
    assert mo.view(rows)["best"][5][0] == pytest.approx(2.9)


def test_phone_text_ticks_a_price_that_beats_ours(ready, tmp_path):
    v = view(tmp_path, ready)
    text = mo.short_text(v, [dict(n=4, need=1.75), dict(n=5, need=2.20)])
    assert text.startswith("Elsewhere 4+ 7/10 Betway, 5+ 5/4 Betway ✓; Pinnacle expects")


def test_compare_shows_sky_against_the_market(ready, tmp_path):
    out = "\n".join(mo.compare(view(tmp_path, ready), [dict(line=4.5, over=2.0, under=1.8), dict(line=4.0, over=1.7, under=2)]))
    assert "Pinnacle expects" in out and "better over: 2.25 Betway" in out and "4.0" not in out.split("\n", 1)[1]


def test_experiment_b_scores_one_paper_bet_a_match(ready, tmp_path):
    mo.fetch(ready, FakeFeed(), NOW, 20, tmp_path)
    tid = ready.execute("SELECT market_id FROM markets WHERE code = 'TOTAL_CARDS'").fetchone()[0]
    for line, over in ((3.5, 2.4), (4.5, 3.5)):
        ready.execute("""INSERT INTO odds_snapshots (match_id, bookmaker_id, market_id, line, over_odds, captured_at)
                         VALUES (1, 1, ?, ?, ?, '2026-10-10T08:00:00Z')""", (tid, line, over))
    finish(ready, (3, 0, 0), (2, 0, 0))
    out = mo.score(ready, tmp_path)
    assert "1 of 50 matches" in out and "1 paper bets, 1 won" in out and "Too few to judge" in out


def test_the_key_never_reaches_an_error(monkeypatch):
    import urllib.error

    def fail(url, timeout):
        raise urllib.error.HTTPError(url, 401, "no", {}, None)

    monkeypatch.setattr(mo.urllib.request, "urlopen", fail)
    with pytest.raises(RuntimeError) as e:
        mo.Feed("sekret").get("sports/x/events")
    assert "sekret" not in str(e.value) and e.value.__suppress_context__


def test_a_quiet_day_still_checks_the_key(ready, monkeypatch, capsys):
    asked = []

    class Quiet(FakeFeed):
        def __init__(self, key):
            super().__init__(left=None)

        def get(self, path, **query):
            asked.append(path)
            self.left = 483
            return []

    path = ready.execute("PRAGMA database_list").fetchone()[2]
    monkeypatch.setattr(mo, "Feed", Quiet)
    monkeypatch.setenv("ODDS_API_KEY", "sekret")
    monkeypatch.setattr(sys, "argv", ["market_odds.py", "fetch", "--db", path, "--hours", "0.001"])
    assert mo.main() == 0
    out = capsys.readouterr().out
    assert asked == ["sports/"] and "key accepted, 483" in out and "sekret" not in out


def test_without_a_key_the_run_carries_on(tmp_path):
    r = subprocess.run([sys.executable, str(ROOT / "agent" / "market_odds.py"), "fetch"], capture_output=True, text=True,
                       env={"PATH": "/usr/bin"})
    assert r.returncode == 0 and "not set" in r.stdout


def test_saved_columns_are_stable(ready, tmp_path):
    mo.fetch(ready, FakeFeed(), NOW, 20, tmp_path)
    with open(tmp_path / "2026-10.csv", newline="") as f:
        assert csv.DictReader(f).fieldnames == mo.FIELDS
