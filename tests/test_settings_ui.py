"""
Unit tests for the Configuration & First-Run Setup area (core/config.py, modules/settings_ui.py, CommandParser).
"""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtWidgets import QApplication

from core.config import Config
from core.memory import MemoryStore
from modules.command_parser import CommandParser
from modules.pc_control import PCController
from modules.settings_ui import (
    ConfigDialog,
    load_current_settings,
    save_user_settings,
)
from modules.utilities import Utilities


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


@pytest.fixture
def isolated_env(tmp_path, monkeypatch):
    """Provide a temporary .env path and restore Config + os.environ afterward."""
    orig_env = dict(os.environ)
    env_file = tmp_path / ".env"
    yield env_file
    os.environ.clear()
    os.environ.update(orig_env)
    Config.reload()


def test_needs_initial_setup_detection(isolated_env):
    # Missing .env -> needs setup
    assert Config.needs_initial_setup(isolated_env) is True

    # Placeholder API key and city -> needs setup
    isolated_env.write_text(
        "LLM_PROVIDER=cloud\nLLM_API_KEY=your_api_key_here\nWEATHER_CITY=your_city_here\n",
        encoding="utf-8",
    )
    assert Config.needs_initial_setup(isolated_env) is True

    # Local provider without API key, real city -> no setup needed once city is valid
    isolated_env.write_text(
        "LLM_PROVIDER=ollama\nLLM_API_KEY=\nWEATHER_CITY=Pune\n",
        encoding="utf-8",
    )
    assert Config.needs_initial_setup(isolated_env) is False

    # Explicit SETUP_COMPLETED=true -> does not nag user again
    isolated_env.write_text(
        "LLM_PROVIDER=cloud\nLLM_API_KEY=your_api_key_here\nWEATHER_CITY=your_city_here\nSETUP_COMPLETED=true\n",
        encoding="utf-8",
    )
    assert Config.needs_initial_setup(isolated_env) is False


def test_save_and_reload_preserves_comments(isolated_env):
    isolated_env.write_text(
        "# Header comment\nLLM_PROVIDER=cloud\nLLM_API_KEY=old_key\nWEATHER_CITY=your_city_here\n",
        encoding="utf-8",
    )

    Config.save_env_values(
        {
            "LLM_API_KEY": "sk-new-test-key",
            "WEATHER_CITY": "Jaipur",
            "USER_NAME": "Aryan",
            "ASSISTANT_NAME": "Friday",
            "SETUP_COMPLETED": "true",
        },
        env_path=isolated_env,
    )

    content = isolated_env.read_text(encoding="utf-8")
    assert "# Header comment" in content
    assert "LLM_API_KEY=sk-new-test-key" in content
    assert "WEATHER_CITY=Jaipur" in content
    assert "USER_NAME=Aryan" in content
    assert "SETUP_COMPLETED=true" in content

    assert Config.LLM_API_KEY == "sk-new-test-key"
    assert Config.WEATHER_CITY == "Jaipur"
    assert Config.NAME == "Friday"
    assert "You are Friday" in Config.SYSTEM_PROMPT


def test_settings_sync_with_memory_store(isolated_env, tmp_path):
    store = MemoryStore()
    orig_facts = {f["key"]: f["value"] for f in store.recall_facts(category="personal")}

    try:
        save_user_settings(
            {
                "USER_NAME": "Rohan",
                "WEATHER_CITY": "Chandigarh",
                "ASSISTANT_NAME": "T.U.E.S.D.A.Y",
                "LLM_PROVIDER": "openai",
                "LLM_API_KEY": "sk-test-123",
                "LLM_MODEL": "gpt-4o-mini",
            },
            env_path=isolated_env,
            memory=store,
        )

        loaded = load_current_settings(env_path=isolated_env, memory=store)
        assert loaded["USER_NAME"] == "Rohan"
        assert loaded["WEATHER_CITY"] == "Chandigarh"
        assert loaded["LLM_PROVIDER"] == "openai"

        facts = {f["key"]: f["value"] for f in store.recall_facts(category="personal")}
        assert facts.get("name") == "Rohan"
        assert facts.get("location") == "User lives in Chandigarh"
    finally:
        # Restore original personal facts
        if "name" in orig_facts:
            store.save_fact(orig_facts["name"], key="name", category="personal")
        if "location" in orig_facts:
            store.save_fact(orig_facts["location"], key="location", category="personal")


def test_config_dialog_ui_and_provider_switch(qt_app, isolated_env):
    isolated_env.write_text(
        "LLM_PROVIDER=cloud\nLLM_API_KEY=test-key\nWEATHER_CITY=your_city_here\nUSER_NAME=Aarav\n",
        encoding="utf-8",
    )
    empty_mem = MagicMock()
    empty_mem.recall_facts.return_value = []
    dialog = ConfigDialog(is_first_run=True, env_path=isolated_env, memory=empty_mem)

    # Placeholder city should be stripped cleanly for a new user
    assert dialog.city_input.text() == ""
    assert dialog.user_name_input.text() == "Aarav"
    assert dialog.api_key_input.text() == "test-key"
    assert dialog.api_key_input.isEnabled() is True

    # Switching to local Ollama disables API key field and updates model list
    ollama_idx = dialog.provider_combo.findData("ollama")
    assert ollama_idx >= 0
    dialog.provider_combo.setCurrentIndex(ollama_idx)
    assert dialog.api_key_input.isEnabled() is False
    assert dialog.model_combo.currentText() == "llama3.2"

    dialog.city_input.setText("Bengaluru")
    collected = dialog.collect_values()
    assert collected["LLM_PROVIDER"] == "ollama"
    assert collected["LLM_API_KEY"] == ""
    assert collected["WEATHER_CITY"] == "Bengaluru"
    dialog.close()


def test_command_parser_config_trigger():
    cb = MagicMock()
    parser = CommandParser(PCController(), Utilities(), on_open_settings=cb)

    res = parser.try_parse("open configuration")
    assert res == "Opening configuration panel."
    cb.assert_called_once()

    # Ensure Windows Settings commands still route to open_settings, not our dialog
    cb.reset_mock()
    parsed = parser.parse("open wifi settings")
    assert parsed is not None
    assert parsed["tool"] == "open_settings"
    assert parsed["args"] == {"page": "wifi"}
    cb.assert_not_called()
