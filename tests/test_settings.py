# dieter whittngham
# 12/03/2026
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from sim.common.settings import Models, Settings, load_connections


class SettingsTests(unittest.TestCase):
    def test_yaml_defaults_and_validation(self):
        self.assertEqual(Settings.load(Path("config.yaml")), Settings())
        with self.assertRaises(ValidationError):
            Settings(message_limit=5)
        with self.assertRaises(ValidationError):
            Settings(chat_cycles_per_phase={"night": -1})

    @patch.dict("os.environ", {}, clear=True)
    def test_profiles_and_model_names_require_complete_triples(self):
        with tempfile.TemporaryDirectory() as directory:
            env = Path(directory, ".env")
            env.write_text("MODEL_NAME=a\nMODEL_API_KEY=test-key\n"
                           "MODEL_BASE_URL=https://example.test/v1\n"
                           "MODEL_ALT_NAME=b\nMODEL_ALT_BASE_URL=http://localhost/v1\n")
            models = Models(mafia="alt", neutral="a")
            with self.assertRaisesRegex(ValueError, "MODEL_ALT_API_KEY"):
                load_connections(models, env)
            with patch.dict("os.environ", {"MODEL_ALT_API_KEY": "test-key-2"}):
                found = load_connections(models, env)
            self.assertEqual(found["a"], found["default"])
            self.assertEqual(found["alt"].model_name.get_secret_value(), "b")
            self.assertNotIn("test-key", repr(found))
