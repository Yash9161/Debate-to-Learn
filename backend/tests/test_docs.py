"""Documentation stays in step with the code."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_every_api_route_is_documented(app3):
    text = (ROOT / "docs" / "API.md").read_text(encoding="utf-8")
    missing = []
    for rule in app3.url_map.iter_rules():
        if not rule.rule.startswith("/api"):
            continue
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            if f"| `{method}` | `{rule.rule}` |" not in text:
                missing.append(f"{method} {rule.rule}")
    assert not missing, missing


def test_docs_referenced_by_the_readme_exist():
    for name in ("USER_GUIDE.md", "API.md", "SECURITY_REVIEW.md", "STATUS.md", "OFFLINE_MODEL.md", "INSTALL_WINDOWS.md",
                 "DEMO_SCRIPT.md", "ASSUMPTIONS.md", "suggestions.md"):
        assert (ROOT / "docs" / name).is_file(), name
