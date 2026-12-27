"""Offline review of the example through PlotPilot's actual loader and writer."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from application.plugin_pilot.contracts import CharacterPatch
from application.plugin_pilot.loader import load_official
from tests.integration.test_plugin_pilot import adopt, pilot, run

ROOT = Path(__file__).resolve().parents[2] / "frontend/src/components/square"


def test_action_portrait_is_preview_only_until_confirmed(pilot):
    package = load_official()["community-action-portrait"]
    assert package.template.count("{{snapshot}}") == 1
    example = json.loads((ROOT / "examples/input.json").read_text(encoding="utf-8"))
    output = json.loads((ROOT / "examples/candidate.json").read_text(encoding="utf-8"))
    CharacterPatch.model_validate(output)
    assert set(output["patch"]) == {"personality"}
    assert output["evidence"][0]["quote"] in example["chapter"]["content"]
    # Reuse the host's fake model. Its chapter and character are independent of the sample book.
    response = run(pilot, plugin_id=package.manifest.id)
    assert response.status_code == 200, response.text
    card = response.json()
    assert card["plugin"]["id"] == package.manifest.id
    assert pilot.db.fetch_one("SELECT personality FROM unified_characters WHERE id='char-p1'")["personality"] == "原有性格"
    assert adopt(pilot, card["id"]).json()["status"] == "committed"
    assert adopt(pilot, card["id"]).json()["status"] == "committed"
    assert pilot.db.fetch_one("SELECT count(*) AS n FROM plugin_pilot_adoptions")["n"] == 1
    assert pilot.model.llm.calls == 1


def test_missing_evidence_is_rejected():
    output = json.loads((ROOT / "examples/candidate.json").read_text(encoding="utf-8"))
    output["evidence"] = []
    with pytest.raises(ValidationError):
        CharacterPatch.model_validate(output)
