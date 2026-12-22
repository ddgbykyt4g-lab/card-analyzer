"""review/rule_audit.py: each priced over lands in the group of the first shortlist rule that turns it away."""
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "review"))
from rule_audit import audit, group  # noqa: E402


def line(p, odds, side="total", ln=3.5, underdog=False, league="EPL", mu=4.0, mu_total=4.0, y=1.0, match_id=1):
    return dict(p=p, over_odds=odds, side=side, line=ln, underdog=underdog, league=league, mu=mu,
                mu_total=mu_total, y=y, match_id=match_id)


def test_groups_follow_the_rules_in_order():
    assert group(line(0.60, 1.90)) == "bet"                                          # +14%
    assert group(line(0.35, 3.50)) == "half_stake"                                   # +23%, model 30-40%
    assert group(line(0.28, 4.50)) == "tail"                                         # +26% but under 30%
    assert group(line(0.58, 1.90, side="away", ln=2.5, underdog=True)) == "underdog"
    assert group(line(0.58, 1.90, side="away", ln=1.5, underdog=True)) == "bet"     # 2+ is allowed
    assert group(line(0.55, 2.30, side="home", ln=2.5, mu=2.8)) == "big_edge"        # +26% on 3+
    assert group(line(0.57, 1.88)) == "bet"                                          # +7%: clears +5%
    assert group(line(0.55, 1.89)) == "near_miss"                                    # +4%
    assert group(line(0.50, 1.90)) is None                                           # -5%
    # Serie A: +6% on the raw model, below the bar with the projection 0.1 lower
    assert group(line(0.53, 2.00, league="SERIEA", mu=3.6)) == "serie_a"
    assert group(line(0.55, 2.00, league="SERIEA", mu=3.6)) == "bet"                 # +10% survives 0.1


def test_audit_counts_wins_and_flat_profit():
    rows = [line(0.55, 1.89, y=1.0, match_id=1), line(0.55, 1.89, y=0.0, match_id=2),
            line(0.50, 1.90, y=1.0, match_id=3)]                                     # the last is in no group
    a = audit(rows, __import__("numpy").random.default_rng(1))["near_miss"]
    assert a["n"] == 2 and a["matches"] == 2 and a["wins"] == 1
    assert abs(a["profit"] - (0.89 - 1) / 2) < 1e-9


def test_unders_scored_on_their_own_side():
    from rule_audit import is_under
    u = dict(line(0.40, 2.40, y=0.0, match_id=4), under_odds=2.30)                 # under p 0.60 x 2.30: +38%
    assert is_under(u)
    assert not is_under(dict(u, under_odds=1.70))                                    # +2%: below +5%
    assert not is_under(dict(u, p=0.65, under_odds=3.0))                             # model under 35%: tail
    assert not is_under(line(0.40, 2.40))                                            # no under price quoted
    a = audit([u, dict(u, y=1.0, match_id=5)], __import__("numpy").random.default_rng(1))["under"]
    assert a["n"] == 2 and a["wins"] == 1 and abs(a["profit"] - (2.30 - 1 - 1) / 2) < 1e-9
