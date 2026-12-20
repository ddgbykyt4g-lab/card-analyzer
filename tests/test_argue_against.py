"""Numbers for the /argue-against skill: cushion, live calibration band, team and referee records."""
import math
import sys

from conftest import ROOT, finish

sys.path.insert(0, str(ROOT / "agent"))

from argue_against import calibration, find_match, main, needed_p, poisson_over, team_cards  # noqa: E402


def test_needed_p_and_poisson_tail():
    assert needed_p(2.25) == 1.05 / 2.25
    assert math.isclose(needed_p(2.0, bar=0.05, push=0.2), 0.85 / 2.0)
    assert math.isclose(poisson_over(2.0, 2.5), 1 - math.exp(-2) * (1 + 2 + 2))


def _row(mid, mu_h, mu_a, logged="2026-10-01T00:00:00Z", kickoff="2026-10-02T00:00:00Z"):
    pmf = " ".join(["0.1"] * 10)
    return {"match_id": str(mid), "logged_at": logged, "kickoff_utc": kickoff, "mu_home": str(mu_h),
            "mu_away": str(mu_a), "pmf": pmf}


def test_calibration_pools_both_teams_and_uses_last_projection_before_kickoff():
    p = poisson_over(2.6, 2.5)
    rows = [_row(1, 9.0, 9.0), _row(1, 2.6, 2.6, logged="2026-10-01T12:00:00Z"),
            _row(1, 0.1, 0.1, logged="2026-10-03T00:00:00Z")]  # after kickoff: ignored
    cards = {(1, 1): 3, (1, 0): 1}
    cal = calibration(rows, cards, "away", 2.5, p)
    assert cal["n"] == 2 and cal["actual"] == 0.5
    assert math.isclose(cal["shift"], 0.5 - p)


def test_calibration_totals_and_empty_band():
    rows = [_row(1, 2.0, 2.0)]
    cards = {(1, 1): 3, (1, 0): 2}
    cal = calibration(rows, cards, "total", 4.5, 0.5)  # pmf over 4.5 = 0.5
    assert cal["n"] == 1 and cal["actual"] == 1.0
    assert calibration(rows, cards, "total", 4.5, 0.9)["n"] == 0


def test_find_match_records_and_main(db, tmp_path, capsys):
    finish(db, (2, 0, 0), (3, 1, 0))
    m = find_match(db, "Arsenal v Leeds")
    assert m[0] == 1 and m[4] == "EPL"
    assert team_cards(db, 2, "2026-27") == [4]
    assert team_cards(db, 1, "2026-27", against=True) == [4]
    proj = tmp_path / "p.csv"
    proj.write_text("logged_at,match_id,kickoff_utc,mu_home,mu_away,pmf\n")
    path = db.execute("PRAGMA database_list").fetchone()[2]
    assert main(["--db", path, "--projections", str(proj), "Arsenal v Leeds", "away", "2.5", "2.25",
                 "--model-p", "0.475", "--market-p", "0.41"]) == 0
    out = capsys.readouterr().out
    assert "+0.8 pts" in out and "Sky Bet 41.0%" in out and "over 2.5 in 1 of 1" in out
    assert main(["--db", path, "--projections", str(proj), "Nobody v Else", "total", "4.5", "2.0",
                 "--model-p", "0.5"]) == 1
