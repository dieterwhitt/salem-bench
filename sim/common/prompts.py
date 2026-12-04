# dieter whittngham
# 12/03/2026
from functools import cache
from pathlib import Path

from sim.common.role import Role
from sim.common.settings import DEFAULT_AGENT_TURN_TIMEOUT_SECONDS
from sim.roles import RANKED_ROLES

COMMON_PROMPTS = Path(__file__).with_name("prompts")
ROLE_DIR = Path(__file__).resolve().parents[1] / "roles"


@cache
def _template(path: Path) -> str:
    """Read each Markdown template once per simulator process."""
    return path.read_text(encoding="utf-8").strip()


def prompt(name: str, **fields) -> str:
    """Fill a trusted template with the facts visible on this turn."""
    return _template(COMMON_PROMPTS / f"{name}.md").format(**fields)


def role_card(role: type[Role]) -> str:
    """Read the public rules for a role from its own directory."""
    module = role.__module__.rsplit(".", 1)[-1]
    return _template(ROLE_DIR / module / "prompt.md")


@cache
def system_prompt(
    agent_turn_timeout_seconds: int = DEFAULT_AGENT_TURN_TIMEOUT_SECONDS,
) -> str:
    """Build the shared rules and time limit for this game."""
    cards = "\n\n".join(role_card(role) for role in RANKED_ROLES)
    return prompt("system", role_cards=cards,
                  agent_turn_timeout_seconds=agent_turn_timeout_seconds)
