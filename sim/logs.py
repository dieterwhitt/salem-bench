# dieter whittngham
# 12/03/2026
import argparse
import os
import re
import sys
from pathlib import Path

LABELS = re.compile(r"^\[\d+ ([a-z ]+)\] \[([^]\n]+)\](?: \[([\w ]+)\])?")
CHANNEL_COLORS = {
    "Town chat": 32,
    "Mafia chat": 31,
    "Jailor chat": 33,
    "Dead chat": 35,
    "Medium seance": 95,
    "Whisper": 36,
}


def terminal_line(line: str) -> str:
    """Highlight event labels on a color terminal, preserving redirected text."""
    if not sys.stdout.isatty() or os.getenv("NO_COLOR") or os.getenv("TERM") == "dumb":
        return line
    # only the renderer should be able to send terminal control sequences
    line = re.sub(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]", lambda m: ascii(m[0])[1:-1],
                  line)
    labels = LABELS.match(line)
    if not labels:
        return line
    phase, audience, channel = labels.groups()
    color = 34 if phase.startswith("night") else 33
    if audience != "public":
        color = 36
    color = CHANNEL_COLORS.get(channel, color)
    return f"\x1b[1;{color}m{labels[0]}\x1b[0m{line[labels.end():]}"


def main() -> None:
    """Read a saved transcript with the same colors as a live game."""
    parser = argparse.ArgumentParser(description="Read a Town of Salem game log.")
    parser.add_argument("log", type=Path, help="path to a saved .log transcript")
    args = parser.parse_args()
    try:
        with args.log.open(encoding="utf-8") as transcript:
            for line in transcript:
                sys.stdout.write(terminal_line(line))
    except OSError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
