"""quality_guardrails / plot_state_machine 统一来源测试"""
from engine.application.quality_guardrails import (
    QualityGuardrail,
    LanguageStyleGuardrail,
    MacroPacingGuardrail,
)
from engine.runtime.quality_guardrails import (
    QualityGuardrail as RuntimeQualityGuardrail,
    LanguageStyleGuardrail as RuntimeLanguageStyleGuardrail,
    MacroPacingGuardrail as RuntimeMacroPacingGuardrail,
)
from engine.application.plot_state_machine import PlotStateMachine as AppPlotStateMachine
from engine.application.plot_state_machine.state_machine import PlotStateMachine as AppPlotStateMachineDirect
from engine.runtime.plot_state_machine import PlotStateMachine as RuntimePlotStateMachine


def test_application_quality_guardrails_are_runtime_classes():
    assert QualityGuardrail is RuntimeQualityGuardrail
    assert LanguageStyleGuardrail is RuntimeLanguageStyleGuardrail
    assert MacroPacingGuardrail is RuntimeMacroPacingGuardrail


def test_application_plot_state_machine_is_runtime_class():
    assert AppPlotStateMachine is RuntimePlotStateMachine
    assert AppPlotStateMachineDirect is RuntimePlotStateMachine


def test_legacy_writing_and_checkpoint_imports_share_runtime_classes():
    from engine.application import writing_orchestrator as legacy
    from engine.application.checkpoint_manager.manager import CheckpointManager
    from engine.runtime import writing_orchestrator as runtime
    from engine.runtime.checkpoint_manager.manager import CheckpointManager as RuntimeManager

    assert legacy.WritingOrchestrator is runtime.WritingOrchestrator
    assert legacy.ChapterResult is runtime.ChapterResult
    assert CheckpointManager is RuntimeManager
