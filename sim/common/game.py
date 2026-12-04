# dieter whittngham
# 12/03/2026
import json
import re
from collections.abc import Callable, Collection, Iterator
from dataclasses import dataclass
from itertools import groupby
from random import Random
from typing import Literal, NamedTuple

from sim.common.prompts import prompt
from sim.common.roster import Player
from sim.common.settings import Settings
from sim.common.stats import Death, GameStats
from sim.roles import Executioner, Godfather, Jester, Mafioso, Mayor


class EventLine(NamedTuple):
    """One event as seen by a particular viewer."""

    header: str # day, phase, visible audience and optional channel
    body: str # message with speaker aliases and indented continuation lines


@dataclass(frozen=True)
class Event:
    """One log entry, rendered at emission time to preserve historical roles."""

    day: int
    phase: str
    text: str # what an authorized player sees
    spectator: str # includes role labels and the identity of anonymous speakers
    audience: frozenset[int] | None # none is public, empty is spectator only
    channel: str | None = None # chat room, absent for game notices

    def visible_line(self, seat: int | None) -> EventLine | None:
        """Label the audience without disclosing other private recipients to players."""
        if self.audience is None:
            audience = "public"
        elif seat is None:
            names = ", ".join(f"Player {s}" for s in sorted(self.audience))
            audience = f"to {names}" if names else "spectator only"
        elif seat in self.audience:
            # other recipients can include an eavesdropping blackmailer
            audience = f"to Player {seat}"
        else:
            return None
        line = self.spectator if seat is None else self.text
        body = "\n    ".join(line.splitlines())
        channel = f" [{self.channel}]" if self.channel else ""
        return EventLine(f"[{self.day} {self.phase}] [{audience}]{channel}", body)

    def render(self, seat: int | None) -> str | None:
        """Render a transcript entry with its full header."""
        line = self.visible_line(seat)
        return " ".join(line) if line is not None else None


