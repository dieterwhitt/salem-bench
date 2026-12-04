# dieter whittngham
# 12/03/2026
import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import dotenv_values
from pydantic import (BaseModel, ConfigDict, HttpUrl, NonNegativeInt, PositiveInt,
                      SecretStr)

DEFAULT_AGENT_TURN_TIMEOUT_SECONDS = 120


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_min_length=1)


class ChatCycles(Config):
    """Bidding and speaking rounds per chat phase. Zero skips its chat."""

    opening: NonNegativeInt = 1
    discussion: NonNegativeInt = 2
    voting: NonNegativeInt = 1
    defense: NonNegativeInt = 1
    judgement: NonNegativeInt = 2
    last_words: NonNegativeInt = 1
    night: NonNegativeInt = 2
    postgame: NonNegativeInt = 2


class ModelOverride(Config):
    """Guarantee one seat with this role and assign its model."""

    role: str
    model: str


class Models(Config):
    """Provider model names used by each faction and the optional override."""

    town: str = "gpt-6.2-sol"
    mafia: str = "gpt-6.2-sol"
    neutral: str = "gpt-6.2-sol"
    override: ModelOverride | None = None
    credential_env_prefixes: dict[str, str] = {} # model name to env prefix

    def references(self) -> set[str]:
        """Return the connections needed for this game."""
        names = {self.town, self.mafia, self.neutral}
        if self.override:
            names.add(self.override.model)
        return names


class LangSmith(Config):
    """Optional destination for LangChain agent traces."""

    tracing_enabled: bool = False
    endpoint_url: HttpUrl = HttpUrl("https://api.smith.langchain.com")
    project_name: str = "salem-sim"


class Settings(Config):
    """Game limits, model selections and optional tracing."""

    agent_turn_timeout_seconds: PositiveInt = DEFAULT_AGENT_TURN_TIMEOUT_SECONDS
    message_char_limit: PositiveInt = 125
    will_char_limit: PositiveInt = 1000
    scratch_space_char_limit: PositiveInt = 2000
    # how speakers with the same bid take their turns within each chat room
    chat_speech_mode: Literal["batched_by_bid", "sequential"] = "sequential"
    daily_chat_credits: NonNegativeInt = 2 # starting balance for each living seat
    additional_chat_credits_per_trial: NonNegativeInt = 1 # refill on nomination
    chat_cycles_per_phase: ChatCycles = ChatCycles()
    models: Models = Models()
    langsmith: LangSmith = LangSmith()

    @property
    def day_chat_credit_cap(self) -> int:
        """Allow a player to bank at most one trial refill above the daily grant."""
        return self.daily_chat_credits + self.additional_chat_credits_per_trial

    @classmethod
    def load(cls, path: Path) -> "Settings":
        """Read and validate the YAML game settings."""
        return cls.model_validate(yaml.safe_load(path.read_text()))


class Connection(BaseModel):
    """Private endpoint and API key for an OpenAI-compatible provider."""

    base_url: SecretStr
    api_key: SecretStr


def secret_values(path: Path = Path(".env")) -> dict[str, str | None]:
    """Read secrets from dotenv with process environment overrides."""
    return dotenv_values(path, interpolate=False) | dict(os.environ)


def required_secret(env: dict[str, str | None], name: str) -> SecretStr:
    """Require a nonempty credential without exposing it in errors."""
    value = (env.get(name) or "").strip()
    if not value:
        raise ValueError(f"Missing required setting {name}")
    return SecretStr(value)


def load_connections(
    models: Models, path: Path = Path(".env")
) -> dict[str, Connection]:
    """Pair each configured model name with its endpoint and key."""
    env = secret_values(path)
    connections: dict[str, Connection] = {}
    for name in sorted(models.references()):
        prefix = models.credential_env_prefixes.get(name, "MODEL")
        connections[name] = Connection(
            base_url=required_secret(env, f"{prefix}_BASE_URL"),
            api_key=required_secret(env, f"{prefix}_API_KEY"))
    return connections
