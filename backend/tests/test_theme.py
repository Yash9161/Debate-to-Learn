"""The Galaxy Crystal theme is applied to every page, after the base stylesheet, without inline styles."""
import re

import pytest

from backend.config import PROJECT_ROOT

PAGES = sorted((PROJECT_ROOT / "frontend").rglob("*.html"))
PAGES = [p for p in PAGES if "design-reference" not in p.parts]


def test_pages_found():
    assert len(PAGES) >= 25


@pytest.mark.parametrize("path", PAGES, ids=lambda p: str(p.relative_to(PROJECT_ROOT / "frontend")))
def test_page_loads_galaxy_theme_after_app_css(path):
    html = path.read_text(encoding="utf-8")
    links = re.findall(r'<link rel="stylesheet" href="([^"]+)"', html)
    assert "/css/app.css" in links and "/css/galaxy.css" in links, links
    assert links.index("/css/galaxy.css") > links.index("/css/app.css")
    assert '<html lang="en" data-bs-theme="dark">' in html
    assert " style=" not in html   # strict CSP: no inline styles
    # the decorative sky (planets, galaxy, shooting stars) is on every page and hidden from screen readers
    assert '<div class="galaxy-sky" aria-hidden="true">' in html


def test_galaxy_css_respects_reduced_motion_and_has_no_remote_urls():
    css = (PROJECT_ROOT / "frontend" / "css" / "galaxy.css").read_text(encoding="utf-8")
    assert "prefers-reduced-motion: reduce" in css
    assert "http://" not in css and "https://" not in css   # works offline, nothing fetched from a CDN
    assert css.count("{") == css.count("}")


def test_galaxy_artwork_is_local_and_referenced():
    css = (PROJECT_ROOT / "frontend" / "css" / "galaxy.css").read_text(encoding="utf-8")
    for url in re.findall(r'url\("(/assets/galaxy/[^"]+)"\)', css):
        assert (PROJECT_ROOT / "frontend" / url.lstrip("/")).exists(), url
    for name in ("planet-ringed.svg", "planet-moon.svg", "planet-ice.svg", "spiral-galaxy.svg"):
        svg = (PROJECT_ROOT / "frontend" / "assets" / "galaxy" / name).read_text(encoding="utf-8")
        assert svg.startswith("<svg") and "<script" not in svg
        assert f"/assets/galaxy/{name}" in css


def test_motion_stops_for_reduced_motion():
    css = (PROJECT_ROOT / "frontend" / "css" / "galaxy.css").read_text(encoding="utf-8")
    block = css[css.index("@media (prefers-reduced-motion: reduce)"):]
    assert ".galaxy-sky > span" in block and ".shooting-star { display: none" in block
