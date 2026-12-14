"""Guards for coupling the other tests don't see: imports that would drag in the browser, and rule constants that
are repeated across scripts."""
import subprocess
import sys

from conftest import ROOT

BLOCK_PLAYWRIGHT = """
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("playwright", "playwright_stealth"):
            raise ImportError("playwright blocked for this test")
sys.meta_path.insert(0, Block())
sys.path[:0] = [{root!r}, {agent!r}]
import collect_cards, check_prices, log_prices, log_projections, settle
"""


def test_tools_import_without_playwright():
    """check_prices, log_prices and log_projections import collect_cards for its helpers; only the collector's run()
    needs a browser, so Playwright must not be imported at module level (13 Dec 2026)."""
    code = BLOCK_PLAYWRIGHT.format(root=str(ROOT), agent=str(ROOT / "agent"))
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_overs_bar_is_the_same_everywhere():
    """The overs bar is repeated in the phone summary and dashboard, which run without the model; all three must
    move together (+8% to +5% on 13 Dec 2026)."""
    sys.path.insert(0, str(ROOT / "agent"))
    import check_prices
    import dashboard
    import free_summary
    assert dashboard.OVER_EV == free_summary.OVER_EV == check_prices.OVER_EV
