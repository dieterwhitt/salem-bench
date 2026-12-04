# dieter whittngham
# 12/03/2026
import asyncio
import unittest
from random import Random

from sim.common.actions import Bid, Pair, Response, Speech, Target, Verdict
from sim.common.game import Event, Game
from sim.common.loop import Loop, Room, Turn, player_tools
from sim.common.roster import draw_roster
from sim.common.settings import Settings
from sim.roles import (Blackmailer, Doctor, Executioner, Jailor, Jester, Mafioso,
                       Mayor, Medium, Transporter)
from test_night import board


class LoopTests(unittest.IsolatedAsyncioTestCase):
    async def test_all_seats_can_discuss_the_announced_result(self):
        game = board(Mayor, Mafioso)
        game.death(2, "test", "Mafioso", "")
        game[1].silenced = True
        game[1].day_chat_credits = 0

        async def decide(turn: Turn):
            """Have each player respond after seeing the final result."""
            self.assertEqual(game.phase, "postgame")
            self.assertIn("Town. Winning seats: [1].", turn.observation)
            self.assertFalse(turn.tools)
            if turn.schema is Bid:
                return Bid(bid="EARLY" if turn.seat == 2 else "LATE")
            if turn.seat == 2:
                return Speech(kind="message", text="My claim fell apart.")
            self.assertIn("Player 2 [dead]: My claim fell apart.", turn.observation)
            return Speech(kind="message", text="Your will gave it away.")

        self.assertEqual(await Loop(game, decide).run(), "Town")
        for seat in game.players:
            stats = game.stats.seats[seat]
            self.assertEqual(stats.counts.agent_invocations, 4)
            self.assertEqual(stats.chats_by_channel["Postgame chat"], 2)
            self.assertIn("Player 1 [alive]: Your will gave it away.",
                          game.context(seat))
        chat: list[Event] = [e for e in game.events if e.channel == "Postgame chat"]
        self.assertIn("Player 2 (Mafioso) [dead]: My claim fell apart.",
                      chat[0].render(None))
        self.assertIn("Player 1 (Mayor) [alive]: Your will gave it away.",
                      chat[1].render(None))
        self.assertTrue(all(e.audience is None for e in chat))

    def test_prompt_groups_only_consecutive_visible_headers(self):
        game = board(Doctor, Mafioso)
        game.day, game.phase = 2, "discussion"
        game.emit("", speaker=1, channel="Town chat", content="First.")
        game.emit("Private clue.", {2})
        game.emit("", speaker=2, channel="Town chat", content="Second.\nMore.")
        second = game.events[-1]
        game.emit("Public notice.")
        game.emit("Your clue.", {1})
        game.emit("", speaker=1, channel="Town chat", content="Back.")
        game.phase = "voting"
        game.emit("", speaker=1, channel="Town chat", content="Vote today.")

        view = game.context(1)
        self.assertTrue(view.endswith(
            "[2 discussion] [public] [Town chat] Player 1: First.\n"
            "Player 2: Second.\n    More.\n"
            "[2 discussion] [public] Public notice.\n"
            "[2 discussion] [to Player 1] Your clue.\n"
            "[2 discussion] [public] [Town chat] Player 1: Back.\n"
            "[2 voting] [public] [Town chat] Player 1: Vote today."))
        self.assertNotIn("Private clue.", view)
        self.assertNotIn("[1 setup]", view)
        self.assertIn("[2 discussion] [to Player 2] Private clue.\n"
                      "[2 discussion] [public] [Town chat] Player 2: Second.",
                      game.context(2))
        self.assertEqual(second.render(1), "[2 discussion] [public] [Town chat] "
                         "Player 2: Second.\n    More.")

    def test_context_retains_only_this_cycle_and_the_preceding_night(self):
        game = board(Doctor, Mafioso)
        game.begin_period("night")
        game.emit("Old night result.", {1})
        game.begin_period("dawn")
        game.phase = "discussion"
        game.emit("Yesterday's claim.")
        game.begin_period("night")
        game.emit("Private night conversation.", {1}, channel="Jailor chat")
        game.phase = "night actions"
        game.emit("Private night result.", {1})
        game.begin_period("dawn")
        game.emit("Today's announcement.")
        game.phase = "defense"
        game.emit("Today's defense.")
        for phase in ("verdict", "night", "night actions"):
            game.phase = phase
            view = game.context(1)
            self.assertNotIn("Old night result.", view)
            self.assertNotIn("Yesterday's claim.", view)
            self.assertIn("Private night conversation.", view)
            self.assertIn("Private night result.", view)
            self.assertIn("Today's announcement.", view)
            self.assertIn("Today's defense.", view)
            self.assertNotIn("Private night", game.context(2))

    async def test_parallel_bids_then_ordered_private_speech(self):
        game = board(Doctor, Mafioso, Mayor, Blackmailer)
        started: list[int] = []
        snapshots: dict[int, str] = {}
        all_ready = asyncio.Event()

        async def decide(turn: Turn):
            if turn.schema is Bid:
                self.assertIn("chat cycle 1/1", turn.instruction)
                started.append(turn.seat)
                if len(started) == 4:
                    all_ready.set()
                await all_ready.wait()
                return Bid(bid={1: "EARLY", 2: "MIDDLE"}.get(turn.seat, "LATE"))
            snapshots[turn.seat] = turn.observation
            if turn.seat == 1:
                return Speech(kind="whisper", text="private clue", recipient=2)
            if turn.seat == 2:
                return Speech(kind="message", text="public answer")
            return Speech()

        await asyncio.wait_for(Loop(game, decide).chat(
            "opening", Room("Town chat", game.living)), 2)
        self.assertIn("private clue", snapshots[2])
        self.assertIn("Player 1 whispered to Player 2.", snapshots[3])
        self.assertNotIn("private clue", snapshots[3])
        self.assertIn("private clue", snapshots[4])
        self.assertIn("[Whisper]", snapshots[4])
        self.assertNotIn("[Whisper]", snapshots[3])
        self.assertIn("public answer", snapshots[3])
        self.assertNotIn("Player 2 (Mafioso)", snapshots[3])
        self.assertTrue(any("Player 2 (Mafioso)" in e.render(None)
                            for e in game.events))

    async def test_tied_speakers_finish_together_before_the_next_bid_group(self):
        game = board(Doctor, Mafioso, Mayor, Blackmailer)
        game.settings.chat_speech_mode = "batched_by_bid"
        started = asyncio.Event()
        answered = asyncio.Event()

        async def decide(turn: Turn):
            """Finish the two early replies in reverse of their seeded order."""
            s = turn.seat
            if turn.schema is Bid:
                self.assertIn("Tied speakers act together", turn.instruction)
                return Bid(bid={1: "EARLY", 2: "EARLY", 3: "MIDDLE", 4: "LATE"}[s])
            if s in (1, 2):
                self.assertNotIn("First claim.", turn.observation)
                self.assertNotIn("Second claim.", turn.observation)
                if s == 1:
                    started.set()
                    await answered.wait()
                    return Speech(kind="message", text="First claim.")
                await started.wait()
                answered.set()
                return Speech(kind="message", text="Second claim.")
            self.assertLess(turn.observation.index("First claim."),
                            turn.observation.index("Second claim."))
            if s == 3:
                return Speech(kind="message", text="I heard both.")
            self.assertIn("I heard both.", turn.observation)
            return Speech()

        await asyncio.wait_for(Loop(game, decide).day_chat("opening"), 2)

    async def test_sequential_ties_see_each_preceding_speech_in_seeded_order(self):
        game = board(Doctor, Mafioso, Mayor, Blackmailer)
        spoken: list[int] = []

        async def decide(turn: Turn):
            """Check each speech against the messages already delivered."""
            if turn.schema is Bid:
                self.assertIn("one at a time", turn.instruction)
                return Bid(bid="EARLY" if turn.seat in {1, 2} else "LATE")
            for seat in spoken:
                self.assertIn(f"Claim from {seat}.", turn.observation)
            spoken.append(turn.seat)
            return Speech(kind="message", text=f"Claim from {turn.seat}.")

        await Loop(game, decide).day_chat("opening")
        self.assertEqual(spoken, [1, 2, 4, 3])

    async def test_day_budget_counts_passes_and_preserves_role_tools(self):
        game = board(Doctor, Mafioso, Mayor)
        game.settings.daily_chat_credits = 1
        game.settings.chat_cycles_per_phase.discussion = 3
        game.begin_period("dawn")

        async def decide(turn: Turn):
            """Spend each seat's credit at a different point in the day."""
            if turn.schema is Response:
                self.assertEqual(turn.seat, 3)
                next(t for t in turn.tools if t.__name__ == "reveal")()
                return Response()
            if turn.schema is Bid:
                self.assertIn("Your chat credits: 1", turn.instruction)
                if turn.seat == 2 and "1/3" in turn.instruction:
                    return Bid(bid="PASS")
                return Bid(bid="LATE")
            if turn.seat == 1:
                return Speech(kind="whisper", recipient=2, text="Check my will.")
            if turn.seat == 2 and "2/3" in turn.instruction:
                return Speech()
            return Speech(kind="message", text="I visited 1.")

        loop = Loop(game, decide)
        loop.deliver(Room("Town chat", game.living), 1,
                     Speech(kind="whisper", recipient=1, text="Invalid."))
        self.assertEqual(game[1].day_chat_credits, 1)
        await loop.day_chat("discussion")
        await loop.day_chat("voting")
        self.assertEqual([p.day_chat_credits for p in game.players.values()],
                         [0, 0, 0])
        self.assertTrue(game.revealed_mayor(3))
        report = game.stats.report(1, "running")
        summary, players = report["summary"], report["players"]
        self.assertEqual(summary["chats_by_channel"], {"Whisper": 1, "Town chat": 2})
        self.assertEqual(players[1]["agent_invocations"], 2)
        self.assertEqual(players[2]["agent_invocations"], 5)
        self.assertEqual(players[3]["agent_invocations"], 3)
        self.assertEqual(summary["voluntary_pass_bids"], 1)
        self.assertEqual(summary["voluntary_speech_passes"], 1)
        self.assertEqual(summary["rejected_chats"], 1)
        self.assertEqual(summary["exhausted_chat_cycles"], 7)
        game.begin_period("dawn")
        self.assertTrue(all(p.day_chat_credits == 1 for p in game.players.values()))

    async def test_trial_refills_and_free_defendant_speech(self):
        game = board(Doctor, Doctor, Mafioso)
        game.settings.daily_chat_credits = 1
        game.settings.additional_chat_credits_per_trial = 2
        game.settings.chat_cycles_per_phase.judgement = 3
        game.begin_period("dawn")
        game[1].day_chat_credits = game[2].day_chat_credits = 0
        nominate = False
        trial_balances: list[list[int]] = []

        async def decide(turn: Turn):
            """Acquit once, then hang the same defendant after a second trial."""
            if turn.schema is Target:
                return Target(target=1 if nominate and turn.seat != 1 else None)
            if turn.schema is Verdict:
                vote = "guilty" if len(trial_balances) == 2 else "innocent"
                return Verdict(vote=vote)
            if turn.schema is Bid:
                if turn.seat == 1 and game.phase == "defense":
                    trial_balances.append([p.day_chat_credits
                                           for p in game.players.values()])
                return Bid(bid="EARLY" if turn.seat == 1 else "PASS")
            self.assertEqual(turn.seat, 1)
            if game.phase == "judgement" and "3/3" not in turn.instruction:
                # both whispers cost a credit even though the sender is on trial
                return Speech(kind="whisper", recipient=2, text="Check 3.")
            if game.phase in {"judgement", "last_words"}:
                self.assertEqual(game[1].day_chat_credits, 0)
                self.assertIn("player numbers: []", turn.instruction)
            return Speech(kind="message", text="Read my will.")

        loop = Loop(game, decide)
        await loop.trials()
        self.assertEqual([p.day_chat_credits for p in game.players.values()],
                         [0, 0, 1])
        nominate = True
        await loop.trials()
        self.assertEqual(trial_balances, [[2, 2, 3], [2, 3, 3]])
        self.assertFalse(game[1].alive)
        self.assertEqual(game.stats.seats[1].chats_by_channel,
                         {"Town chat": 5, "Whisper": 4})

    async def test_weighted_trial_and_jester_haunt(self):
        game = board(Mayor, Jester, Mafioso, Doctor, Jailor)
        game[1].role.revealed = True
        game.day = 2

        async def decide(t: Turn):
            if t.schema is Target:
                return Target(target=2 if t.seat == 1 else None)
            if t.schema is Verdict:
                return Verdict(vote="guilty" if t.seat == 1 else "innocent")
            return t.schema()

        loop = Loop(game, decide)
        await loop.trials()
        self.assertTrue(game[2].alive) # three guilty and three innocent
        game.death(5, "test", "Jailor", "")
        await loop.trials()
        self.assertFalse(game[2].alive)
        self.assertTrue(game[2].won)
        self.assertEqual(game[2].role.haunt, [1])
        await loop.night()
        self.assertFalse(game[1].alive)

    async def test_pending_haunt_can_reverse_a_two_player_stalemate(self):
        for defendant in (Doctor, Jester):
            with self.subTest(defendant=defendant.name):
                game = board(Transporter, Mafioso, defendant)
                game.day = 2

                async def decide(turn: Turn):
                    """Hang seat three and have the Jester haunt the Transporter."""
                    if game.phase == "nomination" and turn.seat != 3:
                        return Target(target=3)
                    if turn.schema is Verdict:
                        return Verdict(vote="guilty")
                    if game.phase == "night actions" and turn.seat == 3:
                        return Target(target=1)
                    return turn.schema()

                result = await Loop(game, decide).run()
                if defendant is Jester:
                    # the haunt kills the transporter before dawn decides the game
                    self.assertEqual(result, "Mafia")
                    self.assertEqual(game.stats.seats[1].death.causes, ["Jester"])
                    self.assertEqual(game.stats.winning_seats, [2, 3])
                    self.assertEqual(game.stats.nights_started, 1)
                else:
                    # this pair normally awards town the win immediately
                    self.assertEqual(result, "Town")
                    self.assertEqual(game.stats.nights_started, 0)

    async def test_every_seeded_game_finishes_with_legal_actions(self):
        seen: set[str] = set()
        for seed in range(60):
            rng = Random(seed)
            settings = Settings()
            for phase in type(settings.chat_cycles_per_phase).model_fields:
                setattr(settings.chat_cycles_per_phase, phase, 0)
            game = Game(draw_roster(rng, settings.models), settings, rng)

            async def decide(t: Turn):
                role = game[t.seat].role
                seen.add(role.name)
                if game.phase == "dusk":
                    for tool in t.tools:
                        if tool.__name__ == "jail":
                            tool(rng.choice([s for s in game.living if s != t.seat]))
                        elif tool.__name__ == "reveal":
                            tool()
                if game.phase == "night actions":
                    options = role.targets(game, t.seat)
                    if not options or t.seat == game.prisoner:
                        return t.schema()
                    target = rng.choice(options)
                    if issubclass(t.schema, Pair):
                        seconds = [s for s in role.second_targets(game, t.seat)
                                   if s != target or not role.distinct_targets]
                        return t.schema(target=target, second=rng.choice(seconds))
                    return t.schema(target=target)
                return t.schema()

            self.assertIsNotNone(await Loop(game, decide).run())
            self.assertLess(game.day, 50)
        self.assertTrue({"Witch", "Arsonist", "Ambusher", "Medium"} <= seen)

    def test_tools_limits_and_private_state(self):
        game = board(Doctor, Executioner, Mafioso)
        tools = {t.__name__: t for t in player_tools(game, 1, True)}
        tools["write_scratch"]("personal")
        tools["write_will"]("publish")
        tools["write_will"]("X" * (game.settings.will_char_limit + 1))
        self.assertEqual(game[1].will, "publish")
        self.assertNotIn("personal", game.context(2))
        game.death(1, "Mafia", "Doctor", game[1].will)
        game.succession([1])
        self.assertIsInstance(game[2].role, Jester)
        self.assertIn("publish", game.context(2))
        self.assertNotIn("write_will", [t.__name__ for t in player_tools(game, 1, True)])

    async def test_dead_chat_waits_for_a_medium_who_can_hear_it(self):
        game = board(Jailor, Medium, Doctor)
        game.death(3, "test", "Doctor", "")

        async def decide(turn: Turn):
            """Bid to speak, then pass while counting the dead player's turns."""
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            return turn.schema()

        loop = Loop(game, decide)
        await loop.day_chat("discussion")
        game.prisoner = 2
        await loop.night()
        self.assertEqual(game.stats.seats[3].counts.agent_invocations, 0)
        await loop.night()
        self.assertEqual(game.stats.seats[3].counts.agent_invocations,
                         2 * game.settings.chat_cycles_per_phase.night)

    async def test_dead_medium_selects_a_seance_at_dusk(self):
        game = board(Medium, Doctor, Mafioso)
        game.settings.chat_cycles_per_phase.postgame = 0
        game.death(1, "test", "Medium", "")

        async def decide(turn: Turn):
            """Contact the Doctor before the Mafia kills them that night."""
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            if turn.seat == 1:
                if game.phase == "dusk":
                    next(tool for tool in turn.tools if tool.__name__ == "seance")(2)
                else:
                    self.assertTrue(turn.instruction.startswith("Medium seance"))
                    if turn.schema is Speech:
                        return Speech(kind="message", text="I can hear you.")
            if game.phase == "night actions" and turn.seat == 3:
                return Target(target=2)
            return turn.schema()

        await Loop(game, decide).run()
        lines: list[Event] = [e for e in game.events if e.channel == "Medium seance"]
        self.assertTrue(lines)
        self.assertTrue(all(e.audience == {1, 2} for e in lines))
        self.assertEqual(game[1].role.charges, 0)

    async def test_private_rooms_identify_the_channel_only_to_its_members(self):
        game = board(Jailor, Doctor, Mafioso, Blackmailer, Medium, Medium, Doctor)
        for p in game.players.values():
            p.day_chat_credits = 0
        game.prisoner = 2
        game.death(6, "test", "Medium", "")
        game[6].role.seance_target = 7

        async def decide(turn: Turn):
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            if turn.schema is Speech:
                return Speech(kind="message", text="Anyone here?")
            return turn.schema()

        await Loop(game, decide).night()
        rooms = {"Jailor chat": {1, 2}, "Mafia chat": {3, 4},
                 "Dead chat": {5, 6}, "Medium seance": {6, 7}}
        for channel, members in rooms.items():
            lines = [e for e in game.events if e.channel == channel]
            self.assertTrue(lines, channel)
            for line in lines:
                self.assertIn(f"[{channel}]", line.render(None))
                for seat in game.players:
                    if seat in members:
                        self.assertIn(f"[{channel}]", line.render(seat))
                    else:
                        self.assertIsNone(line.render(seat))
        jail = next(e for e in game.events if e.text.startswith("Jailor:"))
        self.assertNotIn("Player 1", jail.render(2))
        self.assertIn("Player 1 (Jailor)", jail.render(None))
        seance = next(e for e in game.events if e.channel == "Medium seance"
                      and e.text.startswith("Medium:"))
        self.assertNotIn("Player 6", seance.render(7))

    async def test_night_rooms_speak_concurrently_before_night_actions(self):
        game = board(Jailor, Doctor, Mafioso, Blackmailer, Medium, Medium, Doctor)
        game.prisoner = 2
        game.death(6, "test", "Medium", "")
        game[6].role.seance_target = 7
        rooms: set[str] = set()
        active_seats: set[int] = set()
        all_speaking = asyncio.Event()
        medium_bids = 0
        actions = 0

        async def decide(turn: Turn):
            """Hold the first speaker in each room until all four are speaking."""
            nonlocal medium_bids, actions
            if game.phase == "night actions":
                actions += 1
                self.assertEqual(sum(e.channel is not None for e in game.events), 16)
                return turn.schema()
            s = turn.seat
            self.assertNotIn(s, active_seats)
            active_seats.add(s)
            try:
                await asyncio.sleep(0)
                if turn.schema is Bid:
                    if s == 6:
                        self.assertIn(f'"your_private_scratch": "{game[s].scratch}"',
                                      turn.observation)
                        medium_bids += 1
                        next(t for t in turn.tools if t.__name__ == "write_scratch")(
                            f"bid {medium_bids}")
                    return Bid(bid="EARLY" if s in {1, 3, 5, 7} else "LATE")
                rooms.add(turn.instruction.split(",", 1)[0])
                if len(rooms) == 4:
                    all_speaking.set()
                await all_speaking.wait()
                return Speech(kind="message", text="Present.")
            finally:
                active_seats.remove(s)

        await asyncio.wait_for(Loop(game, decide).night(), 2)
        self.assertEqual(medium_bids, 4)
        self.assertGreater(actions, 0)
        self.assertEqual(game[6].role.charges, 0)

    async def test_failed_night_chat_cancels_other_rooms(self):
        game = board(Jailor, Doctor, Mafioso, Blackmailer)
        game.prisoner = 2
        mafia_speaking = asyncio.Event()
        mafia_stopped = asyncio.Event()

        async def decide(turn: Turn):
            """Fail the jail chat while a Mafia speaker is still waiting."""
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            if turn.instruction.startswith("Mafia chat"):
                mafia_speaking.set()
                try:
                    await asyncio.Future()
                finally:
                    mafia_stopped.set()
            await mafia_speaking.wait()
            raise RuntimeError("model unavailable")

        with self.assertRaisesRegex(RuntimeError, "model unavailable"):
            await asyncio.wait_for(Loop(game, decide).night(), 2)
        self.assertTrue(mafia_stopped.is_set())
        self.assertEqual(game.phase, "night")
