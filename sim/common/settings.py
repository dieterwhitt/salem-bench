# dieter whittngham
# 12/03/2026
import os
from pathlib import Path

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, NonNegativeInt, PositiveInt, SecretStr


class Config(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_min_length=1)


class ChatCycles(Config):
    """Bidding and speaking rounds per chat phase. Zero skips its chat."""

    opening: NonNegativeInt = 1
    discussion: NonNegativeInt = 3
    voting: NonNegativeInt = 2
    defense: NonNegativeInt = 2
    judgement: NonNegativeInt = 2
    last_words: NonNegativeInt = 1
    night: NonNegativeInt = 2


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


class Settings(Config):
    """Game limits measured in characters and chat cycles."""

    message_char_limit: PositiveInt = 150
    will_char_limit: PositiveInt = 1000
    scratch_space_char_limit: PositiveInt = 2000
    chat_cycles_per_phase: ChatCycles = ChatCycles()
    models: Models = Models()

    @classmethod
    def load(cls, path: Path) -> "Settings":
        """Read and validate the YAML game settings."""
        return cls.model_validate(yaml.safe_load(path.read_text()))


class Connection(BaseModel):
    """Private endpoint and API key for an OpenAI-compatible provider."""

    base_url: SecretStr
    api_key: SecretStr


def load_connections(
    models: Models, path: Path = Path(".env")
) -> dict[str, Connection]:
    """Pair each configured model name with its endpoint and key."""
    env = dotenv_values(path, interpolate=False) | dict(os.environ)

    def secret(key: str) -> SecretStr:
        """Require a nonempty credential without exposing it in errors."""
        value = (env.get(key) or "").strip()
        if not value:
            raise ValueError(f"Missing model setting {key}")
        return SecretStr(value)

    connections: dict[str, Connection] = {}
    for name in sorted(models.references()):
        prefix = models.credential_env_prefixes.get(name, "MODEL")
        connections[name] = Connection(base_url=secret(f"{prefix}_BASE_URL"),
                                       api_key=secret(f"{prefix}_API_KEY"))
    return connections
