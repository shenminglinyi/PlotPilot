"""Render the shipped prompt packages through both transport paths."""
from types import SimpleNamespace

import pytest

from application.world.services.auto_bible_generator import AutoBibleGenerator
from infrastructure.ai import prompt_manager, prompt_registry
from infrastructure.persistence.database.connection import DatabaseConnection


@pytest.mark.parametrize("configured", [True, False])
async def test_bible_requests_keep_setup_and_never_send_unfilled_builtin_fields(tmp_path, monkeypatch, configured):
    monkeypatch.setenv("PLOTPILOT_ALLOW_DIRECT_SQLITE_WRITES", "1")
    db = DatabaseConnection(str(tmp_path / "prompts.db"))
    sent = []

    class Gateway:
        async def stream_generate(self, prompt, config):
            sent.append(prompt.user)
            yield '{"characters":[], "locations":[]}'

    async def capture(system, user, **kwargs):
        sent.append(user)
        return {}

    try:
        manager = prompt_manager.PromptManager(db)
        monkeypatch.setattr(prompt_manager, "_manager_instance", manager)
        monkeypatch.setattr(prompt_registry, "_registry_instance", None)
        manager.ensure_seeded()
        note = SimpleNamespace(category="文风公约", content="只用短句")
        bible = SimpleNamespace(style_notes=[note] if configured else [])
        service = AutoBibleGenerator(Gateway(), SimpleNamespace(get_bible_by_novel=lambda book: bible))
        service._call_llm_and_parse_with_retry = capture
        setup = SimpleNamespace(locked_genre="悬疑 / 推理", locked_world_preset="近未来",
                                locked_writing_style="冷峻", locked_special_requirements="双视角")
        options = dict(novel=setup if configured else None, novel_id="test")
        args = ("渡口失窃", 70, {"history": "雨城"})
        cast = [{"name": "禾生"}]
        await service._generate_characters(*args, **options)
        async for _ in service._stream_generate_characters(*args, **options):
            pass
        await service._generate_locations(*args, cast)
        async for _ in service._stream_generate_locations(*args, cast):
            pass
        assert len(sent) == 4
        assert sent[0] == sent[1] and sent[2] == sent[3]
        for prompt in sent:
            assert "渡口失窃" in prompt and "雨城" in prompt
            assert "{{" not in prompt and "{%" not in prompt
        assert "禾生" in sent[2]
        if configured:
            for value in ("大类：悬疑", "主题：推理", "近未来", "冷峻", "双视角", "只用短句"):
                assert value in sent[0]
    finally:
        db.close_all()
