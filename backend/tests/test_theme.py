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
    assert links.index("/css/sky.css") > links.index("/css/galaxy.css")
    # the galaxy sheet carries the id theme.js uses to switch it off for the light Sky theme
    assert '<link rel="stylesheet" href="/css/galaxy.css" id="theme-galaxy-css">' in html
    # theme.js runs in <head>, after the stylesheets, so the saved theme is applied before the page is drawn
    head = html.split("</head>")[0]
    assert '<script src="/js/theme.js"></script>' in head
    assert head.index('/js/theme.js') > head.index('/css/sky.css')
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


def test_theme_picker_offers_four_themes_and_stays_in_the_browser():
    js = (PROJECT_ROOT / "frontend" / "js" / "theme.js").read_text(encoding="utf-8")
    for tid in ('"galaxy"', '"starry"', '"moon"', '"sky"'):
        assert f"id: {tid}" in js
    assert "localStorage" in js and "fetch(" not in js   # the choice is never sent to the server
    shell = (PROJECT_ROOT / "frontend" / "js" / "shell.js").read_text(encoding="utf-8")
    assert "DLETheme.picker()" in shell


def test_sky_theme_rules_are_scoped():
    css = (PROJECT_ROOT / "frontend" / "css" / "sky.css").read_text(encoding="utf-8")
    body = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    selectors = [sel.strip() for block in re.findall(r"([^{}]+)\{", body) for sel in block.split(",")]
    plain = [sel for sel in selectors if sel and not sel.startswith(("html[data-theme=\"sky\"]", "@", "from", "to"))]
    assert not plain, plain
    assert "prefers-reduced-motion: reduce" in css


def test_landing_page_explains_the_ai_pipeline():
    html = (PROJECT_ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'id="ai"' in html and html.count('class="ai-step"') == 6
    for tech in ("PyMuPDF", "all-MiniLM-L6-v2", "scikit-learn", "NetworkX"):
        assert tech in html
    assert "not a probability" in html
