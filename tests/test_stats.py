# dieter whittngham
# 12/03/2026
import json
import unittest
from unittest.mock import AsyncMock, patch

from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI

from sim.common.actions import Bid, Speech, Target, Verdict
from sim.common.agent import Agents
from sim.common.loop import Loop, Turn, player_tools
from sim.common.settings import Connection
from sim.roles import Doctor, Jester, Mafioso, Mayor
from test_night import board


class StatsTests(unittest.IsolatedAsyncioTestCase):
    async def test_game_counts_delivered_actions_and_all_winning_seats(self):
        game = board(Mayor, Doctor, Jester, Mafioso)
        game[2].model, game[4].model = "doctor-model", "mafia-model"
        cycles = game.settings.chat_cycles_per_phase
        for phase in type(cycles).model_fields:
            setattr(cycles, phase, int(phase == "opening"))

        async def decide(turn: Turn):
            """Have town hang the jester, who then haunts the mafioso."""
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            if turn.schema is Speech:
                return {
                    1: Speech(kind="whisper", recipient=2, text="Work together?"),
                    2: Speech(kind="message", text="I am Sheriff."),
                    3: Speech(),
                    4: Speech(kind="whisper", recipient=4, text="Self"),
                }[turn.seat]
            if game.phase == "nomination" and turn.seat != 3:
                return Target(target=3)
            if turn.schema is Verdict:
                return Verdict(vote={1: "guilty", 2: "innocent",
                                     4: "abstain"}[turn.seat])
            if game.phase == "night actions" and turn.seat == 3:
                return Target(target=4)
            if game.phase == "dusk" and turn.seat == 1:
                next(tool for tool in turn.tools if tool.__name__ == "reveal")()
            return turn.schema()

        await Loop(game, decide).run()
        report = game.stats.report(1, "completed")
        summary, players = report["summary"], report["players"]
        self.assertEqual(summary["winning_faction"], "Town")
        self.assertEqual(summary["winning_seats"], [1, 2, 3])
        self.assertEqual(summary["winning_models"], ["default", "doctor-model"])
        self.assertTrue(players[3]["won"])
        self.assertFalse(players[4]["won"])
        self.assertEqual(summary["days_started"], 3)
        self.assertEqual(summary["nights_started"], 2)
        self.assertEqual(summary["chats_by_channel"],
                         {"Whisper": 1, "Town chat": 1})
        self.assertEqual(summary["chats"], 2)
        self.assertEqual(players[1]["teammate_whispers"], 1)
        self.assertEqual(players[3]["chat_passes"], 1)
        self.assertEqual(players[4]["rejected_chats"], 1)
        self.assertEqual(summary["nominations_cast"], 3)
        self.assertEqual(summary["nominations_with_teammate"], 2)
        self.assertEqual(players[4]["nominations_with_teammate"], 0)
        self.assertEqual(players[3]["times_on_trial"], 1)
        self.assertEqual(summary["verdicts"], {"guilty": 1, "innocent": 1,
                                               "abstain": 1})
        self.assertEqual(players[3]["death"], {"day": 2, "phase": "last_words",
                                              "causes": ["hanged"]})
        self.assertEqual(players[4]["death"], {"day": 3, "phase": "dawn",
                                              "causes": ["Jester"]})
        self.assertEqual(summary["deaths_by_cause"], {"hanged": 1, "Jester": 1})
        self.assertNotIn("I am Sheriff.", json.dumps(report))

    async def test_provider_usage_counts_each_returned_model_reply(self):
        game = board(Doctor, Mafioso)
        profile = Connection(base_url="http://localhost", api_key="test")
        agents = Agents({"default": profile}, game.stats)
        replies: list[AIMessage] = [
            AIMessage(content="", tool_calls=[
                {"id": "one", "name": "write_scratch", "args": {"text": "checked"}}],
                usage_metadata={"input_tokens": 22, "output_tokens": 4,
                                "total_tokens": 26}),
            AIMessage(content="", tool_calls=[{"id": "two", "name": "Bid",
                      "args": {"bid": "LATE"}}]),
        ]
        with patch.object(ChatOpenAI, "ainvoke", AsyncMock(side_effect=replies)):
            loop = Loop(game, agents.decide)
            turn = loop.turn(1, Bid, "Choose a bid", player_tools(game, 1, True))
            self.assertEqual(await loop.decide(turn), Bid(bid="LATE"))
            self.assertEqual(game[1].scratch, "checked")

        totals = game.stats.report(1, "running")["summary"]
        self.assertEqual(totals["agent_invocations"], 1)
        self.assertEqual(totals["model_replies"], 2)
        self.assertEqual(totals["replies_with_usage"], 1)
        self.assertEqual((totals["input_tokens"], totals["output_tokens"]), (22, 4))
