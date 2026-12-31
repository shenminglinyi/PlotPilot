"""OpenAI 嵌入服务实现"""
from typing import List, Optional

import httpx
from infrastructure.ai.url_utils import is_local_openai_endpoint, normalize_openai_base_url
from openai import AsyncOpenAI
from domain.ai.services.embedding_service import EmbeddingService
from infrastructure.ai.embedding_environment import EmbeddingEnvironmentSettings
from infrastructure.ai.http_timeout import build_httpx_timeout
from infrastructure.ai.network import DEFAULT_ENDPOINTS, ModelNetwork


class OpenAIEmbeddingService(EmbeddingService):
    """OpenAI 兼容的文本嵌入（具体模型 ID 由配置或环境变量提供，不在代码中写死）。"""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        network: Optional[ModelNetwork] = None,
    ):
        """初始化 OpenAI 嵌入服务

        Args:
            api_key: API 密钥（不传则从环境变量读取）
            base_url: 自定义端点（不传则从环境变量读取）
            model: 模型名称（不传则从环境变量 EMBEDDING_MODEL 读取）

        Raises:
            ValueError: 如果 API Key 或模型 ID 未设置
        """
        env = EmbeddingEnvironmentSettings.from_env()
        _base_url = normalize_openai_base_url(base_url or env.base_url)
        _api_key = (api_key or "").strip()
        if not _api_key:
            if is_local_openai_endpoint(_base_url):
                _api_key = "lm-studio"
            elif _base_url == normalize_openai_base_url(env.base_url):
                _api_key = env.api_key if _base_url else env.api_key_with_openai_fallback
        if not _api_key:
            if not _base_url:
                raise ValueError("EMBEDDING_API_KEY or OPENAI_API_KEY environment variable is required")
            raise ValueError("请填写嵌入网关的 API Key")
        resolved = (model or env.model or "").strip()
        if not resolved:
            raise ValueError(
                "未配置嵌入模型 ID：请在数据库 embedding 设置中填写 model，或设置环境变量 EMBEDDING_MODEL。"
            )
        self._http_client = httpx.AsyncClient(
            timeout=build_httpx_timeout(env.http_timeout_settings),
            **(network or ModelNetwork()).client_options(_base_url or DEFAULT_ENDPOINTS["openai"]),
        )
        self.client = AsyncOpenAI(
            api_key=_api_key,
            base_url=_base_url,
            max_retries=0,
            http_client=self._http_client,
        )
        self.model = resolved
        self._dimension: int = 0

    @classmethod
    def from_config(cls, config: dict) -> "OpenAIEmbeddingService":
        """从配置字典创建实例（供数据库配置使用）。

        Args:
            config: 包含 api_key, base_url, model 的字典

        Returns:
            OpenAIEmbeddingService 实例
        """
        return cls(
            api_key=config.get("api_key", ""),
            base_url=config.get("base_url") or None,
            model=config.get("model"),
        )

    def get_dimension(self) -> int:
        return self._dimension

    async def _vectors(self, value: str | List[str]) -> List[List[float]]:
        response = await self.client.embeddings.create(
            model=self.model, input=value, encoding_format="float",
        )
        count = 1 if isinstance(value, str) else len(value)
        if len(response.data) != count:
            raise ValueError("嵌入服务返回的向量数量与输入不符")
        # Some compatible gateways return batches out of order.
        vectors = [None] * count
        for position, item in enumerate(response.data):
            index = getattr(item, "index", None)
            if not isinstance(index, int):
                index = position
            if not 0 <= index < count or vectors[index] is not None:
                raise ValueError("嵌入服务返回了无效或重复的向量序号")
            vectors[index] = item.embedding
        dimension = self._dimension or len(vectors[0])
        if not dimension or any(len(v) != dimension for v in vectors):
            raise ValueError("嵌入向量为空或维度不一致，请检查模型与索引")
        self._dimension = dimension
        return vectors

    async def _probe_dimension(self) -> None:
        if self._dimension > 0:
            return
        await self._vectors("dim_probe")

    async def embed(self, text: str) -> List[float]:
        """生成单个文本的嵌入向量

        Args:
            text: 要嵌入的文本

        Returns:
            浮点数列表，表示文本的向量表示

        Raises:
            ValueError: 如果文本为空
            RuntimeError: 如果嵌入生成失败
        """
        if not text or not text.strip():
            raise ValueError("Text cannot be empty")

        try:
            return (await self._vectors(text))[0]
        except Exception as e:
            raise RuntimeError(f"Failed to generate embedding: {str(e)}") from e

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """批量生成文本的嵌入向量

        Args:
            texts: 要嵌入的文本列表

        Returns:
            嵌入向量列表，每个元素对应一个输入文本的向量

        Raises:
            ValueError: 如果文本列表为空或包含空文本
            RuntimeError: 如果嵌入生成失败
        """
        if not texts:
            raise ValueError("Texts list cannot be empty")

        if any(not text or not text.strip() for text in texts):
            raise ValueError("All texts must be non-empty")

        try:
            return await self._vectors(texts)
        except Exception as e:
            raise RuntimeError(f"Failed to generate embeddings: {str(e)}") from e
