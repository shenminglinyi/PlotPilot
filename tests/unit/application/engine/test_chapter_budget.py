from application.engine.services.word_count_tracker import ChapterConductor, ConductorPhase


def test_overspent_action_preserves_budget_for_the_ending():
    conductor = ChapterConductor(total_budget=2000, total_beats=3)
    conductor.allocate_beat(900, "action")
    conductor.report_actual(1600)
    assert conductor.phase != ConductorPhase.UNFURL
    assert conductor.allocate_beat(800, "action") <= 200
    conductor.report_actual(280)
    assert conductor.allocate_beat(600, "hook") <= 120
    assert conductor.get_signal(2).hard_cap == 0


def test_resume_uses_remaining_beats_and_never_advertises_negative_words():
    conductor = ChapterConductor(total_budget=2000, total_beats=5)
    conductor.used, conductor.current_index = 1500, 4
    assert conductor.allocate_beat(700, "hook") == 500
    conductor.report_actual(620)
    assert conductor.get_signal(5).remaining_budget == 0
    assert conductor.used == 2120
