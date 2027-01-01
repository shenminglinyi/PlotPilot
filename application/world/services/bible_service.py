"""Bible 应用服务"""
from typing import TYPE_CHECKING, Optional, Protocol

from domain.bible.entities.bible import Bible
from domain.bible.entities.character import Character
from domain.bible.entities.world_setting import WorldSetting
from domain.bible.entities.location import Location
from domain.bible.entities.timeline_note import TimelineNote
from domain.bible.entities.style_note import StyleNote
from domain.bible.value_objects.character_id import CharacterId
from domain.novel.entities.novel import Novel, NovelStage
from domain.novel.value_objects.novel_id import NovelId
from domain.bible.repositories.bible_repository import BibleRepository
from domain.novel.repositories.novel_repository import NovelRepository
from domain.novel.repositories.chapter_repository import ChapterRepository
from domain.shared.exceptions import EntityNotFoundError, InvalidOperationError
from application.world.dtos.bible_dto import BibleDTO, CharacterDTO

if TYPE_CHECKING:
    from application.world.services.bible_location_triple_sync import BibleLocationTripleSyncService


class CharacterAnchorUpdateRepository(Protocol):
    """支持角色锚点行级更新的仓储能力。"""

    def update_character_anchors(
        self,
        novel_id: str,
        character_id: str,
        *,
        mental_state: str,
        verbal_tic: str,
        idle_behavior: str,
    ) -> None:
        """更新角色声线锚点。"""


