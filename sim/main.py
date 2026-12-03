# dieter whittngham
# 12/03/2026
import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from random import Random
from secrets import randbits
from tempfile import NamedTemporaryFile

if __package__ in (None, ""):
    # allow direct execution as well as python -m sim.main
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openai import APIConnectionError, APIStatusError

from sim.common.actions import Bid
from sim.common.agent import Agents, agent_tracing
from sim.common.game import Event, Game
from sim.common.loop import Loop, player_tools
from sim.common.prompts import prompt
from sim.common.roster import draw_roster
from sim.common.settings import Settings, load_connections
from sim.logs import terminal_line


async def run(args: argparse.Namespace) -> None:
    """Apply the selected configuration to a game or a smoke test."""
    settings = Settings.load(args.config)
    with agent_tracing(settings.langsmith):
        await play(args, settings)


async def play(args: argparse.Namespace, settings: Settings) -> None:
    """Start a live ranked game or exercise one real bidding turn."""
    seed = args.seed if args.seed is not None else randbits(63)
    rng = Random(seed)
    players = draw_roster(rng, settings.models)
    agents = Agents(load_connections(settings.models))

    def display(event: Event) -> None:
        """Stream only entries visible from the selected perspective."""
        if (line := event.render(args.player)) is not None:
            print(terminal_line(line), flush=True)

    if args.smoke_test:
        game = Game(players, settings, rng, display)
        loop = Loop(game, agents.decide)
        seat = args.player or 1
        game.phase = "opening"
        turn = loop.turn(seat, Bid, prompt("smoke_test"),
                         player_tools(game, seat, True))
        result = await agents.decide(turn)
        if game[seat].scratch != "smoke test":
            raise RuntimeError("The live turn did not complete the scratch tool check")
        print(f"Live bid: {result.bid}. Scratch tool verified.")
        return

    directory = Path("logs")
    directory.mkdir(exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=directory,
                            prefix=f"game-{stamp}-", suffix=".log",
                            delete=False) as log:
        print(f"Game log: {log.name}", file=sys.stderr, flush=True)
        print(f"Seed: {seed}", file=log)
        models = {seat: p.model for seat, p in players.items()}
        print(f"Models by seat: {json.dumps(models)}", file=log)

        def record(event: Event) -> None:
            """Persist each spectator event before streaming the selected view."""
            print(event.render(None), file=log, flush=True)
            display(event)

        game = Game(players, settings, rng, record)
        await Loop(game, agents.decide).run()


def main() -> None:
    """Parse simulator options and report provider failures without secrets."""
    parser = argparse.ArgumentParser(description="Run a ranked Town of Salem game.")
    parser.add_argument("--config", type=Path, default=Path("config.yaml"))
    parser.add_argument("--seed", type=int, help="seed the roster and game rules")
    parser.add_argument("--player", type=int, choices=range(1, 16), metavar="1-15",
                        help="stream this player's view (default: spectator)")
    parser.add_argument("--smoke-test", action="store_true",
                        help="test one live agent turn with the scratch tool")
    try:
        asyncio.run(run(parser.parse_args()))
    except APIStatusError as error:
        parser.exit(1, f"Model provider returned HTTP {error.status_code} "
                    f"({error.code or 'API error'}).\n")
    except APIConnectionError:
        parser.exit(1, "Could not connect to the configured model provider.\n")


if __name__ == "__main__":
    main()
