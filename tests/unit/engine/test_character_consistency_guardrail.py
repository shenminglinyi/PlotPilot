from engine.core.value_objects.character_mask import CharacterMask
from engine.runtime.quality_guardrails.character_consistency_guardrail import (
    CharacterConsistencyGuardrail,
)


def test_identical_lines_are_checked_against_each_speaker():
    masks = {
        "a": CharacterMask("a", "林羽", "", voice_style="话多"),
        "b": CharacterMask("b", "江宁", "", voice_style="话多"),
    }
    _, violations = CharacterConsistencyGuardrail().check(
        "“走吧。”林羽说：“走吧。”江宁答：「走吧。」", masks,
    )
    assert [v.character_name for v in violations if v.violation_type == "voice_mismatch"] == [
        "林羽", "江宁",
    ]


def test_addressing_someone_in_dialogue_does_not_change_the_next_speaker():
    masks = {
        "a": CharacterMask("a", "林羽", "", voice_style="话多"),
        "b": CharacterMask("b", "江宁", ""),
    }
    _, violations = CharacterConsistencyGuardrail().check(
        "林羽说：“江宁，你听我说。”又道：“快走。”", masks,
    )
    assert [v.character_name for v in violations if v.violation_type == "voice_mismatch"] == ["林羽"]
