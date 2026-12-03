# dieter whittngham
# 12/03/2026
from collections.abc import Iterator
from contextlib import contextmanager

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.messages import AIMessage
from langchain_openai import ChatOpenAI
from langsmith import Client, tracing_context

from sim.common.actions import Response
from sim.common.loop import Turn
from sim.common.prompts import system_prompt
from sim.common.settings import Connection, LangSmith, required_secret, secret_values
from sim.common.stats import GameStats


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
                 stats: GameStats | None = None):
        self.stats = stats # optional per-seat provider usage for a game report
        self.models = { # shared clients, with a new conversation for each turn
            name: ChatOpenAI(model=name,
                             base_url=profile.base_url.get_secret_value(),
                             api_key=profile.api_key, timeout=60, max_retries=1)
            for name, profile in connections.items()
        }

    async def decide(self, turn: Turn) -> Response:
        """Offer seat-scoped tools and require one typed final decision."""
        agent = create_agent(self.models[turn.model], tools=turn.tools,
                             system_prompt=system_prompt(),
                             response_format=ToolStrategy(turn.schema))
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
