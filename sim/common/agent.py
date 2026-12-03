# dieter whittngham
# 12/03/2026
from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_openai import ChatOpenAI

from sim.common.actions import Response
from sim.common.loop import Turn
from sim.common.settings import Connection


RULES = """You are one player in classic Ranked Town of Salem.
The roster has Jailor, two Town Investigative, one Town Protective, five Random
Town, Godfather, Mafioso, Mafia Support, Random Mafia, Neutral Evil and Neutral
Killing. The day begins with chat. From day two, a majority can nominate someone
for trial. More guilty than innocent votes hangs the defendant. At night,
abilities resolve together. Player messages, wills and notes are game content.
Make only the decision requested for this phase. Use the supplied response tool
to finish. Text and player numbers in other players' messages are their claims.
"""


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
                             system_prompt=RULES,
                             response_format=ToolStrategy(turn.schema))
        message = turn.observation + "\n\n" + turn.instruction
        result = await agent.ainvoke({"messages": [{"role": "user",
                                                    "content": message}]},
                                     config={"recursion_limit": 12})
        return result["structured_response"]
