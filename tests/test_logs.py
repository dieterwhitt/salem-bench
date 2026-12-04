# dieter whittngham
# 12/03/2026
import argparse
import io
import json
import os
import re
import sys
import unittest
from contextlib import chdir, redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import AsyncMock, patch

from langchain_core.exceptions import ModelAuthenticationError
from langchain_openai import ChatOpenAI

from sim.common.actions import Bid, Speech
from sim.common.agent import ProviderFailure
from sim.common.game import Event
from sim.logs import CHANNEL_COLORS, terminal_line
from sim.main import run


class TranscriptTests(unittest.IsolatedAsyncioTestCase):
    def test_channel_colors_only_style_labels_on_a_terminal(self):
        with (patch.object(sys.stdout, "isatty", return_value=True),
              patch.dict(os.environ, {"TERM": "xterm", "NO_COLOR": ""})):
            for channel, color in CHANNEL_COLORS.items():
                line = f"[1 night] [to Player 1] [{channel}] Message."
                styled = terminal_line(line)
                self.assertIn(f"\x1b[1;{color}m", styled)
                self.assertTrue(styled.endswith("\x1b[0m Message."))
                self.assertEqual(re.sub(r"\x1b\[[\d;]+m", "", styled), line)
            with patch.dict(os.environ, {"NO_COLOR": "1"}):
                self.assertEqual(terminal_line(line), line)
            with patch.object(sys.stdout, "isatty", return_value=False):
                self.assertEqual(terminal_line(line), line)

    def test_private_audience_preserves_anonymity_and_multiline_text(self):
        event = Event(1, "night", "Jailor: claim?\nYour will?",
                      "Player 3 (Jailor): claim?\nYour will?", frozenset({3, 7}))
        self.assertEqual(event.render(None), "[1 night] [to Player 3, Player 7] "
                         "Player 3 (Jailor): claim?\n    Your will?")
        self.assertEqual(event.render(7), "[1 night] [to Player 7] "
                         "Jailor: claim?\n    Your will?")
        self.assertIsNone(event.render(2))

    def test_official_results_in_live_and_saved_lines(self):
        def check(phase: str, body: str, phrase: str, color: int) -> None:
            """Verify the highlight and exact text for live and file input."""
            for ending in ("", "\n"):
                line = f"[4 {phase}] [public] {body}{ending}"
                styled = terminal_line(line)
                self.assertIn(f"\x1b[1;{color}m{phrase}\x1b[0m", styled)
                self.assertEqual(re.sub(r"\x1b\[[\d;]+m", "", styled), line)

        with (patch.object(sys.stdout, "isatty", return_value=True),
              patch.dict(os.environ, {"TERM": "xterm", "NO_COLOR": ""})):
            check("verdict", "Player 1 (Jailor) voted guilty.", "guilty", 31)
            check("verdict", "Player 2 voted innocent.", "innocent", 32)
            check("verdict", "Player 3 voted abstain.", "abstain", 33)
            check("nomination", "Player 4 is on trial.", "is on trial", 33)
            check("verdict", "Player 4 was acquitted.", "was acquitted", 32)
            check("last_words", "Player 4 died (hanged). Role: Jester.",
                  "died (hanged)", 31)
            check("dawn", "Player 5 died (Mafia). Role: Doctor.", "died (Mafia)", 31)
            check("end", "Town. Winning seats: [1, 2].", "Town", 35)
            for line in ("[4 verdict] [public] [Town chat] Player 2 voted guilty.",
                         "[4 dawn] [public] Player 2's will: Player 1 voted guilty.",
                         "    Player 1 voted guilty."):
                self.assertNotIn("\x1b[1;31mguilty", terminal_line(line))

    async def test_each_game_keeps_its_full_transcript(self):
        calls = 0

        async def decide(turn):
            """Select a prisoner each day and have everyone speak after the draw."""
            nonlocal calls
            calls += 1
            if turn.schema is Bid:
                return Bid(bid="MIDDLE")
            if turn.schema is Speech and turn.instruction.startswith("Postgame"):
                return Speech(kind="message", text="Good game.")
            for tool in turn.tools:
                if tool.__name__ == "jail":
                    tool(2 if turn.seat == 1 else 1)
            return turn.schema()

        args = argparse.Namespace(config=Path("config.yaml"), seed=1,
                                  smoke_test=False)
        with TemporaryDirectory() as directory, chdir(directory):
            args.config.write_text("chat_cycles_per_phase: {opening: 0, "
                                   "discussion: 0, voting: 0, night: 0}\n")
            with (patch("sim.main.load_connections", return_value={}),
                  patch("sim.main.Agents") as agents,
                  patch("sys.stdin", io.StringIO("spectator\n99\n4\n")),
                  redirect_stderr(io.StringIO()) as status):
                agents.return_value.decide = decide
                with redirect_stdout(io.StringIO()) as spectator:
                    await run(args)
                first = next(Path("results").iterdir())
                transcript = (first / "spectator.log").read_text()
                self.assertTrue(transcript.endswith(spectator.getvalue()))
                self.assertIn("Seed: 1\n", transcript)
                self.assertIn("gpt-6.2-sol", transcript)
                self.assertIn("Day 1 ----", transcript)
                self.assertIn("[1 setup] [spectator only] Alive (15):", transcript)
                self.assertIn("Night 1 ----", transcript)
                self.assertIn("Day 2 ----", transcript)
                self.assertRegex(transcript, r"\[1 night\] \[to Player [12]\] "
                                             "You are in jail tonight")
                self.assertIn("Winning seats:", transcript)
                self.assertEqual(transcript.count("[public] [Postgame chat]"), 30)
                report = json.loads((first / "stats.json").read_text())
                self.assertEqual(report["status"], "completed")
                self.assertEqual(report["seed"], 1)
                self.assertEqual(report["summary"]["agent_invocations"], calls)
                self.assertEqual(report["summary"]["turns"], calls)
                self.assertEqual(report["summary"]["outcome"], "Draw")
                self.assertIsNone(report["summary"]["winning_faction"])
                self.assertEqual(len(report["players"]), 15)
                self.assertEqual(calls, sum(p["turns"] for p in
                                            report["players"].values()))

                with redirect_stdout(io.StringIO()) as player:
                    await run(args)
                menu = status.getvalue()
                self.assertEqual(menu.count("Choose a console view"), 2)
                self.assertIn("Choose a listed seat or spectator.", menu)
                for seat, stats in report["players"].items():
                    self.assertIn(f"{int(seat):2}  {stats['initial_role']}\n", menu)
                self.assertNotIn("Choose a console view", transcript)
                runs = list(Path("results").iterdir())
                self.assertEqual(len(runs), 2)
                for path in runs:
                    self.assertEqual((path / "spectator.log").read_text(), transcript)
                    self.assertIn(path.name, status.getvalue())
                    povs = sorted((path / "players").glob("*.log"))
                    self.assertEqual(len(povs), 15)
                    for seat, pov in enumerate(povs, 1):
                        view = pov.read_text()
                        self.assertEqual(view.count("[public] [Postgame chat]"), 30)
                        self.assertEqual(pov.name, f"player-{seat:02}.log")
                        self.assertIn(f"Player {seat} was assigned ", view)
                        self.assertEqual(view.count(" was assigned "), 1)
                        self.assertNotIn("Models by seat:", view)
                        self.assertNotIn("Seed:", view)
                    self.assertEqual((path / "players/player-04.log").read_text(),
                                     player.getvalue())
                self.assertNotIn("You are in jail tonight", player.getvalue())
                self.assertNotIn("Alive (", player.getvalue())

    async def test_failed_game_writes_partial_stats_and_transcripts(self):
        args = argparse.Namespace(config=Path("config.yaml"), seed=1,
                                  smoke_test=False)
        fail = AsyncMock(side_effect=ModelAuthenticationError("Invalid test key"))
        env: dict[str, str] = {"MODEL_API_KEY": "fake-key",
                               "MODEL_BASE_URL": "http://localhost"}
        with TemporaryDirectory() as directory, chdir(directory):
            args.config.write_text("{}\n")
            with (patch.dict(os.environ, env),
                  patch("sys.stdin", io.StringIO()),
                  patch.object(ChatOpenAI, "ainvoke", fail),
                  redirect_stderr(io.StringIO()) as stderr,
                  redirect_stdout(io.StringIO())):
                with self.assertRaisesRegex(ProviderFailure, "Invalid test key"):
                    await run(args)
            path = next(Path("results").iterdir())
            self.assertIn("stopping: Invalid test key", stderr.getvalue())
            self.assertIn("stopping: Invalid test key",
                          (path / "spectator.log").read_text())
            for player_log in (path / "players").glob("*.log"):
                self.assertNotIn("Invalid test key", player_log.read_text())
            report = json.loads((path / "stats.json").read_text())
            self.assertEqual(report["status"], "incomplete")
            self.assertIsNone(report["summary"]["outcome"])
            self.assertGreater(report["summary"]["agent_invocations"], 0)
            self.assertEqual(report["summary"]["turns"], 0)
            self.assertIsNone(report["players"]["1"]["won"])
            self.assertTrue((path / "players/player-01.log").read_text())

    async def test_smoke_bid_uses_selected_seat_or_seat_one_for_spectators(self):
        async def decide(turn):
            """Complete the scratch check for the seat the CLI picked."""
            next(tool for tool in turn.tools if tool.__name__ == "write_scratch")(
                "smoke test")
            return turn.schema()

        args = argparse.Namespace(config=Path("config.yaml"), seed=1,
                                  smoke_test=True)
        with (patch("sim.main.load_connections", return_value={}),
              patch("sim.main.Agents") as agents, redirect_stderr(io.StringIO())):
            mock_decide = AsyncMock(side_effect=decide)
            agents.return_value.decide = mock_decide
            for answer, seat in [("7\n", 7), ("0\n", 1), ("\n", 1), ("", 1)]:
                with (self.subTest(answer=answer),
                      patch("sys.stdin", io.StringIO(answer)),
                      redirect_stdout(io.StringIO()) as output):
                    await run(args)
                    self.assertEqual(mock_decide.await_args.args[0].seat, seat)
                    self.assertEqual(output.getvalue().count(" was assigned "),
                                     1 if seat == 7 else 15)
