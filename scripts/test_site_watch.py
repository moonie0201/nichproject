"""Regression logic of site_watch.py with the network stubbed out."""
import sys
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
import site_watch  # noqa: E402

SITEMAP = "<urlset><url><loc>https://investiqs.net/ko/</loc></url><url><loc>https://investiqs.net/ko/a/</loc></url></urlset>"


def fake(responses):
    def fetch(url, follow=True, tries=3):
        return responses.get(url, (200, None, "<div class=iq-ticker>"))
    return fetch


def test_all_healthy():
    r = {"https://investiqs.net/": (301, "https://investiqs.net/ko/", ""),
         "https://investiqs.net/ko/sitemap.xml": (200, None, SITEMAP)}
    with patch.object(site_watch, "fetch", fake(r)):
        problems, notes = site_watch.checks()
    assert problems == [] and "sitemap 2개 전수 200" in notes


def test_root_200_noindex_is_a_regression_and_bad_sitemap_url_is_named():
    r = {"https://investiqs.net/": (200, None, "<meta name=robots content=noindex>"),
         "https://investiqs.net/ko/sitemap.xml": (200, None, SITEMAP),
         "https://investiqs.net/ko/a/": (404, None, "")}
    with patch.object(site_watch, "fetch", fake(r)):
        problems, _ = site_watch.checks()
    assert any(p.startswith("루트: 200") for p in problems)
    assert any("https://investiqs.net/ko/a/ 404" in p for p in problems)


def test_missing_ticker_selector_is_a_regression():
    r = {"https://investiqs.net/": (301, "/ko/", ""),
         "https://investiqs.net/ko/sitemap.xml": (200, None, SITEMAP),
         "https://investiqs.net/ko/tools/dividend-calculator/": (200, None, "<html>no selector</html>")}
    with patch.object(site_watch, "fetch", fake(r)):
        problems, _ = site_watch.checks()
    assert any("iq-ticker 없음" in p for p in problems)
