import sqlite3

import pytest

from application.ai.llm_control_service import LLMControlConfig, LLMControlService, LLMProfile
from domain.ai.services.llm_service import DEFAULT_MAX_OUTPUT_TOKENS
from infrastructure.ai.llm_environment import ARK_DEFAULT_BASE_URL, ATLAS_CLOUD_DEFAULT_BASE_URL, ATLAS_CLOUD_DEFAULT_MODEL


LLM_ENV_NAMES = (
    "LLM_PROVIDER",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "ANTHROPIC_MODEL",
    "OPENAI_API_KEY",
    "OPENAI_BASE_URL",
    "OPENAI_MODEL",
    "GEMINI_API_KEY",
    "GEMINI_BASE_URL",
    "GEMINI_MODEL",
    "ATLASCLOUD_API_KEY",
    "ATLASCLOUD_BASE_URL",
    "ATLASCLOUD_MODEL",
    "MINIMAX_API_KEY",
    "MINIMAX_BASE_URL",
    "MINIMAX_MODEL",
    "ARK_API_KEY",
    "ARK_BASE_URL",
    "ARK_MODEL",
)


def _clear_llm_env(monkeypatch):
    for name in LLM_ENV_NAMES:
        monkeypatch.delenv(name, raising=False)


def test_initial_config_prefers_anthropic_when_provider_unset(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "anthropic-token")
    monkeypatch.setenv("ANTHROPIC_MODEL", "claude-test")

    config = LLMControlService()._build_initial_config()

    assert config.active_profile_id == "claude-official-default"
    active = config.profiles[1]
    assert active.api_key == "anthropic-token"
    assert active.model == "claude-test"


