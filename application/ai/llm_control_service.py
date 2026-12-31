from __future__ import annotations

import asyncio
import json
import logging
from functools import cache
from time import perf_counter
from typing import Any, Callable, Dict, List, Literal, Optional

from pydantic import BaseModel, Field, ConfigDict, field_validator, model_validator

from domain.ai.services.llm_service import GenerationConfig, LLMService
from infrastructure.ai.llm_environment import (
    ARK_DEFAULT_BASE_URL, ATLAS_CLOUD_DEFAULT_BASE_URL, ATLAS_CLOUD_DEFAULT_MODEL, LLMEnvironmentSettings,
)
from infrastructure.ai.network import DEFAULT_ENDPOINTS, ModelNetwork
from infrastructure.ai.url_utils import (
    OpenAIAPI,
    openai_api_for,
    normalize_anthropic_base_url,
    normalize_gemini_base_url,
    normalize_openai_base_url,
    is_local_openai_endpoint,
)
from infrastructure.persistence.database.connection import get_database
from infrastructure.persistence.database.write_dispatch import sqlite_writes_bypass_queue

logger = logging.getLogger(__name__)

DEFAULT_PROFILE_MAX_TOKENS = 8192
LLMProtocol = Literal['openai', 'anthropic', 'gemini']
LLMEndpointMode = Literal['unified', 'independent']

# 多角色端点：档案名固定（前端 llmProfiles.ts 使用同名），
# 运行时按角色解析 + 空字段继承主力
ROLE_MAIN = 'main'
ROLE_CHEAP = 'cheap'
ROLE_KNOWLEDGE = 'knowledge'
_ROLE_PROFILE_NAMES = {
    ROLE_MAIN: '主力模型',
    ROLE_CHEAP: '经济模型',
    ROLE_KNOWLEDGE: '知识图谱模型',
}


class LLMPreset(BaseModel):
    key: str
    label: str
    protocol: LLMProtocol
    default_base_url: str = ''
    default_model: str = ''
    description: str = ''
    tags: List[str] = Field(default_factory=list)


class LLMProfile(BaseModel):
    model_config = ConfigDict(extra='ignore')

    id: str
    name: str
    preset_key: str = 'custom-openai-compatible'
    protocol: LLMProtocol = 'openai'
    base_url: str = ''
    api_key: str = ''
    clear_api_key: bool = Field(default=False, exclude=True)
    model: str = ''
    temperature: float = 0.7
    max_tokens: int = DEFAULT_PROFILE_MAX_TOKENS
    timeout_seconds: int = 300
    extra_headers: Dict[str, str] = Field(default_factory=dict)
    extra_query: Dict[str, Any] = Field(default_factory=dict)
    extra_body: Dict[str, Any] = Field(default_factory=dict)
    notes: str = ''
    use_legacy_chat_completions: bool = False
    api_id: OpenAIAPI = ''
    network: ModelNetwork = Field(default_factory=ModelNetwork, exclude=True)
    thinking_mode: Literal['off', 'auto', 'on'] = 'off'

    @field_validator('temperature')
    @classmethod
    def _validate_temperature(cls, value: float) -> float:
        if not 0 <= value <= 2:
            raise ValueError('temperature must be between 0 and 2')
        return value

    @field_validator('max_tokens', 'timeout_seconds')
    @classmethod
    def _validate_positive_int(cls, value: int) -> int:
        if value <= 0:
            raise ValueError('value must be positive')
        return value

    @field_validator('extra_headers')
    @classmethod
    def _normalize_headers(cls, value: Dict[str, str]) -> Dict[str, str]:
        return {
            str(k).strip(): str(v).strip()
            for k, v in (value or {}).items()
            if str(k).strip() and str(v).strip()
        }