class BibleService:
    """Bible 应用服务"""

    def __init__(
        self,
        bible_repository: BibleRepository,
        novel_repository: Optional[NovelRepository] = None,
        chapter_repository: Optional[ChapterRepository] = None,
        location_triple_sync: Optional["BibleLocationTripleSyncService"] = None,
        unified_character_repository=None,
    ):
        """初始化服务

        Args:
            bible_repository: Bible 仓储
            location_triple_sync: 可选；保存 Bible 后将 locations 同步到 triples
            unified_character_repository: 可选；保存 Bible 后同步写入 unified_characters 表
        """
        self.bible_repository = bible_repository
        self._novel_repository = novel_repository
        self._chapter_repository = chapter_repository
        self._location_triple_sync = location_triple_sync
        self._unified_char_repo = unified_character_repository

    def _validate_locations_forest(self, locations: list) -> None:
        from domain.bible.bible_location_tree import validate_location_forest

        forest = [{"id": ld.id, "parent_id": getattr(ld, "parent_id", None)} for ld in locations]
        validate_location_forest(forest)

    def _sync_location_triples(self, novel_id: str, bible: Bible) -> None:
        if self._location_triple_sync is None:
            return
        locs = [
            {
                "id": loc.id.strip(),
                "name": loc.name.strip(),
                "parent_id": loc.parent_id,
                "type": (loc.location_type or "").strip(),
            }
            for loc in bible.locations
        ]
        self._location_triple_sync.sync_from_locations(novel_id, locs)

    def create_bible(self, bible_id: str, novel_id: str) -> BibleDTO:
        """创建 Bible

        Args:
            bible_id: Bible ID
            novel_id: 小说 ID

        Returns:
            BibleDTO
        """
        # 兼容：部分入口可能先写 chapters/story_nodes，但 novels 主表尚未创建，导致 Bible 外键失败。
        # 这里兜底确保 novels(id) 存在，避免 500。
        if self._novel_repository is not None:
            existing = self._novel_repository.get_by_id(NovelId(novel_id))
            if existing is None:
                target = 30
                if self._chapter_repository is not None:
                    try:
                        n = len(self._chapter_repository.list_by_novel(NovelId(novel_id)))
                        target = max(target, n or 0)
                    except Exception:
                        pass
                placeholder = Novel(
                    id=NovelId(novel_id),
                    title=novel_id,
                    author="未知作者",
                    target_chapters=target,
                    premise="",
                    stage=NovelStage.PLANNING,
                )
                self._novel_repository.save(placeholder)

        bible = Bible(id=bible_id, novel_id=NovelId(novel_id))
        self.bible_repository.save(bible)
        return BibleDTO.from_domain(bible)

    def add_character(
        self,
        novel_id: str,
        character_id: str,
        name: str,
        description: str,
        relationships: list = None,
        *,
        role: str = "",
        gender: str = "",
        age: str = "",
        appearance: str = "",
        personality: str = "",
        background: str = "",
        core_motivation: str = "",
        inner_lack: str = "",
        public_profile: str = "",
        hidden_profile: str = "",
        reveal_chapter: int = None,
        mental_state: str = "NORMAL",
        mental_state_reason: str = "",
        verbal_tic: str = "",
        idle_behavior: str = "",
        core_belief: str = "",
        moral_taboos: list = None,
        voice_profile: dict = None,
        active_wounds: list = None,
    ) -> BibleDTO:
        """添加人物

        Args:
            novel_id: 小说 ID
            character_id: 人物 ID
            name: 人物名称
            description: 人物描述
            relationships: 人物关系列表

        Returns:
            更新后的 BibleDTO

        Raises:
            EntityNotFoundError: 如果 Bible 不存在
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        character = Character(
            id=CharacterId(character_id),
            name=name,
            description=description,
            relationships=relationships or [],
            role=role or "",
            gender=gender or "",
            age=age or "",
            appearance=appearance or "",
            personality=personality or "",
            background=background or "",
            core_motivation=core_motivation or "",
            inner_lack=inner_lack or "",
            public_profile=public_profile or "",
            hidden_profile=hidden_profile or "",
            reveal_chapter=reveal_chapter,
            mental_state=mental_state or "NORMAL",
            mental_state_reason=mental_state_reason or "",
            verbal_tic=verbal_tic or "",
            idle_behavior=idle_behavior or "",
            core_belief=core_belief or "",
            moral_taboos=list(moral_taboos or []),
            voice_profile=dict(voice_profile or {}),
            active_wounds=list(active_wounds or []),
        )
        bible.add_character(character)
        append = getattr(self.bible_repository, "append_character", None)
        if append is not None:
            append(bible, character)
        else:
            self.bible_repository.save(bible)
            self._sync_to_unified_characters(novel_id, bible)

        return BibleDTO.from_domain(bible)

    def upsert_character(
        self,
        novel_id: str,
        character_id: str,
        name: str,
        description: str,
        relationships: list = None,
        *,
        role: str = "",
        gender: str = "",
        age: str = "",
        appearance: str = "",
        personality: str = "",
        background: str = "",
        core_motivation: str = "",
        inner_lack: str = "",
        public_profile: str = "",
        hidden_profile: str = "",
        reveal_chapter: int = None,
        mental_state: str = "NORMAL",
        mental_state_reason: str = "",
        verbal_tic: str = "",
        idle_behavior: str = "",
        core_belief: str = "",
        moral_taboos: list = None,
        voice_profile: dict = None,
        active_wounds: list = None,
    ) -> BibleDTO:
        """添加或更新人物，供可重放的 AI Invocation 提交使用。"""
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        character = bible.get_character(CharacterId(character_id))
        if character is None:
            return self.add_character(
                novel_id=novel_id,
                character_id=character_id,
                name=name,
                description=description,
                relationships=relationships,
                role=role,
                gender=gender,
                age=age,
                appearance=appearance,
                personality=personality,
                background=background,
                core_motivation=core_motivation,
                inner_lack=inner_lack,
                public_profile=public_profile,
                hidden_profile=hidden_profile,
                reveal_chapter=reveal_chapter,
                mental_state=mental_state,
                mental_state_reason=mental_state_reason,
                verbal_tic=verbal_tic,
                idle_behavior=idle_behavior,
                core_belief=core_belief,
                moral_taboos=moral_taboos,
                voice_profile=voice_profile,
                active_wounds=active_wounds,
            )

        character.name = name
        character.description = description
        character.relationships = list(relationships or [])
        character.role = role or ""
        character.gender = gender or ""
        character.age = age or ""
        character.appearance = appearance or ""
        character.personality = personality or ""
        character.background = background or ""
        character.core_motivation = core_motivation or ""
        character.inner_lack = inner_lack or ""
        character.public_profile = public_profile or ""
        character.hidden_profile = hidden_profile or ""
        character.reveal_chapter = reveal_chapter
        character.mental_state = mental_state or "NORMAL"
        character.mental_state_reason = mental_state_reason or ""
        character.verbal_tic = verbal_tic or ""
        character.idle_behavior = idle_behavior or ""
        character.core_belief = core_belief or ""
        character.moral_taboos = list(moral_taboos or [])
        character.voice_profile = dict(voice_profile or {})
        character.active_wounds = list(active_wounds or [])

        self.bible_repository.save(bible)
        self._sync_to_unified_characters(novel_id, bible)
        return BibleDTO.from_domain(bible)

    def update_character_voice_anchors(
        self,
        novel_id: str,
        character_id: str,
        *,
        mental_state: str,
        verbal_tic: str,
        idle_behavior: str,
    ) -> CharacterDTO:
        """更新角色声线锚点。

        优先使用仓储提供的行级更新能力；通用仓储没有该能力时，回退到
        ``get_by_novel_id -> 修改聚合 -> save`` 的读改写路径。两条路径都显式校验
        Bible 与 Character 存在，避免把运行时能力差异以未实现异常暴露给
        API 层。
        """
        repo = self.bible_repository
        normalized_mental_state = mental_state or "NORMAL"
        normalized_verbal_tic = verbal_tic or ""
        normalized_idle_behavior = idle_behavior or ""

        updater = getattr(repo, "update_character_anchors", None)
        if callable(updater):
            updater(
                novel_id,
                character_id,
                mental_state=normalized_mental_state,
                verbal_tic=normalized_verbal_tic,
                idle_behavior=normalized_idle_behavior,
            )
            bible, ch = self._get_bible_and_character(novel_id, character_id)
            self._sync_to_unified_characters(novel_id, bible)
            return CharacterDTO.from_domain(ch)

        if not callable(getattr(repo, "get_by_novel_id", None)) or not callable(getattr(repo, "save", None)):
            raise InvalidOperationError("Bible 仓储缺少角色锚点读改写所需的 get_by_novel_id/save 能力")

        bible, ch = self._get_bible_and_character(novel_id, character_id)
        ch.mental_state = normalized_mental_state
        ch.verbal_tic = normalized_verbal_tic
        ch.idle_behavior = normalized_idle_behavior
        repo.save(bible)
        self._sync_to_unified_characters(novel_id, bible)
        return CharacterDTO.from_domain(ch)

    def _get_bible_and_character(self, novel_id: str, character_id: str) -> tuple[Bible, Character]:
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")
        ch = bible.get_character(CharacterId(character_id))
        if ch is None:
            raise EntityNotFoundError("Character", character_id)
        return bible, ch

    def build_character_voice_anchor_section(self, novel_id: str) -> str:
        """供章节/节拍 System 提示：非空锚点拼成一段。"""
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if not bible:
            return ""
        lines: list[str] = []
        for c in bible.characters:
            ms = (getattr(c, "mental_state", None) or "").strip()
            vt = (getattr(c, "verbal_tic", None) or "").strip()
            ib = (getattr(c, "idle_behavior", None) or "").strip()
            if not vt and not ib and (not ms or ms.upper() == "NORMAL"):
                continue
            parts = [f"- {c.name}"]
            if ms and ms.upper() != "NORMAL":
                parts.append(f"心理状态：{ms}")
            if vt:
                parts.append(f"口头禅：{vt}")
            if ib:
                parts.append(f"待机动作/小动作：{ib}")
            lines.append(" ".join(parts))
        return "\n".join(lines) if lines else ""

    def add_world_setting(
        self,
        novel_id: str,
        setting_id: str,
        name: str,
        description: str,
        setting_type: str
    ) -> BibleDTO:
        """添加世界设定

        Args:
            novel_id: 小说 ID
            setting_id: 设定 ID
            name: 设定名称
            description: 设定描述
            setting_type: 设定类型

        Returns:
            更新后的 BibleDTO

        Raises:
            EntityNotFoundError: 如果 Bible 不存在
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        setting = WorldSetting(
            id=setting_id,
            name=name,
            description=description,
            setting_type=setting_type
        )
        bible.add_world_setting(setting)
        self.bible_repository.save(bible)

        return BibleDTO.from_domain(bible)

    def add_location(
        self,
        novel_id: str,
        location_id: str,
        name: str,
        description: str,
        location_type: str,
        connections: list = None,
        parent_id: Optional[str] = None,
    ) -> BibleDTO:
        """添加地点

        Args:
            novel_id: 小说 ID
            location_id: 地点 ID
            name: 地点名称
            description: 地点描述
            location_type: 地点类型
            connections: 地点关系列表

        Returns:
            更新后的 BibleDTO

        Raises:
            EntityNotFoundError: 如果 Bible 不存在
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        pid = parent_id.strip() if isinstance(parent_id, str) and parent_id.strip() else None
        location = Location(
            id=location_id,
            name=name,
            description=description,
            location_type=location_type,
            connections=connections or [],
            parent_id=pid,
        )
        bible.add_location(location)
        from domain.bible.bible_location_tree import validate_location_forest

        validate_location_forest(
            [{"id": loc.id, "parent_id": loc.parent_id} for loc in bible.locations]
        )
        self.bible_repository.save(bible)
        self._sync_location_triples(novel_id, bible)

        return BibleDTO.from_domain(bible)

    def add_timeline_note(
        self,
        novel_id: str,
        note_id: str,
        event: str,
        time_point: str,
        description: str
    ) -> BibleDTO:
        """添加时间线笔记

        Args:
            novel_id: 小说 ID
            note_id: 笔记 ID
            event: 事件
            time_point: 时间点
            description: 描述

        Returns:
            更新后的 BibleDTO

        Raises:
            EntityNotFoundError: 如果 Bible 不存在
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        note = TimelineNote(
            id=note_id,
            event=event,
            time_point=time_point,
            description=description
        )
        bible.add_timeline_note(note)
        self.bible_repository.save(bible)

        return BibleDTO.from_domain(bible)

    def opening_style(self, novel_id: str) -> str:
        opening = self._novel_repository.get_opening(novel_id) if self._novel_repository else None
        return opening["style"] if opening else ""

    def set_author_style(self, novel_id: str, content: str) -> None:
        self.ensure_bible_for_novel(novel_id)
        self.bible_repository.set_author_style(NovelId(novel_id), content.strip())

    def add_style_note(
        self,
        novel_id: str,
        note_id: str,
        category: str,
        content: str
    ) -> BibleDTO:
        """添加风格笔记

        Args:
            novel_id: 小说 ID
            note_id: 笔记 ID
            category: 类别
            content: 内容

        Returns:
            更新后的 BibleDTO

        Raises:
            EntityNotFoundError: 如果 Bible 不存在
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        note = StyleNote(
            id=note_id,
            category=category,
            content=content
        )
        bible.add_style_note(note)
        self.bible_repository.save(bible)

        return BibleDTO.from_domain(bible)

    def get_bible_by_novel(self, novel_id: str) -> Optional[BibleDTO]:
        """根据小说 ID 获取 Bible

        Args:
            novel_id: 小说 ID

        Returns:
            BibleDTO 或 None
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            return None
        return BibleDTO.from_domain(bible)

    def ensure_bible_for_novel(self, novel_id: str) -> BibleDTO:
        """若小说已在库但未建 Bible 行，则创建空 Bible 并返回。

        新书创建后轮询工作台时常见「先读到小说再读 Bible」，避免无端 404。
        若 novel_id 指向的小说不存在：抛出 EntityNotFoundError(Novel)。
        """
        dto = self.get_bible_by_novel(novel_id)
        if dto is not None:
            return dto
        if self._novel_repository is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")
        novel = self._novel_repository.get_by_id(NovelId(novel_id))
        if novel is None:
            raise EntityNotFoundError("Novel", novel_id)
        return self.create_bible(f"{novel_id}-bible", novel_id)

    def update_bible(
        self,
        novel_id: str,
        characters: list,
        world_settings: list,
        locations: list,
        timeline_notes: list,
        style_notes: list
    ) -> BibleDTO:
        """批量更新 Bible 的所有数据

        Args:
            novel_id: 小说 ID
            characters: 人物列表
            world_settings: 世界设定列表
            locations: 地点列表
            timeline_notes: 时间线笔记列表
            style_notes: 风格笔记列表

        Returns:
            更新后的 BibleDTO

        Raises:
            EntityNotFoundError: 如果 Bible 不存在
        """
        bible = self.bible_repository.get_by_novel_id(NovelId(novel_id))
        if bible is None:
            raise EntityNotFoundError("Bible", f"for novel {novel_id}")

        self._validate_locations_forest(locations)

        # 记录改名前的 id→name 映射，用于 save 后同步刷新 story_nodes
        prev_name_by_id = {c.character_id.value: c.name for c in bible.characters}
        prev_chars = {c.character_id.value: c for c in bible.characters}

        # 清空现有数据
        bible._characters = []
        bible._world_settings = []
        bible._locations = []
        bible._timeline_notes = []
        bible._style_notes = []

        # 添加新的人物（锚点字段：请求未传则沿用库内旧值，避免整本保存冲掉沙盒写入）
        for char_data in characters:
            prev = prev_chars.get(char_data.id)
            if getattr(char_data, "gender", None) is not None:
                gender = char_data.gender or ""
            elif prev is not None:
                gender = getattr(prev, "gender", None) or ""
            else:
                gender = ""
            if getattr(char_data, "role", None) is not None:
                role = char_data.role or ""
            elif prev is not None:
                role = getattr(prev, "role", None) or ""
            else:
                role = ""
            if getattr(char_data, "age", None) is not None:
                age = char_data.age or ""
            elif prev is not None:
                age = getattr(prev, "age", None) or ""
            else:
                age = ""
            if getattr(char_data, "appearance", None) is not None:
                appearance = char_data.appearance or ""
            elif prev is not None:
                appearance = getattr(prev, "appearance", None) or ""
            else:
                appearance = ""
            if getattr(char_data, "personality", None) is not None:
                personality = char_data.personality or ""
            elif prev is not None:
                personality = getattr(prev, "personality", None) or ""
            else:
                personality = ""
            if getattr(char_data, "background", None) is not None:
                background = char_data.background or ""
            elif prev is not None:
                background = getattr(prev, "background", None) or ""
            else:
                background = ""
            if getattr(char_data, "core_motivation", None) is not None:
                core_motivation = char_data.core_motivation or ""
            elif prev is not None:
                core_motivation = getattr(prev, "core_motivation", None) or ""
            else:
                core_motivation = ""
            if getattr(char_data, "inner_lack", None) is not None:
                inner_lack = char_data.inner_lack or ""
            elif prev is not None:
                inner_lack = getattr(prev, "inner_lack", None) or ""
            else:
                inner_lack = ""
            if char_data.mental_state is not None:
                ms = char_data.mental_state or "NORMAL"
            elif prev is not None:
                ms = getattr(prev, "mental_state", None) or "NORMAL"
            else:
                ms = "NORMAL"
            if char_data.verbal_tic is not None:
                vt = char_data.verbal_tic or ""
            elif prev is not None:
                vt = getattr(prev, "verbal_tic", None) or ""
            else:
                vt = ""
            if char_data.idle_behavior is not None:
                ib = char_data.idle_behavior or ""
            elif prev is not None:
                ib = getattr(prev, "idle_behavior", None) or ""
            else:
                ib = ""
            if getattr(char_data, "mental_state_reason", None) is not None:
                msr = char_data.mental_state_reason or ""
            elif prev is not None:
                msr = getattr(prev, "mental_state_reason", None) or ""
            else:
                msr = ""
            if getattr(char_data, "public_profile", None) is not None:
                pub = char_data.public_profile or ""
            elif prev is not None:
                pub = getattr(prev, "public_profile", None) or ""
            else:
                pub = ""
            if getattr(char_data, "hidden_profile", None) is not None:
                hid = char_data.hidden_profile or ""
            elif prev is not None:
                hid = getattr(prev, "hidden_profile", None) or ""
            else:
                hid = ""
            if getattr(char_data, "reveal_chapter", None) is not None:
                rev = char_data.reveal_chapter
            elif prev is not None:
                rev = getattr(prev, "reveal_chapter", None)
            else:
                rev = None
            if getattr(char_data, "core_belief", None) is not None:
                cb = char_data.core_belief or ""
            elif prev is not None:
                cb = getattr(prev, "core_belief", None) or ""
            else:
                cb = ""
            if getattr(char_data, "moral_taboos", None) is not None:
                mt = list(char_data.moral_taboos or [])
            elif prev is not None:
                mt = list(getattr(prev, "moral_taboos", None) or [])
            else:
                mt = []
            if getattr(char_data, "voice_profile", None) is not None:
                vp = dict(char_data.voice_profile or {})
            elif prev is not None:
                vp = dict(getattr(prev, "voice_profile", None) or {})
            else:
                vp = {}
            if getattr(char_data, "active_wounds", None) is not None:
                aw = list(char_data.active_wounds or [])
            elif prev is not None:
                aw = list(getattr(prev, "active_wounds", None) or [])
            else:
                aw = []
            character = Character(
                id=CharacterId(char_data.id),
                name=char_data.name,
                description=char_data.description,
                relationships=char_data.relationships,
                role=role,
                gender=gender,
                age=age,
                appearance=appearance,
                personality=personality,
                background=background,
                core_motivation=core_motivation,
                inner_lack=inner_lack,
                public_profile=pub,
                hidden_profile=hid,
                reveal_chapter=rev,
                mental_state=ms,
                mental_state_reason=msr,
                verbal_tic=vt,
                idle_behavior=ib,
                core_belief=cb,
                moral_taboos=mt,
                voice_profile=vp,
                active_wounds=aw,
            )
            bible._characters.append(character)

        # 添加新的世界设定
        for setting_data in world_settings:
            setting = WorldSetting(
                id=setting_data.id,
                name=setting_data.name,
                description=setting_data.description,
                setting_type=setting_data.setting_type
            )
            bible._world_settings.append(setting)

        # 添加新的地点
        for loc_data in locations:
            raw_pid = getattr(loc_data, "parent_id", None)
            pid = raw_pid.strip() if isinstance(raw_pid, str) and raw_pid.strip() else None
            location = Location(
                id=loc_data.id,
                name=loc_data.name,
                description=loc_data.description,
                location_type=loc_data.location_type,
                parent_id=pid,
            )
            bible._locations.append(location)

        # 添加新的时间线笔记
        for note_data in timeline_notes:
            note = TimelineNote(
                id=note_data.id,
                event=note_data.event,
                time_point=note_data.time_point,
                description=note_data.description
            )
            bible._timeline_notes.append(note)

        # 添加新的风格笔记
        for note_data in style_notes:
            note = StyleNote(
                id=note_data.id,
                category=note_data.category,
                content=note_data.content
            )
            bible._style_notes.append(note)

        self.bible_repository.save(bible)
        self._sync_location_triples(novel_id, bible)
        self._sync_to_unified_characters(novel_id, bible)

        # 批量刷新结构节点里的旧人名（改名后大纲仍用旧名会导致生成时出现旧名）
        self._propagate_character_renames(novel_id, prev_name_by_id, characters)

        return BibleDTO.from_domain(bible)

    def _sync_to_unified_characters(self, novel_id: str, bible: Bible) -> None:
        """将 Bible 角色写入 unified_characters（INSERT OR REPLACE）。

        当 unified_character_repository 未注入时静默跳过，向后兼容。
        """
        if self._unified_char_repo is None:
            return
        import logging
        logger = logging.getLogger(__name__)
        try:
            from domain.character.entities.character import Character as UnifiedCharacter
            from domain.character.value_objects.character_id import CharacterId as UCId

            for char in bible.characters:
                char_id = char.character_id.value
                try:
                    unified = UnifiedCharacter(
                        id=UCId(char_id),
                        novel_id=novel_id,
                        name=char.name,
                        description=getattr(char, "description", "") or "",
                        gender=getattr(char, "gender", "") or "",
                        age=getattr(char, "age", "") or "",
                        appearance=getattr(char, "appearance", "") or "",
                        personality=getattr(char, "personality", "") or "",
                        background=getattr(char, "background", "") or "",
                        core_motivation=getattr(char, "core_motivation", "") or "",
                        inner_lack=getattr(char, "inner_lack", "") or "",
                        public_profile=getattr(char, "public_profile", "") or "",
                        hidden_profile=getattr(char, "hidden_profile", "") or "",
                        reveal_chapter=getattr(char, "reveal_chapter", None),
                        role=getattr(char, "role", "") or "",
                        verbal_tic=getattr(char, "verbal_tic", "") or "",
                        idle_behavior=getattr(char, "idle_behavior", "") or "",
                        core_belief=getattr(char, "core_belief", "") or "",
                        moral_taboos=list(getattr(char, "moral_taboos", None) or []),
                        active_wounds=list(getattr(char, "active_wounds", None) or []),
                        mental_state=getattr(char, "mental_state", "NORMAL") or "NORMAL",
                        mental_state_reason=getattr(char, "mental_state_reason", "") or "",
                    )
                    self._unified_char_repo.save(unified)
                except Exception as char_err:
                    logger.warning(f"sync unified_characters failed for {char.name}: {char_err}")
        except Exception as e:
            logger.warning(f"_sync_to_unified_characters failed: {e}")

    def _propagate_character_renames(
        self,
        novel_id: str,
        prev_name_by_id: dict,
        new_characters: list,
    ) -> None:
        """对比改名前后的人名，将变化批量写入 story_nodes 的文本字段。

        设计原则：
        - 只处理同一 character_id 下的人名变更（不影响 id 不变的角色）。
        - 通过 StoryNodeRepository.bulk_replace_text_sync 做原地 SQLite replace()，
          单次 UPDATE 处理整个 novel，微秒级，不占 LLM token。
        - 失败静默（改名刷新是可选增益，不阻断主流程）。
        """
        import logging
        _log = logging.getLogger(__name__)

        try:
            from application.paths import get_db_path
            from infrastructure.persistence.database.story_node_repository import StoryNodeRepository

            renames = []
            for char_data in new_characters:
                cid = getattr(char_data, "id", None) or ""
                new_name = (getattr(char_data, "name", None) or "").strip()
                old_name = (prev_name_by_id.get(cid) or "").strip()
                if old_name and new_name and old_name != new_name:
                    renames.append((old_name, new_name))

            if not renames:
                return

            repo = StoryNodeRepository(str(get_db_path()))
            for old_name, new_name in renames:
                affected = repo.bulk_replace_text_sync(novel_id, old_name, new_name)
                if affected:
                    _log.info(
                        "story_nodes 人名替换：novel=%s %s → %s，影响 %d 行",
                        novel_id, old_name, new_name, affected,
                    )
        except Exception as exc:
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "story_nodes 人名替换失败（不影响主流程）: %s", exc
            )
