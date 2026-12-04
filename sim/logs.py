# dieter whittngham
# 12/03/2026
import argparse
import os
import re
import sys
from pathlib import Path

LABELS = re.compile(r"^\[\d+ ([a-z_ ]+)\] \[([^]\n]+)\](?: \[([\w ]+)\])?")
CHANNEL_COLORS = {
    "Town chat": 32,
    "Postgame chat": 92,
    "Mafia chat": 31,
    "Jailor chat": 33,
    "Dead chat": 35,
    "Medium seance": 95,
    "Whisper": 36,
}
PLAYER_ACTION = re.compile(r"^Player \d+(?: \([\w ]+\))? (?:voted )?([^.\n]+)\.")
RESULT_COLORS: dict[str, int] = {
    "guilty": 31, "innocent": 32, "abstain": 33,
    "is on trial": 33, "was acquitted": 32,
}


def bold(text: str, color: int) -> str:
    """Apply a terminal color to one span and reset it afterward."""
    return f"\x1b[1;{color}m{text}\x1b[0m"


def highlight_result(body: str, phase: str) -> str:
    """Color decisive words in a public game notice, preserving its text."""
    if phase == "end":
        winner, separator, seats = body.partition(". Winning seats:")
        if separator:
            return bold(winner, 35) + separator + seats
    if action := PLAYER_ACTION.match(body):
        phrase = action[1]
        color = 31 if phrase.startswith("died (") else RESULT_COLORS.get(phrase)
        if color is not None:
            start, end = action.span(1)
            return body[:start] + bold(phrase, color) + body[end:]
    return body


def terminal_line(line: str) -> str:
    """Highlight labels and public results on a color terminal."""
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
    body = line[labels.end():]
    if audience == "public" and channel is None and body.startswith(" "):
        body = " " + highlight_result(body[1:], phase)
    return bold(labels[0], color) + body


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
