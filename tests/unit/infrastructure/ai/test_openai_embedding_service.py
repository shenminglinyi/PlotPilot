"""OpenAIEmbeddingService 测试"""
import os
import pytest
from unittest.mock import Mock, AsyncMock, patch
from infrastructure.ai.openai_embedding_service import OpenAIEmbeddingService

_EMBED_MODEL = "unit-test-embedding-model"


class TestOpenAIEmbeddingService:
    """OpenAIEmbeddingService 测试"""

    @pytest.fixture
    def service(self):
        """创建 service 实例"""
        env = {"OPENAI_API_KEY": "test-api-key", "EMBEDDING_MODEL": _EMBED_MODEL}
        with patch.dict(os.environ, env, clear=False):
            service = OpenAIEmbeddingService()
            yield service

    def test_initialization(self, service):
        """测试初始化"""
        assert service.client is not None
        assert service.model == _EMBED_MODEL

    def test_timeout_uses_embedding_environment(self):
        env = {
            "OPENAI_API_KEY": "test-api-key",
            "EMBEDDING_MODEL": _EMBED_MODEL,
            "EMBEDDING_TIMEOUT_SECONDS": "41",
            "EMBEDDING_CONNECT_TIMEOUT_SECONDS": "7",
            "EMBEDDING_READ_TIMEOUT_SECONDS": "31",
            "EMBEDDING_WRITE_TIMEOUT_SECONDS": "11",
            "EMBEDDING_POOL_TIMEOUT_SECONDS": "3",
        }
        with patch.dict(os.environ, env, clear=False):
            service = OpenAIEmbeddingService()

        timeout = service._http_client.timeout
        assert timeout.connect == 7.0
        assert timeout.read == 31.0
        assert timeout.write == 11.0
        assert timeout.pool == 3.0

    def test_get_dimension_before_embed(self, service):
        """首次嵌入前维度未知，返回 0"""
        assert service.get_dimension() == 0

    @pytest.mark.asyncio
    async def test_embed_single_text(self, service):
        """测试单个文本嵌入"""
        text = "Hello, world!"

        mock_response = Mock()
        mock_response.data = [Mock(embedding=[0.1] * 1536)]

        with patch.object(service.client.embeddings, 'create', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            result = await service.embed(text)

            assert len(result) == 1536
            assert all(isinstance(x, float) for x in result)
            assert result[0] == 0.1

            mock_create.assert_called_once_with(
                model=_EMBED_MODEL,
                encoding_format="float",
                input=text
            )

        assert service.get_dimension() == 1536

    @pytest.mark.asyncio
    async def test_embed_batch(self, service):
        """测试批量文本嵌入"""
        texts = ["Hello", "World", "Test"]

        mock_response = Mock()
        mock_response.data = [
            Mock(embedding=[0.1] * 1536),
            Mock(embedding=[0.2] * 1536),
            Mock(embedding=[0.3] * 1536)
        ]

        with patch.object(service.client.embeddings, 'create', new_callable=AsyncMock) as mock_create:
            mock_create.return_value = mock_response

            result = await service.embed_batch(texts)

            assert len(result) == 3
            assert all(len(embedding) == 1536 for embedding in result)
            assert result[0][0] == 0.1
            assert result[1][0] == 0.2
            assert result[2][0] == 0.3

            mock_create.assert_called_once_with(
                model=_EMBED_MODEL,
                encoding_format="float",
                input=texts
            )

    @pytest.mark.asyncio
    async def test_embed_empty_text(self, service):
        """测试空文本嵌入"""
        with pytest.raises(ValueError, match="Text cannot be empty"):
            await service.embed("")

    @pytest.mark.asyncio
    async def test_embed_batch_empty_list(self, service):
        """测试空列表批量嵌入"""
        with pytest.raises(ValueError, match="Texts list cannot be empty"):
            await service.embed_batch([])

    @pytest.mark.asyncio
    async def test_embed_batch_with_empty_text(self, service):
        """测试包含空文本的批量嵌入"""
        texts = ["Hello", "", "World"]

        with pytest.raises(ValueError, match="All texts must be non-empty"):
            await service.embed_batch(texts)

    @pytest.mark.asyncio
    async def test_embed_api_error(self, service):
        """测试 API 错误处理"""
        text = "Hello"

        with patch.object(service.client.embeddings, 'create', new_callable=AsyncMock) as mock_create:
            mock_create.side_effect = Exception("OpenAI API Error")

            with pytest.raises(RuntimeError, match="Failed to generate embedding"):
                await service.embed(text)

    def test_missing_api_key(self):
        """测试缺少 API key"""
        with patch.dict(os.environ, {}, clear=True):
            with pytest.raises(ValueError, match="OPENAI_API_KEY environment variable is required"):
                OpenAIEmbeddingService()

    def test_missing_model_id(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "k"}, clear=False):
            with patch.dict(os.environ, {"EMBEDDING_MODEL": ""}):
                with pytest.raises(ValueError, match="未配置嵌入模型 ID"):
                    OpenAIEmbeddingService()


@pytest.mark.skipif(
    os.getenv("OPENAI_API_KEY") is None or not (os.getenv("EMBEDDING_MODEL") or "").strip(),
    reason="需要 OPENAI_API_KEY 与 EMBEDDING_MODEL",
)
class TestOpenAIEmbeddingServiceIntegration:
    """OpenAIEmbeddingService 集成测试（需要真实 API key 与模型 ID）"""

    @pytest.fixture
    def service(self):
        """创建真实 service 实例"""
        return OpenAIEmbeddingService()

    @pytest.mark.asyncio
    async def test_real_embed_single(self, service):
        """测试真实单个文本嵌入"""
        text = "This is a test sentence."
        result = await service.embed(text)

        assert len(result) > 0
        assert all(isinstance(x, float) for x in result)

    @pytest.mark.asyncio
    async def test_real_embed_batch(self, service):
        """测试真实批量文本嵌入"""
        texts = ["First sentence.", "Second sentence.", "Third sentence."]
        result = await service.embed_batch(texts)

        assert len(result) == 3
        dim = len(result[0])
        assert all(len(embedding) == dim for embedding in result)
        assert all(isinstance(x, float) for embedding in result for x in embedding)

    @pytest.mark.asyncio
    async def test_real_dimension(self, service):
        """测试真实维度"""
        await service.embed("probe")
        assert service.get_dimension() > 0


@pytest.mark.asyncio
async def test_gateway_probe_and_batch_use_float_in_input_order(monkeypatch):
    import httpx
    import json

    seen = []

    def reply(request):
        data = json.loads(request.content)
        seen.append(data["encoding_format"])
        size = len(data["input"]) if isinstance(data["input"], list) else 1
        return httpx.Response(200, json={"data": [
            {"index": i, "embedding": [float(i), 1.0]} for i in reversed(range(size))
        ]})

    class LocalClient(httpx.AsyncClient):
        def __init__(self, **kwargs):
            super().__init__(transport=httpx.MockTransport(reply), **kwargs)

    monkeypatch.setenv("NO_PROXY", "*")
    monkeypatch.setattr(httpx, "AsyncClient", LocalClient)
    service = OpenAIEmbeddingService(api_key="test", base_url="https://test.invalid/v1", model="demo")
    try:
        await service._probe_dimension()
        assert service.get_dimension() == 2
        assert await service.embed("a") == [0.0, 1.0]
        assert await service.embed_batch(["a", "b"]) == [[0.0, 1.0], [1.0, 1.0]]
        assert seen == ["float"] * 3
    finally:
        await service.client.close()
