"""兼容层：engine.application → engine.runtime

旧代码 `from engine.application.quality_guardrails import ...` 仍然可用。
新代码请使用 `from engine.runtime.quality_guardrails import ...`。
"""

# ─── 重导出：quality_guardrails ───
from engine.runtime.quality_guardrails.language_style_guardrail import LanguageStyleGuardrail
from engine.runtime.quality_guardrails.character_consistency_guardrail import CharacterConsistencyGuardrail
from engine.runtime.quality_guardrails.plot_density_guardrail import PlotDensityGuardrail
from engine.runtime.quality_guardrails.naming_guardrail import NamingGuardrail
from engine.runtime.quality_guardrails.viewpoint_guardrail import ViewpointGuardrail
from engine.runtime.quality_guardrails.rhythm_guardrail import RhythmGuardrail
from engine.runtime.quality_guardrails.quality_guardrail import QualityGuardrail, QualityViolationError

# ─── 重导出：plot_state_machine ───
from engine.runtime.plot_state_machine.state_machine import PlotStateMachine

# ─── 重导出：checkpoint_manager ───
from engine.runtime.checkpoint_manager.manager import CheckpointManager

__all__ = [
    "CharacterConsistencyGuardrail", "CheckpointManager", "LanguageStyleGuardrail",
    "NamingGuardrail", "PlotDensityGuardrail", "PlotStateMachine", "QualityGuardrail",
    "QualityViolationError", "RhythmGuardrail", "ViewpointGuardrail",
]
