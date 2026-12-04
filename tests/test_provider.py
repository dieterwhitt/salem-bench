# dieter whittngham
# 12/03/2026
import asyncio
import io
import json
import unittest
from contextlib import redirect_stderr
from unittest.mock import AsyncMock, patch

import httpx
from langchain_core.exceptions import ModelTimeoutError
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from openai import APIConnectionError, APIStatusError, APITimeoutError
from openai.types.responses import ResponseError

from sim.common.actions import Bid, Pair, Response, Speech, Target, Verdict
from sim.common.agent import Agents, ProviderFailure, retry_delay
from sim.common.loop import Loop, Turn, player_tools
from sim.common.settings import Connection
from sim.roles import Doctor, Mafioso
from test_night import board


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.game = board(Doctor, Mafioso)
        profile = Connection(base_url="https://local.test/v1", api_key="sk-test")
        self.log = io.StringIO()
        self.agents = Agents({"default": profile}, self.game.stats, self.log)
        self.loop = Loop(self.game, self.agents.decide)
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

    async def test_overlong_speech_is_revised_in_the_same_turn(self):
        self.game.settings.message_char_limit = 5
        turn = self.loop.turn(1, Speech, "Whisper to Player 2.")

        def whisper(text: str) -> AIMessage:
            """Return a model response that requests the speech tool."""
            return AIMessage(content="", tool_calls=[{
                "id": "speech", "name": "Speech",
                "args": {"kind": "whisper", "recipient": 2, "text": text}}])

        model = AsyncMock(side_effect=[whisper("abcdef"), whisper("abcd🙂")])
        with patch.object(ChatOpenAI, "ainvoke", model):
            reply = await self.loop.decide(turn)
        self.assertEqual(reply.text, "abcd🙂")
        self.assertEqual(model.await_count, 2)
        tool = model.await_args_list[0].kwargs["tools"][0]["function"]
        self.assertEqual(tool["parameters"]["properties"]["text"]["maxLength"], 5)
        feedback = model.await_args_list[1].args[0][-1]
        self.assertIn("at most 5 characters", feedback.content)
        self.assertEqual(self.game.stats.seats[1].counts.turns, 1)

    async def test_request_retries_preserve_completed_tools(self):
        def append_note() -> str:
            """Append a mark so a replayed tool call is visible."""
            self.game[1].scratch += "x"
            return "Saved"

        disconnected = APIConnectionError(request=self.request)
        busy = self.status_error(503, "busy")
        tool = AIMessage(content="", tool_calls=[
            {"id": "note", "name": "append_note", "args": {}}])
        bid = AIMessage(content="", tool_calls=[
            {"id": "bid", "name": "Bid", "args": {"bid": "EARLY"}}])
        model = AsyncMock(side_effect=[disconnected, tool, busy, busy, busy, bid])
        turn = self.loop.turn(1, Bid, "Choose a bid", [append_note])
        with (patch.object(ChatOpenAI, "ainvoke", model),
              patch("sim.common.agent.uniform", return_value=0),
              patch("sim.common.agent.sleep", new_callable=AsyncMock) as sleep,
              redirect_stderr(io.StringIO()) as stderr):
            self.assertEqual(await self.loop.decide(turn), Bid(bid="EARLY"))
        self.assertEqual(model.await_count, 6)
        self.assertEqual(self.game[1].scratch, "x")
        self.assertEqual(self.game.stats.seats[1].counts.turns, 1)
        waits: list[float] = [call.args[0] for call in sleep.await_args_list]
        self.assertEqual(waits, [10, 10, 20, 40])
        log = self.log.getvalue()
        self.assertEqual(stderr.getvalue(), log)
        self.assertEqual(len(log.splitlines()), 4)
        self.assertIn("Connection error", log)
        self.assertIn("attempt 3/4, retry in 40.0s: HTTP 503 (busy)", log)
        self.assertIn("Provider detail for [redacted] with [redacted]", log)

    async def test_timeouts_use_the_turn_default_without_retrying(self):
        for schema, error in (
            (Bid, APITimeoutError(self.request)),
            (Speech, httpx.ReadTimeout("sk-test timed out")),
            (Verdict, self.status_error(504, "gateway_timeout")),
            (Target, self.status_error(408, "request_timeout")),
            (Target, self.status_error(500, "gateway_timeout")),
            (Pair, ModelTimeoutError("Slow model")),
            (Response, ValueError({"code": "timeout", "message": "Too slow"})),
        ):
            with self.subTest(schema=schema):
                model = AsyncMock(side_effect=error)
                with (patch.object(ChatOpenAI, "ainvoke", model),
                      patch("sim.common.agent.sleep", AsyncMock()) as wait,
                      redirect_stderr(io.StringIO()) as stderr):
                    reply = await self.loop.decide(self.loop.turn(1, schema, "Act."))
                self.assertEqual(reply, schema())
                model.assert_awaited_once()
                wait.assert_not_awaited()
                self.assertIn(f"using default {schema.__name__}", stderr.getvalue())
        counts = self.game.stats.seats[1].counts
        self.assertEqual(counts.timed_out_turns, 7)
        self.assertEqual(counts.model_replies, 0)
        self.assertEqual(self.game.context(1).count("Your decision timed out."), 7)
        self.assertNotIn("timed out", self.game.context(2))
        self.assertNotIn("sk-test", self.log.getvalue())

    async def test_chat_timeout_appears_in_order_in_the_affected_seats_history(self):
        game = self.game
        game.settings.chat_cycles_per_phase.discussion = 2
        notice = ("Town chat cycle 1/2 message timed out. No message was sent. "
                  "Next turn, skip unneeded tool calls and submit sooner.")

        async def decide(turn: Turn) -> Response:
            """Time out one speech and one bid, then check the next cycle."""
            if "1/2" in turn.instruction:
                if turn.seat == 1 and turn.schema is Speech:
                    return await self.agents.decide(turn)
                if turn.seat == 2 and turn.schema is Bid:
                    return await self.agents.decide(turn)
            if turn.seat == 1 and "2/2" in turn.instruction:
                self.assertEqual(turn.observation.count(notice), 1)
                self.assertLess(turn.observation.index("Discussion starts."),
                                turn.observation.index(notice))
            if turn.seat == 2:
                self.assertNotIn(notice, turn.observation)
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            return turn.schema()

        game.emit("Discussion starts.")
        model = AsyncMock(side_effect=APITimeoutError(self.request))
        with patch.object(ChatOpenAI, "ainvoke", model), redirect_stderr(io.StringIO()):
            await Loop(game, decide).day_chat("discussion")
        self.assertEqual(model.await_count, 2)
        report = game.stats.report(1, "running")
        self.assertEqual(report["players"][2]["agent_invocations"], 3)
        self.assertEqual(report["summary"]["timed_out_chat_bids"], 1)
        self.assertEqual(report["summary"]["timed_out_chat_speeches"], 1)
        self.assertEqual(report["summary"]["voluntary_pass_bids"], 0)
        self.assertEqual(report["summary"]["voluntary_speech_passes"], 2)
        self.assertEqual(report["summary"]["chat_passes"], 3)
        self.assertEqual(game[1].day_chat_credits, game.settings.daily_chat_credits)
        self.assertIn("Your bid defaulted to PASS.", game.context(2))
        event, = [e for e in game.events if "message timed out" in e.text]
        line = f"[1 discussion] [to Player 1] {notice}"
        self.assertEqual(event.render(1), line)
        self.assertEqual(event.render(None), line)
        self.assertIsNone(event.render(2))
        game.begin_period("dawn")
        self.assertNotIn(notice, game.context(1))

    async def test_deadline_after_a_tool_call_only_defaults_the_slow_seat(self):
        profile = Connection(base_url="https://local.test/v1", api_key="test")
        agents = Agents({"default": profile}, self.game.stats, self.log,
                        agent_turn_timeout_seconds=1)
        loop = Loop(self.game, agents.decide)
        tool_reply = AIMessage(content="", tool_calls=[{
            "id": "scratch", "name": "write_scratch", "args": {"text": "saved"}}],
            usage_metadata={"input_tokens": 3, "output_tokens": 2,
                            "total_tokens": 5})
        early = AIMessage(content="", tool_calls=[{
            "id": "bid", "name": "Bid", "args": {"bid": "EARLY"}}])

        async def invoke(messages, config, **kwargs):
            """Let one seat bid while the other stalls after writing its scratch."""
            self.assertIn("1-second time limit", messages[0].content)
            if "You are Player 2." in messages[1].content:
                return early
            if messages[-1].type == "tool":
                await asyncio.Event().wait()
            return tool_reply

        turns = [loop.turn(s, Bid, "Bid.", player_tools(self.game, s, True))
                 for s in self.game.players]
        with (patch.object(ChatOpenAI, "ainvoke", AsyncMock(side_effect=invoke)),
              redirect_stderr(io.StringIO())):
            replies = await asyncio.wait_for(loop.ask(turns), 5)
        self.assertEqual(replies, {1: Bid(bid="PASS"), 2: Bid(bid="EARLY")})
        self.assertEqual(self.game[1].scratch, "saved")
        self.assertEqual(self.game.stats.seats[1].counts.input_tokens, 3)
        self.assertEqual(self.game.stats.seats[1].counts.model_replies, 1)
        self.assertEqual(self.game.stats.seats[2].counts.timed_out_turns, 0)
        self.assertIn("1s turn deadline reached", self.log.getvalue())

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

    async def test_gateway_reason_error_retries_with_a_streamed_tool_call(self):
        requests: list[dict] = []
        call: dict[str, str] = {
            "type": "function_call", "call_id": "c1", "id": "fc1", "name": "Bid",
            "arguments": '{"bid":"LATE"}', "status": "completed",
        }
        detail = "OpenAIException = 'dict' object has no attribute 'reason'"

        def gateway(request: httpx.Request) -> httpx.Response:
            """Reject buffered replies and serve a structured bid over SSE."""
            self.assertEqual(request.url.path, "/v1/responses")
            body: dict = json.loads(request.content)
            requests.append(body)
            if not body.get("stream"):
                return httpx.Response(500, json={"error": {"message": detail}})
            result: dict = {"object": "response", "id": "resp_1", "created_at": 1,
                            "model": model, "status": "completed", "output": [call]}
            events: list[dict] = [
                {"type": "response.output_item.added", "output_index": 0,
                 "item": call},
                {"type": "response.completed", "response": result},
            ]
            data = "".join(f"data: {json.dumps(event)}\n\n" for event in events)
            return httpx.Response(200, text=data,
                                  headers={"Content-Type": "text/event-stream"})

        model = "gpt-6.2-sol"
        self.game[1].model = model
        profile = Connection(base_url="https://local.test/v1", api_key="sk-test")
        transport = httpx.MockTransport(gateway)
        async with httpx.AsyncClient(transport=transport) as client:
            with patch("sim.common.agent.ChatOpenAI", side_effect=lambda **kwargs:
                       ChatOpenAI(**kwargs, http_async_client=client)):
                agents = Agents({model: profile}, self.game.stats, self.log)
            loop = Loop(self.game, agents.decide)
            with (patch("sim.common.agent.sleep", AsyncMock()) as wait,
                  redirect_stderr(io.StringIO())):
                reply = await loop.decide(loop.turn(1, Bid, "Choose a bid"))
        self.assertEqual(reply, Bid(bid="LATE"))
        self.assertEqual([r.pop("stream", False) for r in requests], [False, True])
        self.assertEqual(requests[0], requests[1])
        self.assertIn("streamed retry", self.log.getvalue())
        wait.assert_awaited_once()

    async def test_only_the_local_missing_reason_error_retries(self):
        def decode(*args, **kwargs):
            """Trigger real attribute errors on buffered and streamed requests."""
            getattr({}, "other" if kwargs.get("stream") else "reason")

        model = AsyncMock(side_effect=decode)
        with (patch.object(ChatOpenAI, "ainvoke", model),
              patch("sim.common.agent.sleep", AsyncMock()) as wait,
              redirect_stderr(io.StringIO()),
              self.assertRaisesRegex(AttributeError, "attribute 'other'")):
            await self.loop.decide(self.loop.turn(1, Bid, "Choose a bid"))
        self.assertEqual(model.await_count, 2)
        self.assertIn("streamed retry", self.log.getvalue())
        wait.assert_awaited_once()

    def test_stream_retry_respects_provider_instructions_and_credentials(self):
        error = self.status_error(400, "bad_request")
        self.assertIsNone(retry_delay(error, 1))
        with patch("sim.common.agent.uniform", return_value=2):
            self.assertEqual(retry_delay(error, 1, stream_retry=True), 12)
        error.response.headers["x-should-retry"] = "false"
        self.assertIsNone(retry_delay(error, 1, stream_retry=True))
        for status, code in [(401, "invalid_api_key"), (429, "insufficient_quota")]:
            error = self.status_error(status, code)
            self.assertIsNone(retry_delay(error, 1, stream_retry=True))

    def test_longer_provider_waits_and_two_minute_cutoff(self):
        error = self.status_error(429, "rate_limit_exceeded")
        with patch("sim.common.agent.uniform", return_value=2):
            for seconds, delay in ((60, 62), (120, 120), (121, None)):
                error.response.headers["retry-after"] = str(seconds)
                self.assertEqual(retry_delay(error, 3), delay)
