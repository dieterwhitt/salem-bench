# dieter whittngham
# 12/03/2026
import os
import re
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
    """Model profile references for each faction and the optional override."""

    town: str = "default"
    mafia: str = "default"
    neutral: str = "default"
    override: ModelOverride | None = None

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
    """Private OpenAI-compatible endpoint, key and provider model ID."""

    base_url: SecretStr
    api_key: SecretStr
    model_name: SecretStr


def load_connections(models: Models, path: Path = Path(".env")) -> dict[str, Connection]:
    """Resolve YAML references against environment and dotenv model triples."""
    env = dotenv_values(path, interpolate=False) | dict(os.environ)
    profiles: dict[str, str] = {"default": "MODEL"}
    for key in env:
        if match := re.fullmatch(r"(MODEL_([A-Z0-9_]+))_NAME", key):
            profiles[match[2].lower()] = match[1]

    connections: dict[str, Connection] = {}
    for name in sorted(models.references()):
        prefix = profiles.get(name)
        if prefix is None:
            matches = [p for p in profiles.values() if env.get(f"{p}_NAME") == name]
            if len(matches) != 1:
                raise ValueError(f"Expected one model profile for {name!r}")
            prefix = matches[0]
        fields: dict[str, str] = {}
        for field, suffix in (("base_url", "BASE_URL"), ("api_key", "API_KEY"),
                              ("model_name", "NAME")):
            key = f"{prefix}_{suffix}"
            value = env.get(key)
            if not value or not value.strip():
                raise ValueError(f"Missing model setting {key}")
            fields[field] = value.strip()
        connections[name] = Connection(**fields)
    return connections
