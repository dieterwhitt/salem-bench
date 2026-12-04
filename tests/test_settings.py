# dieter whittngham
# 12/03/2026
import tempfile
import unittest
from contextlib import chdir
from pathlib import Path
from unittest.mock import patch

from langchain_core.callbacks.manager import CallbackManager
from langchain_core.tracers.langchain import LangChainTracer
from pydantic import ValidationError

from sim.common.agent import Agents, agent_tracing
from sim.common.settings import Settings, load_connections


class SettingsTests(unittest.TestCase):
    def test_yaml_defaults_and_validation(self):
        self.assertEqual(Settings.load(Path("config.yaml")), Settings())
        self.assertEqual(Settings().agent_turn_timeout_seconds, 120)
        self.assertEqual(Settings().chat_speech_mode, "sequential")
        self.assertEqual(Settings().day_chat_credit_cap, 3)
        for field in ("daily_chat_credits", "additional_chat_credits_per_trial"):
            self.assertEqual(getattr(Settings(**{field: 0}), field), 0)
            with self.assertRaises(ValidationError):
                Settings(**{field: -1})
        with self.assertRaises(ValidationError):
            Settings(agent_turn_timeout_seconds=0)
        with self.assertRaises(ValidationError):
            Settings(message_limit=5)
        with self.assertRaises(ValidationError):
            Settings(chat_cycles_per_phase={"night": -1})
        with self.assertRaises(ValidationError):
            Settings(chat_speech_mode="parallel")

    @patch.dict("os.environ", {"LANGSMITH_TRACING": "true"}, clear=True)
    def test_tracing_is_off_by_default_even_with_a_shell_flag(self):
        with (patch("sim.common.agent.Client") as client,
              agent_tracing(Settings().langsmith)):
            self.assertFalse(any(isinstance(h, LangChainTracer)
                                 for h in CallbackManager.configure().handlers))
        client.assert_not_called()

    @patch.dict("os.environ", {}, clear=True)
    def test_enabled_tracing_uses_yaml_destination_and_separate_key(self):
        with tempfile.TemporaryDirectory() as directory, chdir(directory):
            config = Path("config.yaml")
            config.write_text("langsmith:\n  tracing_enabled: true\n"
                              "  endpoint_url: http://localhost:9000/api\n"
                              "  project_name: trial-runs\n")
            settings = Settings.load(config).langsmith
            Path(".env").write_text("MODEL_API_KEY=model-only\n")
            with self.assertRaisesRegex(ValueError, "LANGSMITH_API_KEY"):
                with agent_tracing(settings):
                    self.fail("tracing started without its key")
            Path(".env").write_text("LANGSMITH_API_KEY=trace-only\n")
            with patch("sim.common.agent.Client", autospec=True) as client:
                with agent_tracing(settings):
                    tracer = next(h for h in CallbackManager.configure().handlers
                                  if isinstance(h, LangChainTracer))
                    self.assertIs(tracer.client, client.return_value)
                    self.assertEqual(tracer.project_name, "trial-runs")
                client.assert_called_once_with(api_url="http://localhost:9000/api",
                                               api_key="trace-only")
                client.return_value.close.assert_called_once_with(timeout=10)

    @patch.dict("os.environ", {}, clear=True)
    def test_yaml_model_names_reach_clients_with_their_selected_credentials(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory, ".env")
            env.write_text("MODEL_API_KEY=test-key\n"
                           "MODEL_BASE_URL=https://example.test/v1\n"
                           "MODEL_ALT_BASE_URL=http://localhost/v1\n")
            config = Path(directory, "config.yaml")
            config.write_text("models:\n  town: a\n  mafia: b\n  neutral: a\n"
                              "  override: {role: Jailor, model: c}\n"
                              "  credential_env_prefixes: {c: MODEL_ALT}\n")
            models = Settings.load(config).models
            with self.assertRaisesRegex(ValueError, "MODEL_ALT_API_KEY"):
                load_connections(models, env)
            with patch.dict("os.environ", {"MODEL_ALT_API_KEY": "test-key-2"}):
                found = load_connections(models, env)
            self.assertEqual(found["a"], found["b"])
            self.assertEqual(found["c"].api_key.get_secret_value(), "test-key-2")
            self.assertEqual(found["c"].base_url.get_secret_value(),
                             "http://localhost/v1")
            self.assertNotIn("test-key", repr(found))
            agents = Agents(found)
            self.assertEqual({name: client.model_name
                              for name, client in agents.models.items()},
                             {"a": "a", "b": "b", "c": "c"})
