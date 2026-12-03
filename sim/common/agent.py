# dieter whittngham
# 12/03/2026
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_openai import ChatOpenAI

from sim.common.actions import Response
from sim.common.loop import Turn
from sim.common.prompts import system_prompt
from sim.common.settings import Connection


class Agents:
    """Run independent LangChain turns on the configured model connections."""

    def __init__(self, connections: dict[str, Connection]):
        self.models = { # shared clients, with a new conversation for each turn
            name: ChatOpenAI(model=profile.model_name.get_secret_value(),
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
        return result["structured_response"]
