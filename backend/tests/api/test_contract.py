import json
from pathlib import Path

from app.main import app


def without_text(node):
    """The frontend types depend on the structure, not on the descriptions."""
    if isinstance(node, dict):
        return {
            key: without_text(value) for key, value in node.items() if key not in ("description", "summary")
        }
    if isinstance(node, list):
        return [without_text(item) for item in node]
    return node


def test_the_api_matches_the_schema_that_the_frontend_uses():
    saved = json.loads((Path(__file__).parents[3] / "frontend" / "openapi.json").read_text(encoding="utf-8"))
    served = app.openapi()
    assert without_text(served["paths"]) == without_text(saved["paths"])
    assert without_text(served["components"]) == without_text(saved["components"])
