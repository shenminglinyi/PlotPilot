from __future__ import annotations

import pytest

from application.ai.llm_control_service import LLMProfile
from domain.ai.services.llm_service import GenerationConfig
from domain.ai.value_objects.prompt import Prompt
from infrastructure.ai.network import ModelNetwork
from infrastructure.ai.provider_factory import DynamicLLMService


class _FakeControlService:
    def __init__(self, profiles: list[LLMProfile]):
        self.profiles = profiles
        self.index = 0

    def resolve_active_profile(self):
        return self.profiles[self.index]

    def resolve_role_profile(self, role):
        return self.profiles[1]


class _FakeProvider:
    def __init__(self, name: str):
        self.name = name
        self.closed = False
        self.close_count = 0

    async def aclose(self):
        self.closed = True
        self.close_count += 1


class _FakeSyncClient:
    def __init__(self):
        self.is_closed = False

    def close(self):
        self.is_closed = True


class _FakeAsyncClient:
    def __init__(self):
        self.closed = False

    async def aclose(self):
        self.closed = True


class _ProviderWithoutAclose:
    def __init__(self):
        self._http_client_sync = _FakeSyncClient()
        self._http_client = _FakeAsyncClient()


class _FakeFactory:
    def __init__(self, profiles: list[LLMProfile]):
        self.control_service = _FakeControlService(profiles)
        self.providers = {profile.id: _FakeProvider(profile.id) for profile in profiles}

    def create_from_profile(self, profile):
        return self.providers[profile.id]


def _profile(profile_id: str, *, model: str) -> LLMProfile:
    return LLMProfile(
        id=profile_id,
        name=profile_id,
        api_key="key",
        model=model,
        protocol="openai",
    )


@pytest.mark.asyncio
async def test_stream_reports_first_text_and_batch_sizes(monkeypatch):
    from unittest.mock import Mock

    recorder = Mock()
    monkeypatch.setattr("infrastructure.ai.provider_factory.get_trace_recorder", lambda: recorder)
    factory = _FakeFactory([_profile("p1", model="model-a")])

    async def stream(prompt, config):
        for part in ("", "山", "中有雾"):
            yield part

    factory.providers["p1"].stream_generate = stream
    service = DynamicLLMService(factory)
    output = service.stream_generate(Prompt("system", "user"), GenerationConfig())
    assert [chunk async for chunk in output] == ["", "山", "中有雾"]
    metadata = recorder.record_span.call_args.kwargs["metadata"]
    assert metadata["first_text_ms"] >= 0
    assert metadata["chunk_count"] == 2
    assert metadata["largest_chunk_chars"] == 3
    assert metadata["content_length"] == 4


@pytest.mark.asyncio
async def test_dynamic_llm_service_closes_old_provider_when_cache_key_changes():
    profiles = [
        _profile("p1", model="model-a"),
        _profile("p2", model="model-b"),
    ]
    factory = _FakeFactory(profiles)
    service = DynamicLLMService(factory)

    async with service._acquire_provider(GenerationConfig()) as first:
        assert not first.closed
    factory.control_service.index = 1
    async with service._acquire_provider(GenerationConfig()) as second:
        assert not second.closed

    assert first is factory.providers["p1"]
    assert second is factory.providers["p2"]
    assert factory.providers["p1"].closed is True
    assert factory.providers["p1"].close_count == 1
    assert factory.providers["p2"].closed is False


@pytest.mark.asyncio
async def test_dynamic_llm_service_reuses_provider_when_cache_key_is_stable():
    profiles = [_profile("p1", model="model-a")]
    factory = _FakeFactory(profiles)
    service = DynamicLLMService(factory)

    async with service._acquire_provider(GenerationConfig()) as first:
        assert not first.closed
    async with service._acquire_provider(GenerationConfig()) as second:
        assert not second.closed

    assert first is second
    assert factory.providers["p1"].closed is False


@pytest.mark.asyncio
async def test_dynamic_llm_service_aclose_closes_cached_provider_and_clears_cache():
    profiles = [_profile("p1", model="model-a")]
    factory = _FakeFactory(profiles)
    service = DynamicLLMService(factory)

    async with service._acquire_provider(GenerationConfig()) as provider:
        assert not provider.closed
    await service.aclose()

    assert provider.closed is True
    assert not service._providers


@pytest.mark.asyncio
async def test_dynamic_llm_service_close_fallback_handles_provider_clients_without_aclose():
    service = DynamicLLMService(_FakeFactory([_profile("p1", model="model-a")]))
    provider = _ProviderWithoutAclose()
    service.factory.providers["p1"] = provider
    async with service._acquire_provider(GenerationConfig()):
        pass

    await service.aclose()

    assert provider._http_client_sync.is_closed is True
    assert provider._http_client.closed is True
    assert not service._providers


@pytest.mark.asyncio
async def test_role_switch_and_save_leave_inflight_provider_alive():
    profiles = [_profile(key, model=key) for key in ("old", "cheap", "new")]
    factory = _FakeFactory(profiles)
    service = DynamicLLMService(factory)

    async with service._acquire_provider(GenerationConfig()) as active:
        async with service._acquire_provider(GenerationConfig(model_role="cheap")) as cheap:
            assert not active.closed
        factory.control_service.index = 2
        async with service._acquire_provider(GenerationConfig()) as updated:
            assert updated.name == "new"
            assert not active.closed
        assert not cheap.closed
    assert active.close_count == 1
    await service.aclose()
    assert cheap.close_count == updated.close_count == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("update", [
    {"api_key": "same-key-new"},
    {"network": ModelNetwork(mode="custom", url="http://localhost:7890")},
    {"extra_body": {"thinking": {"type": "disabled"}}},
    {"extra_headers": {"X-Test": "fresh"}},
    {"extra_query": {"v": 2}},
    {"api_id": "openai_responses"},
])
async def test_cache_invalidates_when_credentials_or_options_change(update):
    profile = _profile("p", model="model")
    profile.api_key = "same-key-old"
    factory = _FakeFactory([profile, profile.model_copy(update=update)])
    service = DynamicLLMService(factory)
    async with service._acquire_provider(GenerationConfig()) as old:
        factory.providers["p"] = _FakeProvider("replacement")
        factory.control_service.index = 1
        async with service._acquire_provider(GenerationConfig()) as new:
            assert new is not old
            assert not old.closed
    assert old.closed
    await service.aclose()


async def test_worker_owns_and_closes_only_its_connections():
    import asyncio
    factory = _FakeFactory([_profile("one", model="demo")])
    factory.create_from_profile = lambda profile: _FakeProvider(profile.id)
    service = DynamicLLMService(factory)

    async def run_worker():
        async with service._acquire_provider(GenerationConfig()) as client:
            pass
        await service.close_worker_clients()
        return client

    async with service._acquire_provider(GenerationConfig()) as main:
        other = await asyncio.to_thread(lambda: asyncio.run(run_worker()))
        assert other is not main and other.closed and not main.closed
    await service.aclose()
    assert main.closed