class LLMControlConfig(BaseModel):
    network: ModelNetwork = Field(default_factory=ModelNetwork)
    version: int = 1
    active_profile_id: Optional[str] = None
    #: 统一 = 单档案主力端点；独立 = 主力 / 经济 / 知识图谱 等分档案（持久化在 llm_config_meta）
    endpoint_mode: LLMEndpointMode = 'unified'
    profiles: List[LLMProfile] = Field(default_factory=list)

    @model_validator(mode='after')
    def _validate_active_profile(self) -> 'LLMControlConfig':
        for profile in self.profiles:
            profile.network = self.network
        if not self.profiles:
            return self
        ids = [profile.id for profile in self.profiles]
        if not self.active_profile_id or self.active_profile_id not in ids:
            self.active_profile_id = ids[0]
        if self.endpoint_mode not in ('unified', 'independent'):
            self.endpoint_mode = 'unified'
        return self


class LLMRuntimeSummary(BaseModel):
    source: Literal['profile', 'mock']
    api_id: str = ''
    active_profile_id: Optional[str] = None
    active_profile_name: Optional[str] = None
    protocol: Optional[LLMProtocol] = None
    model: Optional[str] = None
    base_url: Optional[str] = None
    using_mock: bool = False
    reason: Optional[str] = None


class LLMControlPanelData(BaseModel):
    config: LLMControlConfig
    presets: List[LLMPreset]
    runtime: LLMRuntimeSummary


class LLMTestResult(BaseModel):
    network_route: str = ""
    ok: bool
    provider_label: str
    model: str
    latency_ms: int
    api_id: str = ''
    preview: str = ''
    error: Optional[str] = None


