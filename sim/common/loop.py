# dieter whittngham
# 12/03/2026
import asyncio
from collections import Counter
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass, field

from sim.common.actions import Bid, Pair, Response, Speech, Target, Verdict
from sim.common.game import Game
from sim.common.night import Night
from sim.common.prompts import prompt
from sim.roles import Blackmailer, Executioner, Jailor, Jester, Medium, SerialKiller


@dataclass
class Turn:
    """One invocation, containing only the acting seat's view and tools."""

    seat: int
    model: str # configured model reference
    observation: str # frozen before parallel calls begin
    instruction: str
    schema: type[Response] # required structured decision
    tools: list[Callable] # closures bound to this seat
    message_char_limit: int | None = None # text cap for the model's speech tool
    on_timeout: Callable[[Response], None] | None = None # private fallback notice
    timed_out: bool = False # the provider used the turn's default response


@dataclass
class Room:
    """Chat permissions and the identities visible to its audience."""

    name: str
    speakers: list[int] # seats invited to bid and speak
    audience: set[int] | None = None # none broadcasts to the town
    aliases: dict[int, str] = field(default_factory=dict) # anonymous speakers
    defendant: int | None = None # seat on trial, including during judgement

    def may_speak(self, seat: int, phase: str) -> bool:
        """Reserve the public floor for the defendant in defense and last words."""
        return phase not in {"defense", "last_words"} or seat == self.defendant

    def costs_credit(self, seat: int, kind: str) -> bool:
        """Charge for town chat except the defendant's public messages."""
        return self.name == "Town chat" and (
            kind == "whisper" or seat != self.defendant)


async def run_parallel[T](calls: Iterable[Awaitable[T]]) -> list[T]:
    """Run calls together and stop their siblings if one fails."""
    tasks: list[asyncio.Future[T]] = [asyncio.ensure_future(call) for call in calls]
    try:
        return await asyncio.gather(*tasks)
    except BaseException:
        # finish cancellation before the game or its transcript can be closed
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise


def player_tools(game: Game, seat: int, daytime: bool) -> list[Callable]:
    """Expose only tools this seat can currently use."""
    if game.phase == "postgame":
        # the result is final and only chat decisions remain
        return []
    p = game[seat]

    def write_scratch(text: str) -> str:
        """Replace your private scratch space with text."""
        limit = game.settings.scratch_space_char_limit
        if len(text) > limit:
            return f"Too long. scratch_space_char_limit is {limit}."
        p.scratch = text
        return "Saved."

    def write_will(text: str) -> str:
        """Replace your last will with text for publication on death."""
        limit = game.settings.will_char_limit
        if len(text) > limit:
            return f"Too long. will_char_limit is {limit}."
        p.will = text
        return "Saved."

    tools: list[Callable] = [write_scratch]
    if p.alive:
        tools.append(write_will)
    if daytime and (p.alive or isinstance(p.role, Medium)):
        ability = p.role.day_tool(game, seat)
        if ability:
            tools.append(ability)
    return tools


