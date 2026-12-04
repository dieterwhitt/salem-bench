# dieter whittngham
# 12/03/2026
import re
import sys
from asyncio import sleep
from collections.abc import Iterator
from contextlib import contextmanager
from email.utils import parsedate_to_datetime
from random import uniform
from time import time
from typing import TextIO

from langchain.agents import create_agent
from langchain.agents.middleware import wrap_model_call
from langchain.agents.structured_output import ToolStrategy
from langchain_core.exceptions import ModelAPIError, ModelError
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from langsmith import Client, tracing_context
from openai import APIConnectionError, APIStatusError, OpenAIError
from openai.types.responses import ResponseError

from sim.common.actions import Response, speech_schema
from sim.common.loop import Turn
from sim.common.prompts import system_prompt
from sim.common.settings import Connection, LangSmith, required_secret, secret_values
from sim.common.stats import GameStats

MODEL_REQUEST_ATTEMPTS = 4 # the initial request plus three retries
INITIAL_RETRY_DELAY_SECONDS = 10
MISSING_DICT_REASON = re.compile(
    r"""\bdict['"]? object has no attribute ['"]reason['"]""")


class ProviderFailure(RuntimeError):
    """A terminal model failure already recorded in the operator's logs."""


def response_failure(error: ValueError) -> ModelError | None:
    """Recognize a provider error returned inside a successful HTTP response."""
    body = error.args[0] if error.args else None
    if isinstance(body, str) and MISSING_DICT_REASON.search(body):
        return ModelAPIError(body)
    if isinstance(body, ResponseError):
        body = body.model_dump()
    if not isinstance(body, dict) or not isinstance(body.get("message"), str):
        return None
    code = body.get("code") or body.get("type")
    message = f"{code}: {body['message']}" if code else body["message"]
    if not code and MISSING_DICT_REASON.search(message):
        return ModelAPIError(message)
    if code in ("server_error", "rate_limit_exceeded", "vector_store_timeout"):
        return ModelAPIError(message)
    return ModelError(message)


def retry_delay(
    error: Exception, attempt: int, *, stream_retry: bool = False
) -> float | None:
    """Return the wait for a temporary failure, or stop on a permanent error."""
    retry_after = 0.0
    if isinstance(error, APIStatusError):
        headers = error.response.headers
        retry_hint = headers.get("x-should-retry")
        no_quota = "insufficient_quota" in (error.code, error.type)
        if no_quota or retry_hint == "false":
            # repeating a request cannot restore an exhausted balance
            return None
        if (error.status_code not in {408, 409, 429} and error.status_code < 500
                and not (stream_retry and error.status_code in {400, 422})
                and retry_hint != "true"):
            return None
        if value := headers.get("retry-after-ms") or headers.get("retry-after"):
            # providers can specify milliseconds, seconds or an http date
            try:
                unit = 1000 if headers.get("retry-after-ms") else 1
                retry_after = float(value) / unit
            except ValueError:
                try:
                    retry_after = parsedate_to_datetime(value).timestamp() - time()
                except (TypeError, ValueError, OverflowError):
                    pass # use local backoff for an invalid date
            if retry_after > 120:
                # the provider requires a longer wait than the game allows
                return None
    elif not (isinstance(error, APIConnectionError)
              or isinstance(error, ModelError) and error.is_retryable):
        return None
    # spread simultaneous seats across the backoff window
    backoff = INITIAL_RETRY_DELAY_SECONDS * 2 ** (attempt - 1)
    return min(120, max(backoff, retry_after) + uniform(0, 2))


def provider_message(error: Exception, profile: Connection) -> str:
    """Extract the provider's explanation and redact connection credentials."""
    detail = str(error)
    if isinstance(error, APIStatusError):
        body = error.body
        if isinstance(body, dict):
            detail = body.get("message") or error.message
        elif isinstance(body, str) and body.strip():
            detail = body
        code = f" ({error.code})" if error.code else ""
        detail = f"HTTP {error.status_code}{code}: {detail}"
    elif isinstance(error, APIConnectionError):
        cause = error
        while isinstance(cause, APIConnectionError) and cause.__cause__:
            cause = cause.__cause__
        if cause is not error and str(cause) != detail:
            detail = f"{detail} {cause}"
    for value in (profile.base_url.get_secret_value().rstrip("/"),
                  profile.api_key.get_secret_value()):
        if value:
            detail = detail.replace(value, "[redacted]")
    return "".join(c if c.isprintable() else " " for c in detail)