class Game:
    """Persistent board, role assignments and the single source of player views."""

    def __init__(self, players: dict[int, Player], settings: Settings, rng: Random,
                 on_event: Callable[[Event], None] | None = None):
        self.players = players # keyed by public seat number
        self.stats = GameStats(players) # measurements for the results report
        self.settings = settings
        self.rng = rng # resolves draws and ties
        self.on_event = on_event # optional live transcript sink
        self.events: list[Event] = [] # chronological public and private events
        self.day = 1 # night one follows day one
        self.phase: str # current phase used to label each event
        self.prisoner: int | None = None # jailor's selection for tonight
        self.last_death_day = 1 # first dawn starting a potentially deathless cycle
        self.begin_period("setup")
        self.show_living()
        for seat, player in players.items():
            role = player.role
            self.emit(f"Player {seat} was assigned {role.name}.", {seat})
            if isinstance(role, Executioner):
                eligible = [s for s, p in players.items()
                            if p.role.faction == "Town"
                            and p.role.name not in {"Mayor", "Jailor"}]
                role.target = rng.choice(eligible)
                self.emit(f"Your target is Player {role.target}.", {seat})
        mafia = [s for s, p in players.items() if p.role.faction == "Mafia"]
        for seat in mafia:
            self.emit(f"Player {seat} is your team's {self[seat].role.name}.", mafia)

    def __getitem__(self, seat: int) -> Player:
        return self.players[seat]

    @property
    def living(self) -> list[int]:
        """List living seats in stable order."""
        return [s for s, p in self.players.items() if p.alive]

    @property
    def full_moon(self) -> bool:
        """Determine whether the werewolf transforms tonight."""
        return self.day == 2 or self.day >= 4

    def revealed_mayor(self, seat: int) -> bool:
        """Check the publicly announced triple vote."""
        role = self[seat].role
        return isinstance(role, Mayor) and role.revealed

    def begin_period(self, phase: Literal["setup", "night", "dawn"]) -> None:
        """Mark every day and night in the transcript, including quiet periods."""
        if phase == "dawn":
            self.day += 1
        if phase == "night":
            self.stats.nights_started += 1
        else:
            self.stats.days_started += 1
            for s in self.living:
                self[s].day_chat_credits = self.settings.daily_chat_credits
        self.phase = phase
        period = "Night" if phase == "night" else "Day"
        self.emit(f"---------------- {period} {self.day} ----------------")

    def show_living(self) -> None:
        """Show spectators the surviving seats and their current roles."""
        living = self.living
        names = ", ".join(f"Player {seat}" for seat in living) or "none"
        self.emit(f"Alive ({len(living)}): {names}", audience=())

    def emit(self, text: str, audience=None, *, content: str = "",
             speaker: int | None = None, alias: str | None = None,
             channel: str | None = None) -> None:
        """Annotate system names for spectators and leave authored text verbatim."""
        def label(match: re.Match) -> str:
            seat = int(match[1])
            return f"Player {seat} ({self[seat].role.name})"

        status = ""
        if channel == "Postgame chat" and speaker is not None:
            status = " [alive]" if self[speaker].alive else " [dead]"
        prefix = f"Player {speaker}{status}: " if speaker is not None else ""
        public = f"{alias}: " if alias else prefix
        spectator = re.sub(r"\bPlayer (\d+)\b", label, prefix + text)
        event = Event(self.day, self.phase, public + text + content,
                      spectator + content,
                      None if audience is None else frozenset(audience), channel)
        self.events.append(event)
        if self.on_event:
            self.on_event(event)

    def context(self, seat: int) -> str:
        """Build a private observation including this cycle and the preceding night."""
        p = self[seat]
        role = p.role
        board = {
            "living_seats": self.living, "your_will": p.will,
            "your_private_scratch": p.scratch,
            "will_char_limit": self.settings.will_char_limit,
            "scratch_space_char_limit": self.settings.scratch_space_char_limit,
            "graveyard": {n: other.graveyard_role for n, other in self.players.items()
                          if not other.alive},
            "revealed_mayors": [n for n in self.living if self.revealed_mayor(n)],
        }
        if role.charges is not None:
            board["remaining_uses"] = role.charges
        if role.faction == "Mafia":
            board["mafia_team"] = {n: other.role.name for n, other in
                                  self.players.items() if other.role.faction == "Mafia"}
        if isinstance(role, Executioner):
            board["executioner_target"] = role.target
        if role.name == "Arsonist":
            board["doused_seats"] = [s for s in self.living if self[s].doused]
        if role.name == "Jailor":
            board["selected_prisoner"] = self.prisoner
        visible: Iterator[EventLine] = (
            line for e in self.events
            if e.day == self.day or (e.day == self.day - 1
                                     and e.phase in {"night", "night actions"})
            if (line := e.visible_line(seat)) is not None
        )
        events: list[str] = []
        for header, group in groupby(visible, key=lambda line: line.header):
            bodies = "\n".join(line.body for line in group)
            events.append(f"{header} {bodies}")
        return prompt("player_view", seat=seat, day=self.day, phase=self.phase,
                      role_name=role.name,
                      board=json.dumps(board, ensure_ascii=False),
                      events="\n".join(events))

    def death(self, seat: int, cause: str | list[str], graveyard_role: str,
              will: str) -> None:
        """Publish the supplied graveyard identity and permitted last will."""
        player = self[seat]
        player.alive = False
        player.graveyard_role = graveyard_role
        causes: list[str] = ([cause] if isinstance(cause, str)
                             else list(dict.fromkeys(cause)))
        self.stats.seats[seat].death = Death(self.day, self.phase, causes)
        self.last_death_day = self.day if self.phase == "dawn" else self.day + 1
        self.emit(f"Player {seat} died ({', '.join(causes)}). "
                  f"Role: {graveyard_role}.")
        if will:
            self.emit(f"Player {seat}'s will: ", content=will)

    def succession(self, deaths: Collection[int]) -> None:
        """Resolve promotions only after all simultaneous deaths are known."""
        mafia = [s for s in self.living if self[s].role.faction == "Mafia"]
        for s in self.living:
            role = self[s].role
            if isinstance(role, Executioner) and not self[s].won:
                if not self[role.target].alive:
                    self[s].role = Jester()
                    self.emit("Your target died. You are now a Jester.", {s})
        if any(isinstance(self[s].role, Godfather) for s in deaths):
            heirs = [s for s in mafia if isinstance(self[s].role, Mafioso)]
            if heirs:
                self[heirs[0]].role = Godfather()
                self.emit(f"Player {heirs[0]} became Godfather.", mafia)
        if mafia and not any(self[s].role.name in {"Godfather", "Mafioso"}
                             for s in mafia):
            heir = self.rng.choice(mafia)
            self[heir].role = Mafioso()
            self.emit(f"Player {heir} became Mafioso.", mafia)
