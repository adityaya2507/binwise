"""The offline guide file is built from the verified rules and must be kept in sync."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import build_guide  # noqa: E402


def test_guide_file_is_up_to_date():
    committed = json.loads((ROOT / "frontend" / "data" / "guide.json").read_text())
    assert committed == json.loads(json.dumps(build_guide.build())), "run: python scripts/build_guide.py"


def test_guide_has_hundreds_of_items_each_with_a_verified_rule():
    data = build_guide.build()
    assert len(data["items"]) >= 250
    for item in data["items"]:
        assert item["rule"] in data["rules"], item["name"]
