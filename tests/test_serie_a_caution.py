"""Serie A caution (23 Nov 2026): an over there must still clear the +8% bar with the projection a little lower
(0.3 cards until 22 Dec 2026, 0.1 since)."""
import sys
from datetime import datetime, timezone
from types import SimpleNamespace

from conftest import ROOT

sys.path.insert(0, str(ROOT / "agent"))
from check_prices import price_block  # noqa: E402
from value_finder import make_pmf  # noqa: E402


class Proj:
    """Monza v Fiorentina, 23 Nov 2026: 3.95 cards projected, Monza 2.12, Fiorentina 1.83."""
    def price(self, fx, w):
        return SimpleNamespace(rating=3.95, pmf=make_pmf(3.95, None), scale=1.0,
                               detail=dict(model="glm", home_mu=2.12, away_mu=1.83, rho=0.05, distribution="Poisson"))


class Con:
    def execute(self, *a):
        return SimpleNamespace(fetchone=lambda: (0.26, 0.25, 0.49))   # Monza 26% to win: not a heavy underdog


def block(market, rows):
    return dict(market=market, rows=rows, when=datetime(2026, 11, 23, 16, 22, tzinfo=timezone.utc))


def verdicts(league, market, rows, monkeypatch):
    import check_prices
    monkeypatch.setattr(check_prices, "book_weights", lambda con, book: None)
    out = price_block(Con(), Proj(), {"match_id": 1, "league": league}, block(market, rows), "Sky Bet")
    return {r["line"]: r["verdict"] for r in out["rows"]}


def test_caution_blocks_a_thin_edge_in_serie_a_only(monkeypatch):
    # Monza 2+ (62.6% on 2.12 cards) at 1.70: +6.3% raw, under +5% with the projection 0.1 lower
    assert verdicts("SERIEA", "home", [(1.5, 1.70, 2.1)], monkeypatch)[1.5].startswith("pass: Serie A caution")
    assert verdicts("EPL", "home", [(1.5, 1.70, 2.1)], monkeypatch)[1.5] == "BET"
    v = verdicts("SERIEA", "total", [(3.5, 1.92, 1.8)], monkeypatch)
    assert v[3.5].startswith("pass: Serie A caution")
    assert verdicts("LALIGA", "total", [(3.5, 1.92, 1.8)], monkeypatch)[3.5] == "BET"


def test_monza_2plus_at_4_5_now_bets(monkeypatch):
    """Blocked at 0.3 (23 Nov 2026), a bet at 0.1."""
    assert verdicts("SERIEA", "home", [(1.5, 1.8, 20 / 23 + 1)], monkeypatch)[1.5] == "BET"


def test_a_big_enough_edge_still_bets_in_serie_a(monkeypatch):
    # Monza 2+ at 2.2: +40% on the model, still well over the bar with the projection shaded
    assert verdicts("SERIEA", "home", [(1.5, 2.2, None)], monkeypatch)[1.5] == "BET"
