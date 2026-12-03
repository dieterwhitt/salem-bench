# dieter whittngham
# 12/03/2026
import io
import unittest
from contextlib import redirect_stderr
from unittest.mock import AsyncMock, patch

import httpx
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from openai import APIStatusError, APITimeoutError
from openai.types.responses import ResponseError

from sim.common.actions import Bid
from sim.common.agent import Agents, ProviderFailure
from sim.common.loop import Loop
from sim.common.settings import Connection
from sim.roles import Doctor, Mafioso
from test_night import board


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.game = board(Doctor, Mafioso)
        profile = Connection(base_url="https://local.test/v1", api_key="sk-test")
        self.log = io.StringIO()
        agents = Agents({"default": profile}, self.game.stats, self.log)
        self.loop = Loop(self.game, agents.decide)
        self.request = httpx.Request("POST", "https://local.test/v1/responses")

    def status_error(self, status: int, code: str) -> APIStatusError:
        """Build an SDK error whose response echoes connection credentials."""
        body: dict[str, str] = {
            "code": code,
            "message": "Provider detail\nfor https://local.test/v1 with sk-test",
        }
        response = httpx.Response(status, request=self.request,
                                  headers={"Retry-After": "2"})
        return APIStatusError("SDK summary", response=response, body=body)

    async def test_request_retries_preserve_completed_tools(self):
        def append_note() -> str:
            """Append a mark so a replayed tool call is visible."""
            self.game[1].scratch += "x"
            return "Saved"

        timeout = APITimeoutError(self.request)
        busy = self.status_error(503, "busy")
        tool = AIMessage(content="", tool_calls=[
            {"id": "note", "name": "append_note", "args": {}}])
        bid = AIMessage(content="", tool_calls=[
            {"id": "bid", "name": "Bid", "args": {"bid": "EARLY"}}])
        model = AsyncMock(side_effect=[timeout, tool, busy, busy, busy, bid])
        turn = self.loop.turn(1, Bid, "Choose a bid", [append_note])
        with (patch.object(ChatOpenAI, "ainvoke", model),
              patch("sim.common.agent.sleep", new_callable=AsyncMock) as sleep,
              redirect_stderr(io.StringIO()) as stderr):
            self.assertEqual(await self.loop.decide(turn), Bid(bid="EARLY"))
        self.assertEqual(model.await_count, 6)
        self.assertEqual(self.game[1].scratch, "x")
        self.assertEqual(self.game.stats.seats[1].counts.turns, 1)
        self.assertEqual([c.args[0] for c in sleep.await_args_list[1:]], [2] * 3)
        log = self.log.getvalue()
        self.assertEqual(stderr.getvalue(), log)
        self.assertEqual(len(log.splitlines()), 4)
        self.assertIn("Request timed out.", log)
        self.assertIn("attempt 3/4, retry in 2.0s: HTTP 503 (busy)", log)
        self.assertIn("Provider detail for [redacted] with [redacted]", log)

    async def test_exhausted_and_permanent_failures_stop(self):
        turn = self.loop.turn(2, Bid, "Choose a bid")
        for status, code, attempts in [(429, "rate_limit_exceeded", 4),
                                       (429, "insufficient_quota", 1),
                                       (401, "invalid_api_key", 1)]:
            with self.subTest(code=code):
                model = AsyncMock(side_effect=self.status_error(status, code))
                with (patch.object(ChatOpenAI, "ainvoke", model),
                      patch("sim.common.agent.sleep", AsyncMock()) as wait,
                      redirect_stderr(io.StringIO()) as stderr,
                      self.assertRaises(ProviderFailure) as failure):
                    await self.loop.decide(turn)
                log = stderr.getvalue()
                self.assertIn(f"attempt {attempts}/4, stopping: HTTP {status}", log)
                self.assertIn("Player 2 (default)", log)
                self.assertIn(str(failure.exception), log)
                self.assertNotIn("sk-test", log)
                self.assertNotIn("local.test", log)
                self.assertEqual(model.await_count, attempts)
                self.assertEqual(wait.await_count, attempts - 1)
        self.assertEqual(self.game.stats.seats[2].counts.turns, 0)

    async def test_response_error_can_retry_but_unrelated_errors_propagate(self):
        error = ResponseError(code="server_error", message="Worker restarting")
        model = AsyncMock(side_effect=[ValueError(error), ValueError("bad schema")])
        with (patch.object(ChatOpenAI, "ainvoke", model),
              patch("sim.common.agent.sleep", AsyncMock()) as wait,
              redirect_stderr(io.StringIO()) as stderr,
              self.assertRaisesRegex(ValueError, "bad schema")):
            await self.loop.decide(self.loop.turn(1, Bid, "Choose a bid"))
        self.assertIn("server_error: Worker restarting", stderr.getvalue())
        self.assertEqual(len(stderr.getvalue().splitlines()), 1)
        wait.assert_awaited_once()
