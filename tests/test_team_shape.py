"""Post-freeze test 8, live from glm-v4.3: one team's cards are tighter around the projection than Poisson."""
import math
import sys

import pytest

from conftest import ROOT

sys.path.insert(0, str(ROOT / "agent"))
from glm_model import TEAM_SHAPE, team_pmf, team_tail  # noqa: E402
from price_sheet import poisson_tail  # noqa: E402


@pytest.mark.parametrize("mu", [0.4, 1.5, 2.6, 4.0])
@pytest.mark.parametrize("nu", [1.0, 1.1, 1.32])
def test_shape_keeps_the_projected_mean(mu, nu):
    p = team_pmf(mu, nu)
    assert sum(p) == pytest.approx(1) and sum(k * x for k, x in enumerate(p)) == pytest.approx(mu, abs=1e-6)


def test_shape_one_is_poisson():
    for line in (0.5, 1.5, 2.0, 3.5):
        assert team_tail(2.1, line, "over", 1.0) == pytest.approx(poisson_tail(2.1, line, "over"))


def test_tighter_shape_lifts_two_plus_and_cuts_four_plus():
    p = lambda line, nu: team_tail(2.2, line, "over", nu)[0]
    assert p(1.5, 1.24) > p(1.5, 1.0) and p(3.5, 1.24) < p(3.5, 1.0)
    over, push = team_tail(2.2, 2.0, "over", 1.24)
    assert over + push + team_tail(2.2, 2.0, "under", 1.24)[0] == pytest.approx(1)


def test_untested_leagues_stay_poisson_and_a_zero_projection_is_safe():
    assert "GREEK" not in TEAM_SHAPE and "BELG" not in TEAM_SHAPE
    assert team_tail(0.0, 0.5, "over", 1.2)[0] == 0 and not math.isnan(team_tail(9.0, 0.5, "over", 1.32)[0])
