# dieter whittngham
# 12/03/2026
from functools import cache
from pathlib import Path

COMMON_PROMPTS = Path(__file__).with_name("prompts")
ROLE_DIR = Path(__file__).resolve().parents[1] / "roles"


@cache
def _template(path: Path) -> str:
    """Read each Markdown template once per simulator process."""
    return path.read_text(encoding="utf-8").strip()


def prompt(name: str, *, directory: Path = COMMON_PROMPTS, **fields) -> str:
    """Fill a trusted template with the facts visible on this turn."""
    return _template(directory / f"{name}.md").format(**fields)
