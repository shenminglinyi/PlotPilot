"""Validate the small, declarative vocabulary shared by all generated settings."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt


class StoryData(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


Name = Annotated[str, Field(min_length=1, max_length=16)]
Detail = Annotated[str, Field(min_length=1, max_length=100)]
Score = Annotated[StrictInt, Field(ge=0, le=100)]
Delta = Annotated[StrictInt, Field(ge=-25, le=25)]


class Meter(StoryData):
    name: Name
    start: Score
    at: Score


class Character(StoryData):
    name: Name
    relation: str = Field(min_length=1, max_length=60)
    temperament: Detail
    drive: Detail
    voice: Detail
    boundary: Detail
    ties: dict[Name, Detail] = Field(default_factory=dict, max_length=4)
    subtext: str = Field(default="", max_length=160)
    example: str = Field(default="", max_length=140)


class PlayerContact(Character):
    trust: Score


class Mind(StoryData):
    """Only changed fields are emitted. No permanent traits can be patched here."""

    model_config = ConfigDict(extra="forbid")
    outlook: str | None = Field(None, max_length=100)
    knowledge: str | None = Field(None, max_length=100)
    plan: str | None = Field(None, max_length=100)
    memory: str | None = Field(None, max_length=100)

    def changes(self) -> dict[str, str]:
        return {key: value for key, value in self.model_dump().items() if value}


class Hook(StoryData):
    name: Name
    hook: Detail


class Bonus(Hook):
    title: Detail


class Premise(StoryData):
    world: dict[Name, Detail] = Field(default_factory=dict, max_length=8)
    lore: dict[Name, Detail] = Field(default_factory=dict, max_length=8)
    background: str = Field(min_length=1, max_length=220)
    experience: str = Field(min_length=1, max_length=180)


class StorySpec(Premise):
    model_config = ConfigDict(extra="forbid")
    mode: Literal["story"] = "story"
    cast: list[Character] = Field(min_length=1, max_length=5)


class GameSpec(Premise):
    mode: Literal["challenge"] = "challenge"
    cycle: Name
    meters: list[Meter] = Field(min_length=3, max_length=3)
    cast: list[PlayerContact] = Field(min_length=1, max_length=5)
    bonus: Bonus
    win: Detail
    loss: Detail


class Action(StoryData):
    title: Detail
    delta: dict[Name, Delta] = Field(default_factory=dict, max_length=3)


class Event(Hook):
    actions: list[Action] = Field(min_length=1, max_length=3)
