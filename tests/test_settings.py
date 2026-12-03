# dieter whittngham
# 12/03/2026
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from sim.common.agent import Agents
from sim.common.settings import Settings, load_connections


class SettingsTests(unittest.TestCase):
    def test_yaml_defaults_and_validation(self):
        self.assertEqual(Settings.load(Path("config.yaml")), Settings())
        with self.assertRaises(ValidationError):
            Settings(message_limit=5)
        with self.assertRaises(ValidationError):
            Settings(chat_cycles_per_phase={"night": -1})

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
