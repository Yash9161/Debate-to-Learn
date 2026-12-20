"""The teaching notebook stays valid JSON, saved with its outputs and no errors, and uses only fictional fixture data."""
import json
from pathlib import Path

NB = Path(__file__).resolve().parents[2] / "notebooks" / "deeplearnedu_multimodal_recommender.ipynb"


def test_notebook_is_executed_without_errors():
    nb = json.loads(NB.read_text(encoding="utf-8"))
    code = [c for c in nb["cells"] if c["cell_type"] == "code"]
    assert code and all(c.get("execution_count") for c in code)          # saved after a full run
    assert not [o for c in code for o in c.get("outputs", []) if o.get("output_type") == "error"]
    src = "".join("".join(c["source"]) for c in nb["cells"])
    assert "deeplearnedu.db" not in src.replace("`database/deeplearnedu.db` is never opened", "")   # never the real DB
    assert "world_fixture.py" in src