class LLMControlService:
    """LLM 控制面板服务 —— 配置全部持久化到 SQLite（llm_profiles + llm_config_meta 表）。"""

    # ---- 内部 DB 辅助 ------------------------------------------------

    def _db(self):
        return get_database()

    def _row_to_profile(self, row: dict) -> LLMProfile:
        return LLMProfile(
            id=row['id'],
            name=row['name'],
            preset_key=row['preset_key'],
            protocol=row['protocol'],
            base_url=row['base_url'] or '',
            api_key=row['api_key'] or '',
            model=row['model'] or '',
            temperature=row['temperature'],
            max_tokens=int(row.get('max_tokens') or DEFAULT_PROFILE_MAX_TOKENS),
            timeout_seconds=row['timeout_seconds'],
            extra_headers=json.loads(row.get('extra_headers') or '{}'),
            extra_query=json.loads(row.get('extra_query') or '{}'),
            extra_body=json.loads(row.get('extra_body') or '{}'),
            notes=row['notes'] or '',
            use_legacy_chat_completions=bool(row.get('use_legacy_chat_completions', 0)),
            thinking_mode=row.get('thinking_mode') or 'off',
            api_id=row.get('api_id') or '',
        )

    def _profile_to_row(self, p: LLMProfile) -> dict:
        return dict(
            id=p.id,
            name=p.name,
            preset_key=p.preset_key,
            protocol=p.protocol,
            base_url=p.base_url,
            api_key=p.api_key,
            model=p.model,
            temperature=p.temperature,
            max_tokens=p.max_tokens,
            timeout_seconds=p.timeout_seconds,
            extra_headers=json.dumps(p.extra_headers, ensure_ascii=False),
            extra_query=json.dumps(p.extra_query, ensure_ascii=False),
            extra_body=json.dumps(p.extra_body, ensure_ascii=False),
            notes=p.notes,
            use_legacy_chat_completions=int(p.use_legacy_chat_completions),
            thinking_mode=p.thinking_mode,
            api_id=p.api_id,
        )

    # ---- 公共接口（保持与原文件版一致）----------------------------------

    @staticmethod
    @cache
    def get_presets() -> List[LLMPreset]:
        return [
            LLMPreset(
                key='custom-openai-compatible',
                label='OpenAI 兼容 / 国产通用',
                protocol='openai',
                default_base_url='',
                default_model='',
                description='适用于所有 OpenAI-compatible 网关：OpenAI、DeepSeek、Qwen、GLM、豆包、SiliconFlow、OpenRouter 等。',
                tags=['custom', 'openai-compatible', 'domestic'],
            ),
            LLMPreset(
                key='lm-studio',
                label='LM Studio · 本机',
                protocol='openai',
                default_base_url='http://127.0.0.1:1234/v1',
                default_model='',
                description='启动本机服务后选择已加载的模型。未开启认证时可留空密钥。',
                tags=['local', 'openai-compatible'],
            ),
            LLMPreset(
                key='magpie',
                label='Magpie · 本机网关',
                protocol='openai',
                default_base_url='http://127.0.0.1:3425/v1',
                default_model='',
                description='本机 Magpie 聚合网关（默认端口 3425），接入一次即可在各任务中分别选用不同模型；未开启网关密钥时可留空。',
                tags=['local', 'openai-compatible'],
            ),
            LLMPreset(
                key='openai-official',
                label='OpenAI 官方',
                protocol='openai',
                default_base_url='https://api.openai.com/v1',
                default_model='',
                description='官方接口默认使用 Responses，也可手动选择 Chat Completions。',
                tags=['official'],
            ),
            LLMPreset(
                key='minimax-openai',
                label='MiniMax（OpenAI 兼容）',
                protocol='openai',
                default_base_url='https://api.minimax.cn/v1',
                default_model='',
                description='MiniMax 官方 OpenAI-compatible 接口；模型名以官方文档为准（MiniMax-M3 / M2 系列）。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='minimax-anthropic-cn',
                label='MiniMax（Claude 兼容 · .cn）',
                protocol='anthropic',
                default_base_url='https://api.minimax.cn/anthropic',
                default_model='',
                description='MiniMax Anthropic-compatible 接口；模型名以官方文档为准（MiniMax-M3 / M2 系列）。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='xiaomi-mimo',
                label='Xiaomi MiMo',
                protocol='openai',
                default_base_url='https://api.xiaomimimo.com/v1',
                default_model='',
                description='小米 MiMo OpenAI-compatible 接口；模型名以官方文档为准（mimo-v2.6 系列）。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='minimax-anthropic',
                label='MiniMax（Claude 兼容 · .com）',
                protocol='anthropic',
                default_base_url='https://api.minimaxi.com/anthropic',
                default_model='MiniMax-M2.7',
                description='支持自定义模型 ID，使用 Bearer 认证。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='atlascloud',
                label='Atlas Cloud',
                protocol='openai',
                default_base_url=ATLAS_CLOUD_DEFAULT_BASE_URL,
                default_model=ATLAS_CLOUD_DEFAULT_MODEL,
                description='Atlas Cloud OpenAI-compatible 接口，支持统一访问多种文本模型。',
                tags=['cloud', 'openai-compatible', 'preset'],
            ),
            LLMPreset(
                key='claude-official',
                label='Claude / Anthropic 官方',
                protocol='anthropic',
                default_base_url='https://api.anthropic.com',
                default_model='',
                description='Anthropic Messages 接口；也可接入 Claude-compatible 网关。请填写网关文档中的模型 ID。',
                tags=['official'],
            ),
            LLMPreset(
                key='gemini-official',
                label='Gemini / Google 官方',
                protocol='gemini',
                default_base_url='https://generativelanguage.googleapis.com/v1beta',
                default_model='',
                description='Gemini generateContent / streamGenerateContent 接口。请填写 Google 文档中的模型 ID。',
                tags=['official'],
            ),
            LLMPreset(
                key='deepseek',
                label='DeepSeek',
                protocol='openai',
                default_base_url='https://api.deepseek.com/v1',
                default_model='',
                description='DeepSeek 官方 OpenAI-compatible 接口。模型名以官方文档为准。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='qwen-dashscope',
                label='Qwen / DashScope',
                protocol='openai',
                default_base_url='https://dashscope.aliyuncs.com/compatible-mode/v1',
                default_model='',
                description='阿里云百炼 / DashScope OpenAI-compatible 接口。模型名以控制台为准。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='glm-openai',
                label='智谱 GLM（OpenAI 兼容）',
                protocol='openai',
                default_base_url='https://open.bigmodel.cn/api/paas/v4',
                default_model='',
                description='智谱 OpenAI-compatible 接口。模型名以智谱文档为准。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='glm-anthropic',
                label='智谱 GLM（Claude 兼容）',
                protocol='anthropic',
                default_base_url='https://open.bigmodel.cn/api/anthropic',
                default_model='',
                description='智谱 Anthropic-compatible 接口。模型名以智谱文档为准。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='doubao-ark',
                label='火山方舟 · 按量推理',
                protocol='openai',
                default_base_url=ARK_DEFAULT_BASE_URL,
                default_model='',
                description='使用按量推理密钥和模型 ID 或接入点 ID。此地址不抵扣套餐额度。',
                tags=['domestic', 'preset'],
            ),
            LLMPreset(
                key='ark-agent-plan',
                label='火山方舟 · Agent Plan',
                protocol='openai',
                default_base_url='https://ark.cn-beijing.volces.com/api/plan/v3',
                default_model='ark-code-latest',
                description='使用 Agent Plan 专属密钥。可直接使用 ark-code-latest，或填写套餐支持的模型名。',
                tags=['domestic', 'preset', 'plan'],
            ),
            LLMPreset(
                key='ark-coding-plan',
                label='火山方舟 · Coding Plan',
                protocol='openai',
                default_base_url='https://ark.cn-beijing.volces.com/api/coding/v3',
                default_model='ark-code-latest',
                description='使用 Coding Plan 专属密钥。可直接使用 ark-code-latest，或填写套餐支持的模型名。',
                tags=['domestic', 'preset', 'plan'],
            ),
        ]

    @classmethod
    @cache
    def get_preset_map(cls) -> Dict[str, LLMPreset]:
        return {preset.key: preset for preset in cls.get_presets()}

    def get_control_panel_data(self) -> LLMControlPanelData:
        config = self.get_config()
        return LLMControlPanelData(
            config=config,
            presets=self.get_presets(),
            runtime=self.get_runtime_summary(config),
        )

    def get_config(self) -> LLMControlConfig:
        """从数据库读取完整配置；空库时自动写入初始默认值。"""
        # 同一份 SQLite 快照，避免并发切换档案时混读旧档案和新 active_id。
        rows = self._db().fetch_all("""
            SELECT p.*,
                (SELECT value FROM llm_config_meta WHERE key = 'active_profile_id') AS active_id,
                (SELECT value FROM llm_config_meta WHERE key = 'endpoint_mode') AS endpoint_mode,
                (SELECT value FROM llm_config_meta WHERE key = 'model_network') AS model_network
            FROM llm_profiles AS p ORDER BY sort_order, created_at
        """)
        profiles = [self._normalize_profile(self._row_to_profile(row)) for row in rows]

        if not profiles:
            return self.save_config(self._build_initial_config())

        active_id = rows[0]['active_id']
        # 校验 active_id 是否在当前 profiles 中
        valid_ids = {p.id for p in profiles}
        if not active_id or active_id not in valid_ids:
            active_id = profiles[0].id

        endpoint_mode = rows[0]['endpoint_mode']
        if endpoint_mode not in ('unified', 'independent'):
            endpoint_mode = self._infer_endpoint_mode_from_profiles(profiles)
        return LLMControlConfig(
            version=1,
            active_profile_id=active_id,
            network=ModelNetwork.model_validate_json(rows[0].get("model_network") or "{}"),
            endpoint_mode=endpoint_mode,  # type: ignore[arg-type]
            profiles=profiles,
        )

    @staticmethod
    def _infer_endpoint_mode_from_profiles(profiles: List[LLMProfile]) -> LLMEndpointMode:
        """无 meta 时的向后兼容：存在「经济模型」「知识图谱模型」档案则视为独立端点 UI。"""
        for p in profiles:
            n = p.name or ''
            if '经济模型' in n or '知识图谱' in n or '知识图谱模型' in n:
                return 'independent'
        return 'unified'

    def save_config(self, config: LLMControlConfig) -> LLMControlConfig:
        """将配置全量写入数据库（先清后写）。"""
        sanitized = self._sanitize_config(config)
        db = self._db()

        # 设置需要写后立即可读。一次事务内替换所有档案，失败时保留原配置。
        with sqlite_writes_bypass_queue(), db.transaction() as conn:
            # A blank field from a partial editor is not a request to revoke a key.
            # Retain it only for the very same profile, protocol and resolved endpoint.
            stored = {row["id"]: row for row in conn.execute(
                "SELECT id, protocol, base_url, preset_key, api_key FROM llm_profiles"
            )}
            for profile in sanitized.profiles:
                old = stored.get(profile.id)
                if profile.clear_api_key:
                    profile.api_key = ""
                    profile.clear_api_key = False
                elif old and not profile.api_key and old["protocol"] == profile.protocol:
                    previous = LLMProfile(id=profile.id, name=profile.name, protocol=old["protocol"],
                                          base_url=old["base_url"] or "", preset_key=old["preset_key"] or "")
                    if self.resolve_profile(previous).base_url == self.resolve_profile(profile).base_url:
                        profile.api_key = old["api_key"] or ""
            conn.execute("DELETE FROM llm_profiles")
            for key, value in (
                ('active_profile_id', sanitized.active_profile_id or ''),
                ('endpoint_mode', sanitized.endpoint_mode),
                ('model_network', sanitized.network.model_dump_json()),
            ):
                conn.execute("INSERT OR REPLACE INTO llm_config_meta (key, value) VALUES (?, ?)", (key, value))
            for index, profile in enumerate(sanitized.profiles):
                row = self._profile_to_row(profile)
                row['sort_order'] = index
                conn.execute("""
                    INSERT INTO llm_profiles (
                        id, name, preset_key, protocol, base_url, api_key, model,
                        temperature, max_tokens, timeout_seconds,
                        extra_headers, extra_query, extra_body, notes,
                        use_legacy_chat_completions, api_id, thinking_mode, sort_order
                    ) VALUES (
                        :id, :name, :preset_key, :protocol, :base_url, :api_key, :model,
                        :temperature, :max_tokens, :timeout_seconds,
                        :extra_headers, :extra_query, :extra_body, :notes,
                        :use_legacy_chat_completions, :api_id, :thinking_mode, :sort_order
                    )
                """, row)

        logger.info("LLM 配置已保存到数据库 (%d 个 profiles)", len(sanitized.profiles))
        return sanitized

    def get_active_profile(self, config: Optional[LLMControlConfig] = None) -> Optional[LLMProfile]:
        cfg = config or self.get_config()
        if not cfg.profiles:
            return None
        target_id = cfg.active_profile_id
        for profile in cfg.profiles:
            if profile.id == target_id:
                return profile
        return cfg.profiles[0]

    def _normalize_profile(self, profile: LLMProfile) -> LLMProfile:
        """修正过期预设标签，始终保留用户填写的网关路径与模型。"""
        raw = profile.base_url.strip()
        base = self._normalize_base_url(profile.protocol, raw)
        if raw:
            preset = next(
                (p for p in self.get_presets() if p.protocol == profile.protocol and p.default_base_url == base),
                None,
            )
        else:
            preset = self.get_preset_map().get(profile.preset_key)
            if preset and preset.protocol != profile.protocol:
                preset = None
        api_id = profile.api_id
        if profile.protocol != 'openai':
            api_id = ''
        elif not api_id and raw.rstrip('/').lower().endswith(('/responses', '/chat/completions')):
            api_id = openai_api_for(raw, profile.model, use_legacy_chat_completions=profile.use_legacy_chat_completions)
        return profile.model_copy(update={
            'preset_key': preset.key if preset else 'custom-openai-compatible',
            'api_key': profile.api_key.strip(),
            'base_url': base,
            'model': profile.model.strip(),
            'api_id': api_id,
            'use_legacy_chat_completions': profile.protocol == 'openai' and (
                api_id == 'openai_chat' if api_id else profile.use_legacy_chat_completions
            ),
        })

    def resolve_profile(self, profile: LLMProfile) -> LLMProfile:
        profile = self._normalize_profile(profile)
        preset = self.get_preset_map().get(profile.preset_key)
        if preset and preset.protocol == profile.protocol:
            profile = profile.model_copy(update={
                'base_url': profile.base_url or preset.default_base_url,
                'model': profile.model or preset.default_model,
            })
        if profile.protocol == 'openai' and not profile.api_key and is_local_openai_endpoint(profile.base_url):
            # SDK requires a nonempty token. Never persist it or reuse a cloud key.
            return profile.model_copy(update={'api_key': 'lm-studio'})
        return profile

    @staticmethod
    def effective_api_id(profile: LLMProfile) -> str:
        if profile.protocol != 'openai':
            return profile.protocol
        return openai_api_for(profile.base_url, profile.model, api_id=profile.api_id,
                              use_legacy_chat_completions=profile.use_legacy_chat_completions)

    def resolve_active_profile(self, config: Optional[LLMControlConfig] = None) -> Optional[LLMProfile]:
        active = self.get_active_profile(config)
        if active is None:
            return None
        return self.resolve_profile(active)

    # ---- 多角色端点解析（统一/独立模式路由通道） ----------------------

    def get_role_profile(self, role: str, config: Optional[LLMControlConfig] = None) -> Optional[LLMProfile]:
        """按角色取原始档案：main=当前激活主力；其余按固定档案名匹配。"""
        if role == ROLE_MAIN or not role:
            return self.get_active_profile(config)
        cfg = config or self.get_config()
        target_name = _ROLE_PROFILE_NAMES.get(role)
        if not target_name:
            return self.get_active_profile(config)
        for profile in cfg.profiles:
            if profile.name == target_name:
                return profile
        return None

    def resolve_role_profile(self, role: str, config: Optional[LLMControlConfig] = None) -> Optional[LLMProfile]:
        """按角色解析可用端点（继承 + 回退语义，路由通道唯一入口）：

        - 统一模式 / 未知角色 / 角色档案不存在 / 档案缺 model：一律回退
          主力档案（独立配置残缺不应让任务报错）
        - 独立模式且角色档案配了 model：
          * API Key 留空 → 仅同协议且同网关时继承主力 Key
          * Base URL 留空 → 协议同主力则跟随主力 URL，否则回协议预设
            （跨协议硬继承会把 OpenAI 网关地址发给 Anthropic 客户端）
        """
        cfg = config or self.get_config()
        main = self.resolve_profile(self.get_active_profile(cfg)) if cfg.profiles else None
        if cfg.endpoint_mode != 'independent' or role == ROLE_MAIN or not role:
            return main
        role_profile = self.get_role_profile(role, cfg)
        if role_profile is None or not role_profile.model.strip():
            return main
        return self.resolve_with_main(role_profile, main)

    def resolve_with_main(self, profile: LLMProfile, main: Optional[LLMProfile]) -> LLMProfile:
        """只允许同协议、同端点的任务档案共用主力密钥。"""
        resolved = self.resolve_profile(profile)
        if main is None or main.protocol != resolved.protocol:
            return resolved
        main = self.resolve_profile(main)
        if resolved.base_url and resolved.base_url != main.base_url:
            return resolved
        inherit_api = not resolved.base_url and not resolved.api_id and not resolved.use_legacy_chat_completions
        return self.resolve_profile(resolved.model_copy(update={
            'api_key': resolved.api_key or main.api_key,
            'base_url': resolved.base_url or main.base_url,
            'api_id': main.api_id if inherit_api else resolved.api_id,
            'use_legacy_chat_completions': (
                main.use_legacy_chat_completions if inherit_api else resolved.use_legacy_chat_completions
            ),
        }))

    def get_runtime_summary(self, config: Optional[LLMControlConfig] = None) -> LLMRuntimeSummary:
        profile = self.resolve_active_profile(config)
        if profile is None:
            return LLMRuntimeSummary(
                source='mock',
                using_mock=True,
                reason='未找到任何 LLM 配置：AI 生成请求将直接报错，请先在「LLM 控制」中添加并激活模型档案',
            )

        if not profile.api_key.strip() or not profile.model.strip():
            return LLMRuntimeSummary(
                source='mock',
                active_profile_id=profile.id,
                active_profile_name=profile.name,
                protocol=profile.protocol,
                model=profile.model or None,
                base_url=profile.base_url or None,
                using_mock=True,
                reason='当前激活配置缺少 API Key 或模型名：AI 生成请求将直接报错，请先补全配置',
            )

        return LLMRuntimeSummary(
            source='profile',
            api_id=self.effective_api_id(profile),
            active_profile_id=profile.id,
            active_profile_name=profile.name,
            protocol=profile.protocol,
            model=profile.model,
            base_url=profile.base_url,
            using_mock=False,
        )

    async def test_profile_model(
        self,
        profile: LLMProfile,
        llm_service_factory: Callable[[LLMProfile], LLMService],
    ) -> LLMTestResult:
        resolved = self.resolve_profile(profile)
        if not resolved.api_key.strip() or not resolved.model.strip():
            return LLMTestResult(
                ok=False,
                provider_label=resolved.name,
                model=resolved.model or '',
                latency_ms=0,
                error='请先填写 API Key 与模型名后再测试',
            )
        started = perf_counter()
        llm_service = None
        api_id = self.effective_api_id(resolved)
        route = resolved.network.describe(resolved.base_url or DEFAULT_ENDPOINTS[resolved.protocol])
        try:
            llm_service = llm_service_factory(resolved)
            from domain.ai.value_objects.prompt import Prompt
            prompt = Prompt(
                system='你是连通性测试助手。',
                user='请只回复"连接成功"。',
            )
            config = GenerationConfig(
                model=resolved.model,
                max_tokens=min(resolved.max_tokens, 2048),
                temperature=resolved.temperature,
            )
            # 与正文写作走同一条流式路径，完整消费流，捕获中途失败。
            async with asyncio.timeout(min(90, resolved.timeout_seconds)):
                chunks = [chunk async for chunk in llm_service.stream_generate(prompt, config)]
            latency_ms = int((perf_counter() - started) * 1000)
            body = ''.join(chunks).strip()
            if not body:
                return LLMTestResult(
                    ok=False,
                    provider_label=resolved.name,
                    model=resolved.model or '',
                    latency_ms=latency_ms,
                    api_id=api_id,
                    network_route=route,
                    error=(
                        "模型返回了空内容。请核对：API Key 是否有效、模型名与协议是否匹配、"
                        "base_url 是否正确；若使用代理或网关，也可能是超时截断或限流。"
                    ),
                )
            preview = body.replace('\r', ' ').replace('\n', ' ')
            return LLMTestResult(
                ok=True,
                provider_label=resolved.name,
                model=resolved.model,
                latency_ms=latency_ms,
                api_id=api_id,
                network_route=route,
                preview=preview[:120],
            )
        except Exception as exc:
            latency_ms = int((perf_counter() - started) * 1000)
            err_text = str(exc).strip().replace(resolved.api_key, '[已隐藏]')
            if isinstance(exc, TimeoutError):
                err_text = '连接超时，请检查网关地址、网络或模型响应速度'
            elif not err_text:
                err_text = '连接失败，请检查网关地址与模型配置'
            return LLMTestResult(
                ok=False,
                provider_label=resolved.name,
                model=resolved.model or '',
                latency_ms=latency_ms,
                api_id=api_id,
                network_route=route,
                error=err_text,
            )
        finally:
            if llm_service is not None and hasattr(llm_service, 'aclose'):
                await llm_service.aclose()

    def _sanitize_config(self, config: LLMControlConfig) -> LLMControlConfig:
        profiles: List[LLMProfile] = []
        seen_ids: set = set()
        for index, profile in enumerate(config.profiles):
            candidate_id = profile.id.strip() or f'profile-{index + 1}'
            if candidate_id in seen_ids:
                candidate_id = f'{candidate_id}-{index + 1}'
            seen_ids.add(candidate_id)
            profiles.append(self._normalize_profile(profile.model_copy(update={
                'id': candidate_id,
                'name': profile.name.strip() or f'配置 {index + 1}',
            })))

        if not profiles:
            profiles = self._build_initial_config().profiles

        active_profile_id = config.active_profile_id if config.active_profile_id in {p.id for p in profiles} else profiles[0].id
        mode = config.endpoint_mode if config.endpoint_mode in ('unified', 'independent') else 'unified'
        return LLMControlConfig(
            version=1,
            active_profile_id=active_profile_id,
            network=config.network,
            endpoint_mode=mode,  # type: ignore[arg-type]
            profiles=profiles,
        )

    @staticmethod
    def _normalize_base_url(protocol: LLMProtocol, base_url: str) -> str:
        if protocol == 'anthropic':
            return normalize_anthropic_base_url(base_url) or ''
        if protocol == 'gemini':
            return normalize_gemini_base_url(base_url) or ''
        return normalize_openai_base_url(base_url) or ''

    def _build_initial_config(self) -> LLMControlConfig:
        profiles = [
            LLMProfile(
                id='openai-compatible-default',
                name='OpenAI 兼容 / 国产通用',
                preset_key='custom-openai-compatible',
                protocol='openai',
                base_url='',
                model='',
            ),
            LLMProfile(
                id='claude-official-default',
                name='Claude / Anthropic',
                preset_key='claude-official',
                protocol='anthropic',
                base_url='https://api.anthropic.com',
                model='',
            ),
            LLMProfile(
                id='gemini-official-default',
                name='Gemini / Google',
                preset_key='gemini-official',
                protocol='gemini',
                base_url='https://generativelanguage.googleapis.com/v1beta',
                model='',
            ),
        ]
        active_profile_id = profiles[0].id

        env = LLMEnvironmentSettings.from_env()

        anthropic_key = env.anthropic_api_key_with_token_fallback
        openai_key = env.openai_api_key
        gemini_key = env.gemini_api_key
        ark_key = env.ark_api_key

        atlascloud_key = env.atlascloud_api_key

        if env.minimax_api_key and (
            env.provider == 'minimax' or (
                not env.provider and not any((anthropic_key, openai_key, gemini_key, ark_key, atlascloud_key))
            )
        ):
            preset = self.get_preset_map()['minimax-anthropic']
            profiles[1] = profiles[1].model_copy(update={
                'name': 'MiniMax / Anthropic',
                'preset_key': preset.key,
                'api_key': env.minimax_api_key,
                'base_url': env.minimax_base_url or preset.default_base_url,
                'model': env.minimax_model or preset.default_model,
                'temperature': 1.0,
            })
            active_profile_id = profiles[1].id
        elif atlascloud_key and (
            env.provider == 'atlascloud'
            or (
                not env.provider
                and not any((anthropic_key, openai_key, gemini_key, ark_key))
            )
        ):
            profiles[0] = profiles[0].model_copy(update={
                'name': 'Atlas Cloud',
                'preset_key': 'atlascloud',
                'api_key': atlascloud_key,
                'base_url': env.atlascloud_base_url_or_default,
                'model': env.atlascloud_model_or_default,
            })
            active_profile_id = profiles[0].id
        elif anthropic_key and (env.provider == 'anthropic' or not env.provider):
            profiles[1] = profiles[1].model_copy(update={
                'api_key': anthropic_key,
                'base_url': env.anthropic_base_url or profiles[1].base_url,
                'model': env.anthropic_model or profiles[1].model,
            })
            active_profile_id = profiles[1].id
        elif openai_key and (env.provider == 'openai' or not env.provider):
            profiles[0] = profiles[0].model_copy(update={
                'name': 'OpenAI / 兼容网关',
                'preset_key': env.openai_preset_key,
                'api_key': openai_key,
                'base_url': env.openai_base_url,
                'model': env.openai_model,
            })
            active_profile_id = profiles[0].id
        elif gemini_key:
            profiles[2] = profiles[2].model_copy(update={
                'api_key': gemini_key,
                'base_url': env.gemini_base_url or profiles[2].base_url,
                'model': env.gemini_model or profiles[2].model,
            })
            active_profile_id = profiles[2].id
        elif ark_key:
            profiles[0] = profiles[0].model_copy(update={
                'name': '豆包 / Ark',
                'preset_key': 'doubao-ark',
                'api_key': ark_key,
                'base_url': env.ark_base_url_or_default,
                'model': env.ark_model,
            })
            active_profile_id = profiles[0].id

        return LLMControlConfig(
            version=1,
            active_profile_id=active_profile_id,
            endpoint_mode='unified',
            profiles=profiles,
        )
