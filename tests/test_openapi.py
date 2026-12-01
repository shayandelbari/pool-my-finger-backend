"""The exported OpenAPI document is generated from the code and checked in.

docs/contract/openapi.json is what the iOS app reads. This fails when a route or a
response model changes and the file was not regenerated.
"""

import json
from pathlib import Path

from app.main import app

CONTRACT = Path(__file__).resolve().parents[1] / "docs" / "contract" / "openapi.json"


def test_openapi_matches_the_exported_file():
    exported = json.loads(CONTRACT.read_text(encoding="utf-8"))

    assert exported == app.openapi()
