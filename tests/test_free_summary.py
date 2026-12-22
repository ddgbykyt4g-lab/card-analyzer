"""Phone alert of the free Saturday run (agent/free_summary.py)."""
import json
import subprocess
import sys

from conftest import ROOT

sys.path.insert(0, str(ROOT / "agent"))


def match(ko, fx, lg, **more):
    p = dict(cards=4.2, model="glm", home_mu=2.0, away_mu=2.2, rho=0.15, shape=1.0, distribution="Poisson")
    return dict(dict(kickoff_utc=ko, fixture=fx, league=lg, provisional=False, thin_ref=False, referee="A Ref", ref_matches=50,
                     projection=p,
                     lines=[], p_win=[0.45, 0.30]), **more)


def sheet(tmp_path, *extra):
    path = tmp_path / "sheet.json"
    path.write_text(json.dumps(dict(matches=[match("2026-11-27T19:30:00Z", "Friday v Night", "BUNDES"),
                                             match("2026-11-28T15:00:00Z", "Everton v Liverpool", "EPL"),
                                             match("2026-11-28T17:00:00Z", "Milan v Inter", "SERIEA"), *extra])))
    return path


def run(*args, code=0):
    r = subprocess.run([sys.executable, str(ROOT / "agent" / "free_summary.py"), *args], capture_output=True, text=True)
    assert r.returncode == code, r.stderr
    return r.stdout


def test_friday_night_run_lists_saturdays_matches(tmp_path):
    out = run(str(sheet(tmp_path)), "--day", "2026-11-28")
    assert "2 matches Saturday 28 Nov" in out
    assert "Everton v Liverpool" in out and "Friday v Night" not in out
    everton = next(l for l in out.splitlines() if "Everton" in l)
    # 4.2 cards: 4+ is 60.5%, needs 1.735 -> 8/11 pays 1.727, so the next price up, 4/5
    assert "Match 3+ 1/3, 4+ 4/5, 5+ 8/5" in everton
    assert "Liverpool 2+ 4/6, 3+ 9/5*" in everton and "Each team 1+" in everton and "under" not in out.lower()


def test_serie_a_needs_longer_odds_than_the_same_projection_elsewhere(tmp_path):
    from price_card import lines
    need = lambda lg: lines(match("2026-11-28T15:00:00Z", "A v B", lg))["total"][1]["need"]
    assert need("SERIEA") > need("EPL")


def test_heavy_underdogs_long_lines_and_greece_are_left_out(tmp_path):
    from price_card import lines
    m = match("2026-11-28T15:00:00Z", "A v B", "EPL", p_win=[0.70, 0.12])
    m["projection"]["away_mu"] = 2.8
    assert [r["n"] for r in lines(m)["away"]] == [2]
    assert [r["n"] for r in lines(dict(m, p_win=[0.4, 0.3]))["away"]] == [2, 3, 4]
    assert lines(dict(m, league="GREEK")) == {}


def test_odds_are_rounded_up_never_down():
    from price_card import fraction
    assert fraction(2.0) == "1/1" and fraction(2.01) == "21/20" and fraction(1.734) == "4/5"
    assert fraction(7.3) == "7.30"


def test_quiet_run_says_nothing_when_no_match_is_on(tmp_path):
    assert run(str(sheet(tmp_path)), "--day", "2026-12-25", "--quiet", code=3) == ""


def test_long_day_points_to_the_dashboard(tmp_path):
    many = [match("2026-11-28T15:00:00Z", f"Very Long Home Name {i} v Very Long Away Name {i}", "EPL") for i in range(80)]
    out = run(str(sheet(tmp_path, *many)), "--day", "2026-11-28")
    assert 3500 < len(out.encode()) < 10500 and "more in reports/latest.md" in out


def test_dashboard_lists_the_same_prices(tmp_path, db):
    path = db.execute("PRAGMA database_list").fetchone()[2]
    data = json.loads(sheet(tmp_path).read_text()); data["generated_at"] = "2026-11-28T08:00:00Z"
    f = tmp_path / "s.json"; f.write_text(json.dumps(data))
    out = subprocess.run([sys.executable, str(ROOT / "agent" / "dashboard.py"), str(f), path], capture_output=True,
                         text=True, check=True).stdout
    assert "| Match | 3+ 1/3, 4+ 4/5, 5+ 8/5 |" in out


def test_without_a_day_it_is_still_today(tmp_path):
    out = run(str(sheet(tmp_path)))
    assert "matches today" in out or "No matches priced for today" in out