class Loop:
    """Drive one ranked game with an asynchronous provider of typed decisions."""

    def __init__(self, game: Game, decide: Callable[[Turn], Awaitable[Response]]):
        self.game = game
        self._decide = decide # live or scripted agent entry point
        # a player in overlapping rooms takes one chat turn at a time
        self.chat_locks: dict[int, asyncio.Lock] = {
            s: asyncio.Lock() for s in game.players}

    def turn(self, s: int, schema: type[Response], instruction: str,
             tools: list[Callable] | None = None, *,
             activity: str = "Your decision") -> Turn:
        """Freeze the actor's observation before invoking any model."""
        g = self.game
        limit = g.settings.message_char_limit if schema is Speech else None

        def report_timeout(default: Response) -> None:
            """Tell only this seat which decision timed out and what took effect."""
            if isinstance(default, Speech):
                outcome = "No message was sent."
            elif isinstance(default, Bid):
                outcome = f"Your bid defaulted to {default.bid}."
            elif isinstance(default, Verdict):
                outcome = f"Your vote defaulted to {default.vote}."
            elif isinstance(default, Target):
                outcome = "No target was selected."
            else:
                outcome = "The game used the default action."
            g.emit(prompt("timeout", activity=activity, outcome=outcome), {s})

        if schema in (Bid, Speech) and g.phase not in {"night", "postgame"}:
            instruction += "\n" + prompt(
                "day_chat_credits", remaining=g[s].day_chat_credits,
                daily=g.settings.daily_chat_credits,
                cap=g.settings.day_chat_credit_cap,
                refill=g.settings.additional_chat_credits_per_trial)
        return Turn(s, g[s].model, g.context(s), instruction, schema, tools or [],
                    limit, report_timeout)

    async def decide(self, turn: Turn) -> Response:
        """Count each attempted invocation and each validated decision."""
        counts = self.game.stats.seats[turn.seat].counts
        counts.agent_invocations += 1
        reply = turn.schema.model_validate(await self._decide(turn))
        counts.turns += 1
        return reply

    async def ask(self, turns: list[Turn]) -> dict[int, Response]:
        """Collect simultaneous choices in stable seat order."""
        replies = await run_parallel(self.decide(t) for t in turns)
        return {t.seat: r for t, r in zip(turns, replies)}

    def whisper_targets(self, room: Room, sender: int) -> list[int]:
        """List legal whisper recipients for both the prompt and delivery."""
        g = self.game
        if (room.audience is not None or g.phase == "postgame"
                or not g[sender].day_chat_credits or g.revealed_mayor(sender)):
            return []
        return [s for s in g.living if s != sender and not g.revealed_mayor(s)]

    def deliver(self, room: Room, s: int, line: Speech) -> None:
        """Enforce the channel and message limit before publishing any text."""
        g = self.game
        counts = g.stats.seats[s].counts
        if line.kind == "pass":
            return
        limit = g.settings.message_char_limit
        too_long = len(line.text) > limit
        if too_long or not line.text.strip():
            counts.rejected_chats += 1
            reason = f"over {limit} characters" if too_long else "empty"
            g.emit(f"Message rejected: {reason}.", {s})
            return
        charge = room.costs_credit(s, line.kind)
        if charge and not g[s].day_chat_credits:
            counts.rejected_chats += 1
            g.emit("No chat credits left.", {s})
            return
        if line.kind == "whisper":
            dest = line.recipient
            if dest not in self.whisper_targets(room, s):
                counts.rejected_chats += 1
                g.emit("Whisper unavailable.", {s})
                return
            readers = {n for n in g.living if isinstance(g[n].role, Blackmailer)}
            g.emit(f"Player {s} whispered to Player {dest}.")
            g.emit(f"Player {s} to Player {dest}: ", readers | {s, dest},
                   content=line.text, channel="Whisper")
            g.stats.chat(s, "Whisper", dest)
        elif room.may_speak(s, g.phase):
            g.emit("", room.audience, content=line.text, speaker=s,
                   alias=room.aliases.get(s), channel=room.name)
            g.stats.chat(s, room.name)
        else:
            # only the defendant has the public floor
            counts.rejected_chats += 1
            return
        if charge:
            g[s].day_chat_credits -= 1

    async def chat(self, phase: str, room: Room, *, night: bool = False) -> None:
        """Collect bids together and speak in the room's configured order."""
        g = self.game
        g.phase = phase
        cycles = getattr(g.settings.chat_cycles_per_phase, phase)
        sequential = g.settings.chat_speech_mode == "sequential"

        async def bid(s: int, instruction: str, round_label: str) -> str:
            """Take this seat's bid with its latest private notes and messages."""
            async with self.chat_locks[s]:
                counts = g.stats.seats[s].counts
                if room.costs_credit(s, "message") and not g[s].day_chat_credits:
                    # preserve daytime abilities after the chat budget runs out
                    counts.exhausted_chat_cycles += 1
                    if g[s].role.day_tool(g, s) is not None:
                        turn = self.turn(s, Response, prompt("day_tools"),
                                         player_tools(g, s, True),
                                         activity=f"{round_label} daytime ability")
                        await asyncio.ensure_future(self.decide(turn))
                    return "PASS"
                turn = self.turn(s, Bid, instruction, player_tools(g, s, not night),
                                 activity=f"{round_label} bid")
                # let the other available bidders take snapshots before tools run
                reply = await asyncio.ensure_future(self.decide(turn))
                if turn.timed_out:
                    counts.timed_out_chat_bids += 1
                elif reply.bid == "PASS":
                    counts.voluntary_pass_bids += 1
                return reply.bid

        async def speak(s: int) -> Speech:
            """Take a speech turn when this seat is free across its rooms."""
            async with self.chat_locks[s]:
                instruction = prompt("speech", **timing,
                                     whisper_targets=self.whisper_targets(room, s),
                                     may_speak=room.may_speak(s, phase),
                                     message_char_limit=g.settings.message_char_limit)
                turn = self.turn(s, Speech, instruction,
                                 activity=f"{round_label} message")
                line = await self.decide(turn)
                counts = g.stats.seats[s].counts
                if line.kind == "pass":
                    counts.chat_passes += 1
                    if turn.timed_out:
                        counts.timed_out_chat_speeches += 1
                    else:
                        counts.voluntary_speech_passes += 1
                return line

        # draw ties before waiting so reply timing cannot change the seeded order
        orders: list[list[int]] = [room.speakers.copy() for _ in range(cycles)]
        for order in orders:
            g.rng.shuffle(order)
        for cycle, order in enumerate(orders, 1):
            timing: dict[str, str | int] = {
                "room": room.name, "cycle": cycle, "cycles": cycles}
            round_label = f"{room.name} cycle {cycle}/{cycles}"
            instruction = prompt("bid_sequential" if sequential else "bid", **timing)
            replies = await run_parallel(bid(s, instruction, round_label)
                                         for s in room.speakers)
            bids: dict[int, str] = dict(zip(room.speakers, replies))
            for priority in ("EARLY", "MIDDLE", "LATE"):
                speakers: list[int] = [s for s in order if bids[s] == priority]
                if sequential:
                    # each tied seat sees the previous speaker's delivered message
                    for s in speakers:
                        self.deliver(room, s, await speak(s))
                    continue
                lines: list[Speech] = await run_parallel(speak(s) for s in speakers)
                # publish ties in seeded order after everyone in the group finishes
                for s, line in zip(speakers, lines):
                    self.deliver(room, s, line)

    async def day_chat(self, phase: str, defendant: int | None = None) -> None:
        """Invite eligible living players to town chat."""
        g = self.game
        talkers = [s for s in g.living if not g[s].silenced]
        await self.chat(phase, Room("Town chat", talkers, defendant=defendant))

    async def trials(self) -> None:
        """Nominate by majority, judge separately, and allow three trials."""
        g = self.game
        for _ in range(3):
            await self.day_chat("voting")
            g.phase = "nomination"
            votes = await self.ask([self.turn(s, Target, prompt("nomination"))
                                    for s in g.living])
            totals: Counter[int] = Counter()
            ballot: dict[int, int] = {}
            for s, vote in votes.items():
                if vote.target in g.living and vote.target != s:
                    ballot[s] = vote.target
                    totals[vote.target] += 3 if g.revealed_mayor(s) else 1
                    g.emit(f"Player {s} nominated Player {vote.target}.")
            g.stats.nominations(ballot)
            eligible = [s for s in totals if totals[s] > len(g.living) // 2]
            if not eligible:
                return
            defendant = max(eligible, key=totals.get)
            refill = g.settings.additional_chat_credits_per_trial
            for s in g.living:
                g[s].day_chat_credits = min(g.settings.day_chat_credit_cap,
                                            g[s].day_chat_credits + refill)
            g.stats.seats[defendant].counts.times_on_trial += 1
            g.emit(f"Player {defendant} is on trial.")
            if g[defendant].silenced:
                g.emit("I am blackmailed.", speaker=defendant)
            await self.day_chat("defense", defendant)
            await self.day_chat("judgement", defendant)
            g.phase = "verdict"
            voters = [s for s in g.living if s != defendant]
            verdicts = await self.ask([self.turn(s, Verdict, prompt("verdict",
                                                 defendant=defendant))
                                       for s in voters])
            counts: Counter[str] = Counter()
            for s, verdict in verdicts.items():
                g.stats.seats[s].verdicts[verdict.vote] += 1
                counts[verdict.vote] += 3 if g.revealed_mayor(s) else 1
                g.emit(f"Player {s} voted {verdict.vote}.")
            if counts["guilty"] <= counts["innocent"]:
                g.emit(f"Player {defendant} was acquitted.")
                continue
            await self.day_chat("last_words", defendant)
            p = g[defendant]
            if isinstance(p.role, Jester):
                p.won = True
                p.role.haunt = [s for s in voters if verdicts[s].vote != "innocent"]
            for s in voters:
                role = g[s].role
                if isinstance(role, Executioner) and role.target == defendant:
                    g[s].won = True
                    g.emit("Your target was hanged. You won.", {s})
            g.death(defendant, "hanged", p.role.name, p.will)
            g.succession([defendant])
            return

    async def night(self) -> None:
        """Open the private rooms, collect legal night choices and resolve dawn."""
        g = self.game
        g.begin_period("night")
        rooms: list[Room] = []
        seances: list[Medium] = []
        jailor = next((s for s in g.living if isinstance(g[s].role, Jailor)), None)
        if jailor is None or g.prisoner not in g.living:
            g.prisoner = None
        if g.prisoner:
            pair = [jailor, g.prisoner]
            g.emit("You are in jail tonight.", {g.prisoner})
            rooms.append(Room("Jailor chat", pair, set(pair), {jailor: "Jailor"}))
        free = [s for s in g.living if s != g.prisoner]
        mafia = [s for s in free if g[s].role.faction == "Mafia"]
        if len(mafia) > 1:
            rooms.append(Room("Mafia chat", mafia, set(mafia)))
        dead = [s for s in g.players if not g[s].alive]
        mediums = [s for s in free if isinstance(g[s].role, Medium)]
        if dead and mediums:
            members = dead + mediums
            rooms.append(Room("Dead chat", members, set(members),
                              {s: "Medium" for s in mediums}))
        for s in dead:
            role = g[s].role
            if isinstance(role, Medium) and role.seance_target in g.living:
                pair = [s, role.seance_target]
                rooms.append(Room("Medium seance", pair, set(pair), {s: "Medium"}))
                seances.append(role)
        await run_parallel(self.chat("night", room, night=True) for room in rooms)
        for role in seances:
            role.seance_target = None
            role.charges = 0
        g.phase = "night actions"
        turns: list[Turn] = []
        for s, p in g.players.items():
            role = p.role
            if not role.schema or (not p.alive and not isinstance(role, Jester)):
                continue
            targets = role.targets(g, s)
            if s == g.prisoner:
                targets = []
            if not targets and not (s == g.prisoner and isinstance(role, SerialKiller)):
                continue
            instruction = prompt("night", targets=targets)
            if issubclass(role.schema, Pair):
                instruction += "\n" + prompt("second_target",
                                             targets=role.second_targets(g, s),
                                             distinct=role.distinct_targets)
            turns.append(self.turn(s, role.schema, instruction,
                                   player_tools(g, s, False)))
        choices = await self.ask(turns)
        for s, choice in choices.items():
            role = g[s].role
            if not role.check(g, s, choice):
                g.emit("Illegal target selection. Your action passes.", {s})
                choices[s] = role.schema()
            elif choice.target is not None:
                detail = f"Player {choice.target}"
                if isinstance(choice, Pair):
                    detail += f" and Player {choice.second}"
                g.emit(f"Player {s} selected {detail}.", {s})
        Night(g, choices).run()

    def outcome(self) -> str | None:
        """Return a victorious faction, independent ending or inactivity draw."""
        g = self.game
        factions = {g[s].role.name if g[s].role.alignment == "Neutral Killing"
                    else g[s].role.faction for s in g.living
                    if g[s].role.alignment != "Neutral Evil"}
        roles = {g[s].role.name: g[s].role for s in g.living}
        armed = any(g[s].role.name == "Vigilante" and g[s].role.charges
                    and not g[s].role.guilty for s in g.living)
        witch_can_kill = "Witch" in roles and armed and factions == {"Town"}
        witch_duel = len(g.living) == 2 and roles.keys() == {"Vigilante", "Witch"}
        if len(factions) == 1 and not (witch_can_kill or witch_duel):
            return next(iter(factions))
        if not factions:
            return "Neutrals" if any(p.won or (p.alive and p.role.name == "Witch")
                                     for p in g.players.values()) else "Draw"
        if len(g.living) == 2:
            if any(isinstance(p.role, Jester) and p.role.haunt
                   for p in g.players.values()):
                # the haunt can still decide which side wins tonight
                return None
            if witch_duel and not witch_can_kill:
                return "Witch"
            if "Transporter" in roles and "Mafioso" in roles:
                return "Town"
            powerless_jailor = "Jailor" in roles and not roles["Jailor"].charges
            for killer in ("Arsonist", "Werewolf", "Serial Killer", "Godfather",
                           "Mafioso"):
                if killer not in roles:
                    continue
                if (powerless_jailor or "Transporter" in roles
                        or "Tavern Keeper" in roles
                        or (killer == "Werewolf" and "Veteran" in roles)
                        or (roles[killer].alignment == "Neutral Killing"
                            and "Mafia" in factions)):
                    return "Mafia" if roles[killer].faction == "Mafia" else killer
        if g.day >= 7 and g.day - g.last_death_day >= 2:
            return "Draw"
        return None

    async def run(self) -> str:
        """Announce the outcome, then open postgame chat to every seat."""
        g = self.game
        while (result := self.outcome()) is None:
            if g.day >= 6 and g.day - g.last_death_day >= 1:
                g.emit("If nobody dies by tomorrow, the game will end in a draw.")
            await self.day_chat("opening" if g.day == 1 else "discussion")
            if g.day > 1:
                await self.trials()
                if self.outcome() is not None:
                    continue
            # a final daytime opportunity also supports configurations with no chat
            g.phase = "dusk"
            turns = [self.turn(s, Response, prompt("dusk"), player_tools(g, s, True))
                     for s, p in g.players.items()
                     if (p.alive or isinstance(p.role, Medium))
                     and p.role.day_tool(g, s) is not None]
            await self.ask(turns)
            await self.night()
        winners = [s for s, p in g.players.items() if p.won or
                   result in {p.role.faction, p.role.name} or
                   (p.alive and p.role.name == "Witch" and result not in {"Draw", "Town"})]
        g.phase = "end"
        g.stats.outcome = result
        g.stats.winning_seats = winners
        g.emit(f"{result}. Winning seats: {winners}.")
        if g.settings.chat_cycles_per_phase.postgame:
            g.emit(prompt("postgame"))
            await self.chat("postgame", Room("Postgame chat", list(g.players)))
        return result