def test_initial_config_uses_openai_official_without_base_url(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("OPENAI_MODEL", "gpt-test")

    config = LLMControlService()._build_initial_config()

    active = config.profiles[0]
    assert config.active_profile_id == active.id
    assert active.preset_key == "openai-official"
    assert active.base_url == ""
    assert active.model == "gpt-test"


def test_initial_config_uses_custom_openai_when_base_url_present(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://gateway.example/v1")

    config = LLMControlService()._build_initial_config()

    active = config.profiles[0]
    assert active.preset_key == "custom-openai-compatible"
    assert active.base_url == "https://gateway.example/v1"


def test_initial_config_keeps_ark_default_base_url(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("ARK_API_KEY", "ark-key")
    monkeypatch.setenv("ARK_MODEL", "ark-model")

    config = LLMControlService()._build_initial_config()

    active = config.profiles[0]
    assert active.name == "豆包 / Ark"
    assert active.base_url == ARK_DEFAULT_BASE_URL
    assert active.model == "ark-model"


def test_profile_preserves_explicit_max_tokens():
    profile = LLMProfile(id="p", name="Profile", max_tokens=4096)

    assert profile.max_tokens == 4096


def test_row_to_profile_preserves_max_tokens_above_default():
    row = {
        "id": "p",
        "name": "Profile",
        "preset_key": "custom-openai-compatible",
        "protocol": "openai",
        "base_url": "",
        "api_key": "",
        "model": "",
        "temperature": 0.7,
        "max_tokens": DEFAULT_MAX_OUTPUT_TOKENS + 1000,
        "timeout_seconds": 300,
        "extra_headers": "{}",
        "extra_query": "{}",
        "extra_body": "{}",
        "notes": "",
        "use_legacy_chat_completions": 0,
    }

    profile = LLMControlService()._row_to_profile(row)

    assert profile.max_tokens == DEFAULT_MAX_OUTPUT_TOKENS + 1000


def _role_config(*, cheap_model: str = "cheap-model") -> LLMControlConfig:
    return LLMControlConfig(
        active_profile_id="main",
        endpoint_mode="independent",
        profiles=[
            LLMProfile(
                id="main",
                name="主力模型",
                api_key="main-key",
                base_url="https://gateway.example/v1",
                model="main-model",
            ),
            LLMProfile(
                id="cheap",
                name="经济模型",
                api_key="",
                base_url="",
                model=cheap_model,
            ),
        ],
    )


def test_independent_role_inherits_main_credentials_and_compatible_gateway():
    resolved = LLMControlService().resolve_role_profile("cheap", _role_config())

    assert resolved is not None
    assert resolved.id == "cheap"
    assert resolved.model == "cheap-model"
    assert resolved.api_key == "main-key"
    assert resolved.base_url == "https://gateway.example/v1"


def test_incomplete_independent_role_falls_back_to_main_profile():
    resolved = LLMControlService().resolve_role_profile(
        "cheap",
        _role_config(cheap_model=""),
    )

    assert resolved is not None
    assert resolved.id == "main"
    assert resolved.model == "main-model"


def test_unified_mode_ignores_independent_role_profile():
    config = _role_config()
    config.endpoint_mode = "unified"

    resolved = LLMControlService().resolve_role_profile("cheap", config)

    assert resolved is not None
    assert resolved.id == "main"


def test_role_does_not_inherit_key_across_endpoints():
    config = _role_config()
    config.profiles[1].base_url = "https://other.example/v1"
    assert LLMControlService().resolve_role_profile("cheap", config).api_key == ""
    config.profiles[1].protocol = "anthropic"
    config.profiles[1].base_url = ""
    assert LLMControlService().resolve_role_profile("cheap", config).api_key == ""


def test_role_inherits_explicit_api_with_same_gateway():
    config = _role_config()
    config.profiles[0].api_id = "openai_responses"
    assert LLMControlService().resolve_role_profile("cheap", config).api_id == "openai_responses"


def test_legacy_profile_is_recognized_and_roundtrips_atomically(tmp_path, monkeypatch):
    from infrastructure.persistence.database.connection import DatabaseConnection

    path = tmp_path / "llm.db"
    legacy = DatabaseConnection(str(path))
    conn = legacy.get_connection()
    conn.execute("ALTER TABLE llm_profiles DROP COLUMN thinking_mode")
    conn.execute("DELETE FROM migrations_applied WHERE migration_file = 'add_llm_profile_thinking_mode.sql'")
    conn.execute("ALTER TABLE llm_profiles DROP COLUMN api_id")
    conn.execute("DELETE FROM migrations_applied WHERE migration_file = 'add_llm_profile_api_id.sql'")
    url = "https://ark.cn-beijing.volces.com/api/plan/v3"
    conn.execute(
        "INSERT INTO llm_profiles (id, name, preset_key, base_url, api_key, model, max_tokens) "
        "VALUES ('ark', '主力模型', 'deepseek', ?, 'fake', 'ark-code-latest', 120000)", (url,),
    )
    conn.commit()
    legacy.close()

    db = DatabaseConnection(str(path))
    service = LLMControlService()
    monkeypatch.setattr(service, "_db", lambda: db)
    conn = db.get_connection()
    try:
        config = service.get_config()
        profile = config.profiles[0]
        assert profile.preset_key == "ark-agent-plan"
        assert profile.base_url == url
        assert profile.max_tokens == 120000
        assert service.get_runtime_summary(config).api_id == "openai_chat"
        profile.max_tokens = 4096
        assert profile.thinking_mode == "off"
        profile.thinking_mode = "on"
        from infrastructure.ai.network import ModelNetwork
        assert config.network.mode == "system"
        config.network = ModelNetwork(mode="custom", url="http://localhost:7090")
        config = type(config).model_validate(config)
        profile.api_id = "openai_responses"
        config.endpoint_mode = "independent"
        service.save_config(config)
        assert service.get_config() == config
        assert service.resolve_active_profile().network == config.network

        conn.execute("CREATE TRIGGER fail_insert BEFORE INSERT ON llm_profiles "
                     "BEGIN SELECT RAISE(ABORT, 'simulated write error'); END;")
        with pytest.raises(sqlite3.IntegrityError, match="simulated"):
            service.save_config(_role_config())
        assert service.get_config() == config
    finally:
        db.close()


def test_token_edit_preserves_key_only_for_same_endpoint(tmp_path, monkeypatch):
    from infrastructure.persistence.database.connection import DatabaseConnection

    db = DatabaseConnection(str(tmp_path / "profiles.db"))
    service = LLMControlService()
    monkeypatch.setattr(service, "_db", lambda: db)
    profile = LLMProfile(id="p", name="model", api_key="one", model="test", base_url="https://example.test/v1")
    cfg = LLMControlConfig(profiles=[profile], active_profile_id="p")
    try:
        service.save_config(cfg)
        profile.api_key = ""
        profile.max_tokens = 2048
        service.save_config(cfg)
        active = service.get_config().profiles[0]
        assert (active.max_tokens, active.api_key) == (2048, "one")
        profile.base_url = "https://another.test/v1"
        assert not service.save_config(cfg).profiles[0].api_key
        profile.api_key = "second"
        assert service.save_config(cfg).profiles[0].api_key == "second"
        profile.clear_api_key = True
        assert not service.save_config(cfg).profiles[0].api_key
        assert not service.get_config().profiles[0].api_key
    finally:
        db.close()


def test_atlascloud_preset_has_working_defaults():
    preset = LLMControlService().get_preset_map()["atlascloud"]

    assert preset.protocol == "openai"
    assert preset.default_base_url == ATLAS_CLOUD_DEFAULT_BASE_URL
    assert preset.default_model == ATLAS_CLOUD_DEFAULT_MODEL


def test_initial_config_uses_atlascloud_environment(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("LLM_PROVIDER", "atlascloud")
    monkeypatch.setenv("ATLASCLOUD_API_KEY", "atlas-key")

    config = LLMControlService()._build_initial_config()

    active = config.profiles[0]
    assert config.active_profile_id == active.id
    assert active.name == "Atlas Cloud"
    assert active.preset_key == "atlascloud"
    assert active.base_url == ATLAS_CLOUD_DEFAULT_BASE_URL
    assert active.model == ATLAS_CLOUD_DEFAULT_MODEL


def test_atlascloud_key_does_not_change_existing_default_priority(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("ATLASCLOUD_API_KEY", "atlas-key")
    monkeypatch.setenv("ANTHROPIC_AUTH_TOKEN", "anthropic-token")

    config = LLMControlService()._build_initial_config()

    assert config.active_profile_id == "claude-official-default"
    assert config.profiles[1].api_key == "anthropic-token"


def test_resolve_atlascloud_profile_uses_chat_completions():
    resolved = LLMControlService().resolve_profile(
        LLMProfile(id="atlas", name="Atlas Cloud", preset_key="atlascloud")
    )

    assert resolved.base_url == ATLAS_CLOUD_DEFAULT_BASE_URL
    assert resolved.model == ATLAS_CLOUD_DEFAULT_MODEL
    assert LLMControlService.effective_api_id(resolved) == "openai_chat"


def test_minimax_explicit_selection_and_preset_routing(monkeypatch):
    _clear_llm_env(monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "primary")
    monkeypatch.setenv("MINIMAX_API_KEY", "alternate")
    svc = LLMControlService()
    assert svc._build_initial_config().profiles[0].api_key == "primary"
    monkeypatch.setenv("LLM_PROVIDER", "minimax")
    cfg = svc._build_initial_config()
    assert cfg.active_profile_id == cfg.profiles[1].id
    assert cfg.profiles[1].model == "MiniMax-M2.7"
    assert cfg.profiles[1].api_key == "alternate"
    presets = svc.get_preset_map()
    assert presets["minimax-openai"].default_base_url == "https://api.minimax.cn/v1"
    assert presets["xiaomi-mimo"].default_base_url == "https://api.xiaomimimo.com/v1"


def test_magpie_preset_and_local_gateway_role_inheritance():
    service = LLMControlService()
    preset = service.get_preset_map()["magpie"]
    assert preset.label == "Magpie · 本机网关"
    assert preset.protocol == "openai"
    assert preset.default_base_url == "http://127.0.0.1:3425/v1"
    assert preset.default_model == ""
    assert "local" in preset.tags
    assert "openai-compatible" in preset.tags

    config = LLMControlConfig(
        active_profile_id="main",
        endpoint_mode="independent",
        profiles=[
            LLMProfile(
                id="main",
                name="主力模型",
                preset_key="magpie",
                protocol="openai",
                base_url="http://127.0.0.1:3425/v1",
                api_key="",
                model="magpie/main-model",
            ),
            LLMProfile(
                id="cheap",
                name="经济模型",
                preset_key="custom-openai-compatible",
                protocol="openai",
                base_url="",
                api_key="",
                model="magpie/cheap-model",
            ),
            LLMProfile(
                id="knowledge",
                name="知识图谱模型",
                preset_key="custom-openai-compatible",
                protocol="openai",
                base_url="",
                api_key="",
                model="magpie/kg-model",
            ),
        ],
    )

    resolved_main = service.resolve_role_profile("main", config)
    resolved_cheap = service.resolve_role_profile("cheap", config)
    resolved_kg = service.resolve_role_profile("knowledge", config)

    assert resolved_main is not None
    assert resolved_main.base_url == "http://127.0.0.1:3425/v1"
    assert resolved_main.api_key == "lm-studio"

    assert resolved_cheap is not None
    assert resolved_cheap.id == "cheap"
    assert resolved_cheap.model == "magpie/cheap-model"
    assert resolved_cheap.base_url == "http://127.0.0.1:3425/v1"
    assert resolved_cheap.api_key == "lm-studio"

    assert resolved_kg is not None
    assert resolved_kg.id == "knowledge"
    assert resolved_kg.model == "magpie/kg-model"
    assert resolved_kg.base_url == "http://127.0.0.1:3425/v1"
    assert resolved_kg.api_key == "lm-studio"


def test_clearing_independent_task_endpoint_restores_main_inheritance(tmp_path, monkeypatch):
    from infrastructure.persistence.database.connection import DatabaseConnection

    db = DatabaseConnection(str(tmp_path / "role_clear.db"))
    service = LLMControlService()
    monkeypatch.setattr(service, "_db", lambda: db)
    try:
        initial = LLMControlConfig(
            active_profile_id="main",
            endpoint_mode="independent",
            profiles=[
                LLMProfile(
                    id="main",
                    name="主力模型",
                    preset_key="magpie",
                    protocol="openai",
                    base_url="http://127.0.0.1:3425/v1",
                    api_key="",
                    model="magpie/main",
                ),
                LLMProfile(
                    id="cheap",
                    name="经济模型",
                    preset_key="deepseek",
                    protocol="openai",
                    base_url="https://api.deepseek.com/v1",
                    api_key="independent-secret",
                    model="deepseek-chat",
                ),
            ],
        )
        service.save_config(initial)

        # 切回「沿用主力接口」：重置预设/地址并显式 clear_api_key
        reset_payload = LLMControlConfig.model_validate({
            "version": 1,
            "active_profile_id": "main",
            "endpoint_mode": "independent",
            "profiles": [
                initial.profiles[0].model_dump(),
                {
                    **initial.profiles[1].model_dump(),
                    "preset_key": "custom-openai-compatible",
                    "protocol": "openai",
                    "base_url": "",
                    "api_key": "",
                    "clear_api_key": True,
                    "api_id": "",
                    "use_legacy_chat_completions": False,
                    "model": "magpie/cheap",
                },
            ],
        })
        service.save_config(reset_payload)

        reloaded = service.get_config()
        stored_cheap = next(p for p in reloaded.profiles if p.id == "cheap")
        assert stored_cheap.preset_key == "custom-openai-compatible"
        assert stored_cheap.base_url == ""
        assert stored_cheap.api_key == ""
        assert stored_cheap.model == "magpie/cheap"

        resolved_cheap = service.resolve_role_profile("cheap", reloaded)
        assert resolved_cheap is not None
        assert resolved_cheap.base_url == "http://127.0.0.1:3425/v1"
        assert resolved_cheap.api_key == "lm-studio"
        assert resolved_cheap.model == "magpie/cheap"
    finally:
        db.close()