@contextmanager
def agent_tracing(settings: LangSmith) -> Iterator[None]:
    """Scope tracing to one game and flush its traces on exit."""
    if not settings.tracing_enabled:
        # an ambient tracing flag must not override the game's opt-in
        with tracing_context(enabled=False):
            yield
        return
    key = required_secret(secret_values(), "LANGSMITH_API_KEY")
    client = Client(api_url=str(settings.endpoint_url), api_key=key.get_secret_value())
    try:
        with tracing_context(enabled=True, client=client, parent=False,
                             project_name=settings.project_name):
            yield
    finally:
        # give pending uploads time to finish even when a turn failed
        client.close(timeout=10)


class Agents:
    """Run independent LangChain turns on the configured model connections."""

    def __init__(self, connections: dict[str, Connection],
                 stats: GameStats | None = None, error_log: TextIO | None = None):
        self.connections = connections # credentials to redact from diagnostics
        self.error_log = error_log # optional spectator transcript for this game
        self.stats = stats # optional per-seat provider usage for a game report
        self.models = { # shared clients, with a new conversation for each turn
            name: ChatOpenAI(model=name,
                             base_url=profile.base_url.get_secret_value(),
                             api_key=profile.api_key, timeout=60, max_retries=0)
            for name, profile in connections.items()
        }

    async def decide(self, turn: Turn) -> Response:
        """Offer seat-scoped tools and require one typed final decision."""
        @wrap_model_call
        async def retry_request(request, handler):
            """Retry only this model request so completed tools run once."""
            for attempt in range(1, MODEL_REQUEST_ATTEMPTS + 1):
                try:
                    return await handler(request)
                except (OpenAIError, ModelError, ValueError,
                        AttributeError) as error:
                    if isinstance(error, AttributeError):
                        if (error.name != "reason"
                                or not isinstance(error.obj, dict)):
                            raise
                        error = ModelAPIError(str(error))
                    elif not isinstance(error, (OpenAIError, ModelError)):
                        # langchain wraps in-band provider errors in a value error
                        if (failure := response_failure(error)) is None:
                            raise
                        error = failure
                    message = provider_message(error, self.connections[turn.model])
                    # a streamed reply bypasses the gateway's buffered decoder
                    stream_retry = (MISSING_DICT_REASON.search(message) is not None
                                    and not request.model_settings.get("stream"))
                    delay = (retry_delay(error, attempt, stream_retry=stream_retry)
                             if attempt < MODEL_REQUEST_ATTEMPTS else None)
                    action = ("stopping" if delay is None
                              else f"retry in {delay:.1f}s")
                    if stream_retry and delay is not None:
                        request = request.override(model_settings={
                            **request.model_settings, "stream": True})
                        action = f"streamed {action}"
                    line = (f"[provider] Player {turn.seat} ({turn.model}), "
                            f"attempt {attempt}/{MODEL_REQUEST_ATTEMPTS}, "
                            f"{action}: {message}")
                    print(line, file=sys.stderr, flush=True)
                    if self.error_log is not None:
                        print(line, file=self.error_log, flush=True)
                    if delay is None:
                        raise ProviderFailure(line) from None
                    await sleep(delay)

        schema = (speech_schema(turn.message_char_limit)
                  if turn.message_char_limit is not None else turn.schema)
        agent = create_agent(self.models[turn.model], tools=turn.tools,
                             system_prompt=system_prompt(),
                             middleware=[retry_request],
                             response_format=ToolStrategy(schema))
        message = turn.observation + "\n\n" + turn.instruction
        result = await agent.ainvoke({"messages": [{"role": "user",
                                                    "content": message}]},
                                     config={"recursion_limit": 12})
        if self.stats is not None:
            counts = self.stats.seats[turn.seat].counts
            for reply in result["messages"]:
                if isinstance(reply, AIMessage):
                    counts.model_replies += 1
                    if usage := reply.usage_metadata:
                        counts.replies_with_usage += 1
                        counts.input_tokens += usage["input_tokens"]
                        counts.output_tokens += usage["output_tokens"]
        return result["structured_response"]
