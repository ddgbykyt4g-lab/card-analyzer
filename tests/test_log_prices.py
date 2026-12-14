import sys
import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
from conftest import ROOT  # noqa: F401,E402  (puts the repo on sys.path)
from log_prices import parse_file, parse_row  # noqa: E402


def test_parse_row_over_under_and_or_more():
    assert parse_row("3.5 1/8 4/1") == (3.5, 1.125, 5.0)
    assert parse_row("4+ 2/5") == (3.5, 1.4, None)
    assert parse_row("5.5 - 8/15") == (5.5, None, 1 + 8 / 15)
    assert parse_row("2.5 2.38") == (2.5, 2.38, None)


def test_parse_file_converts_uk_time_and_ignores_comments():
    blocks = parse_file("# note\n@ 2026-10-24 10:28 | Valencia v Villarreal | total  # derby\n3.5 1/8 4/1\n"
                        "@ 2026-10-25 14:00 | Hull v Brentford | away\n1+ 1/20\n")
    assert [b["market"] for b in blocks] == ["total", "away"]
    assert blocks[0]["when"].strftime("%Y-%m-%dT%H:%MZ") == "2026-10-24T09:28Z"  # BST
    assert blocks[1]["when"].strftime("%Y-%m-%dT%H:%MZ") == "2026-10-25T14:00Z"  # GMT after the clocks change
    assert blocks[1]["rows"] == [(0.5, 1.05, None)]


def test_a_bad_row_drops_only_its_block_and_says_which_line():
    """One typo used to stop the whole month's file loading (and check_prices) with a bare traceback."""
    text = ("@ 2026-12-14 19:55 | Espanol v Celta | total\n4.5 6/10 23/20\n5.5 13/1O 8/15\n"
            "@ 2026-12-14 19:56 | Espanol v Celta | home\n2.5 21/20 4/6\n")
    errors = []
    blocks = parse_file(text, errors)
    assert [b["market"] for b in blocks] == ["home"] and blocks[0]["rows"] == [(2.5, 2.05, 1 + 4 / 6)]
    assert len(errors) == 1 and errors[0].startswith("line 3:")
    with pytest.raises(SystemExit, match="line 3"):  # without an errors list it still stops, naming the line
        parse_file(text)


def test_a_mistyped_header_never_lends_its_rows_to_the_block_above():
    text = ("@ 2026-12-14 19:55 | Espanol v Celta | total\n4.5 6/10 23/20\n"
            "@ 2026-12-14 19:56 | Espanol v Celta | hom\n2.5 21/20 4/6\n3.5 29/10 1/5\n"
            "@ 2026-12-14 19:57 | Hull v Tottenham | total\n3.5 4/6 6/5\n")
    errors = []
    blocks = parse_file(text, errors)
    assert [(b["home"], b["market"], len(b["rows"])) for b in blocks] == [("Espanol", "total", 1), ("Hull", "total", 1)]
    assert errors[0].startswith("line 3: header not understood")


def test_odds_that_cannot_be_prices_are_rejected():
    for row in ("3.5 0.9 2/1", "3.5 1/0 2/1", "2+", "3.5 1/2/3", "3.5 1/5 29/10 7/1", "4+ 2/5 6/4"):
        with pytest.raises((ValueError, IndexError, ZeroDivisionError)):
            parse_row(row)
    assert parse_row("0.5 - 66/1") == (0.5, None, 67.0)
