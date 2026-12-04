# dieter whittngham
# 12/03/2026
import json
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path

from sim.common.roster import Player


@dataclass
class Counts:
    """Additive activity counters for one player or the whole game."""

    agent_invocations: int = 0 # decision calls started, including failed attempts
    turns: int = 0 # resolved decisions, including timeout defaults
    timed_out_turns: int = 0 # turns resolved using the default after a timeout
    model_replies: int = 0 # includes follow-ups after tool use
    replies_with_usage: int = 0 # denominator for provider token coverage
    input_tokens: int = 0
    output_tokens: int = 0
    chats: int = 0 # delivered player messages across all channels
    chat_passes: int = 0 # speaking turns resolved as passes
    voluntary_pass_bids: int = 0 # chose to skip the speaking turn
    voluntary_speech_passes: int = 0 # chose silence after bidding to speak
    timed_out_chat_bids: int = 0 # bid timed out before claiming a speaking turn
    timed_out_chat_speeches: int = 0 # speaking turn timed out
    exhausted_chat_cycles: int = 0 # this seat had no credit for a speaking turn
    rejected_chats: int = 0 # attempted messages the room did not deliver
    teammate_whispers: int = 0 # whispers sent to another member of the same faction
    nominations_cast: int = 0 # one per valid selection regardless of vote weight
    nominations_with_teammate: int = 0 # another teammate nominated the same seat
    times_on_trial: int = 0


@dataclass
class Death:
    """When death was announced and all causes attributed by the engine."""

    day: int
    phase: str # dawn for night deaths, last_words for a hanging
    causes: list[str] # simultaneous attacks may have different causes


@dataclass
class SeatStats:
    """One seat's measurements over its entire game, including role changes."""

    initial_role: str # captured before promotions or conversions
    counts: Counts = field(default_factory=Counts)
    chats_by_channel: Counter[str] = field(default_factory=Counter)
    verdicts: Counter[str] = field(default_factory=Counter) # unweighted ballots
    death: Death | None = None


class GameStats:
    """Collect spectator statistics from decisions and resolved game actions."""

    def __init__(self, players: dict[int, Player]):
        self.players = players # current roles, survival and assigned models
        self.seats: dict[int, SeatStats] = { # keyed by public seat number
            s: SeatStats(p.role.name) for s, p in players.items()}
        self.days_started = 0 # includes the opening day and final dawn
        self.nights_started = 0
        self.outcome: str | None = None # set by the engine when the game ends
        self.winning_seats: list[int] = [] # includes individual neutral winners

    def teammates(self, seat: int, other: int) -> bool:
        """Identify two members of the same voting team at decision time."""
        faction = self.players[seat].role.faction
        return (seat != other and faction in {"Town", "Mafia"}
                and self.players[other].role.faction == faction)

    def chat(self, seat: int, channel: str, recipient: int | None = None) -> None:
        """Count a delivered message by channel and any teammate whisper."""
        stats = self.seats[seat]
        stats.counts.chats += 1
        stats.chats_by_channel[channel] += 1
        if recipient is not None and self.teammates(seat, recipient):
            stats.counts.teammate_whispers += 1

    def nominations(self, ballot: dict[int, int]) -> None:
        """Measure agreement among valid, simultaneous nominations."""
        for seat, target in ballot.items():
            counts = self.seats[seat].counts
            counts.nominations_cast += 1
            if any(t == target and self.teammates(seat, s)
                   for s, t in ballot.items()):
                counts.nominations_with_teammate += 1

    def report(self, seed: int, status: str) -> dict:
        """Build game-wide totals and one JSON-ready record per seat."""
        totals: Counter[str] = Counter()
        channels: Counter[str] = Counter()
        verdicts: Counter[str] = Counter()
        causes: Counter[str] = Counter()
        reveals: Counter[str] = Counter()
        rows: dict[int, dict] = {}
        for seat, stats in self.seats.items():
            player = self.players[seat]
            counts: dict[str, int] = asdict(stats.counts)
            totals.update(counts)
            channels.update(stats.chats_by_channel)
            verdicts.update(stats.verdicts)
            if stats.death:
                causes.update(stats.death.causes)
                if player.graveyard_role == "Cleaned":
                    reveals["hidden"] += 1
                elif player.graveyard_role != player.role.name:
                    reveals["incorrect"] += 1
                else:
                    reveals["correct"] += 1
            rows[seat] = {
                "model": player.model, "initial_role": stats.initial_role,
                "final_role": player.role.name, "faction": player.role.faction,
                "alive": player.alive, "graveyard_role": player.graveyard_role,
                "won": seat in self.winning_seats if self.outcome else None,
                "death": asdict(stats.death) if stats.death else None,
                **counts, "chats_by_channel": dict(stats.chats_by_channel),
                "verdicts": dict(stats.verdicts),
            }
        faction = self.outcome
        if faction == "Draw":
            faction = None
        elif faction not in {None, "Town", "Mafia"}:
            # independent endings name a neutral role or the surviving neutrals
            faction = "Neutral"
        winning_models: list[str] = sorted({self.players[s].model
                                            for s in self.winning_seats})
        summary: dict = {
            "outcome": self.outcome, "winning_faction": faction,
            "winning_seats": self.winning_seats, "winning_models": winning_models,
            "days_started": self.days_started,
            "nights_started": self.nights_started,
            "survivors": sum(p.alive for p in self.players.values()),
            "deaths_by_cause": dict(causes), "graveyard_reveals": dict(reveals),
            **totals,
            "chats_by_channel": dict(channels), "verdicts": dict(verdicts),
        }
        return {"status": status, "seed": seed, "summary": summary, "players": rows}

    def save(self, path: Path, seed: int, status: str) -> None:
        """Replace the run's stats file only after its entire JSON is written."""
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.report(seed, status), indent=2) + "\n",
                             encoding="utf-8")
        temporary.replace(path)
