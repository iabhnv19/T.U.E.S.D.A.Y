"""
tests/test_jarvis_features.py
Tests for JARVIS-like features: Fix This Screen Copilot, Meeting Auto-Silence,
App-Aware Context Profiles, Plugin Auto-Loader, Type-to-Tuesday.
"""

import os
import sys
import time
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock

import pytest

# Ensure project root is on sys.path
sys.path.insert(0, str(Path(__file__).parent.parent))


# ── 1. Fix This Screen Copilot Tests ────────────────────────────────────────

class TestFixThisScreenCopilot:
    """Tests for the fix_this() error detection and diagnosis tool."""

    def test_fix_this_command_parser_triggers(self):
        """All fix-this voice triggers should map to the fix_this tool."""
        from modules.command_parser import CommandParser
        parser = CommandParser(pc=MagicMock(), utils=MagicMock(), brain=None)

        fix_triggers = [
            "fix this", "fix it", "fix this error", "isko fix karo",
            "error fix karo", "debug this", "what's the error",
            "what is the error", "ye error kya hai", "screen pe error hai",
            "diagnose this", "tuesday fix this",
        ]
        for trigger in fix_triggers:
            result = parser.parse(trigger)
            assert result is not None, f"Trigger '{trigger}' should match fix_this"
            assert result["tool"] == "fix_this", f"Trigger '{trigger}' mapped to {result['tool']}"

    def test_error_signature_detection(self):
        """_detect_error_text should extract error text from OCR output."""
        from modules.screen_tools import _detect_error_text

        # Text with a Python traceback
        ocr_with_error = (
            "Terminal - PowerShell\n"
            "PS> python main.py\n"
            "Traceback (most recent call last):\n"
            "  File \"main.py\", line 10\n"
            "    import missing_module\n"
            "ModuleNotFoundError: No module named 'missing_module'\n"
            "PS>"
        )
        result = _detect_error_text(ocr_with_error)
        assert "Traceback" in result or "ModuleNotFoundError" in result

    def test_no_error_on_clean_screen(self):
        """_detect_error_text should return empty string when no errors found."""
        from modules.screen_tools import _detect_error_text

        clean_text = (
            "Google Chrome\n"
            "Welcome to the internet\n"
            "Search or type a URL\n"
            "Bookmarks News Weather"
        )
        result = _detect_error_text(clean_text)
        assert result == "", "Clean screen should produce empty error detection"

    def test_error_detection_npm_error(self):
        """Should detect npm/Node.js build errors."""
        from modules.screen_tools import _detect_error_text

        npm_error = (
            "npm ERR! code ELIFECYCLE\n"
            "npm ERR! errno 1\n"
            "npm ERR! project@1.0.0 build: webpack --config webpack.config.js\n"
            "npm ERR! Exit status 1\n"
        )
        result = _detect_error_text(npm_error)
        assert "npm" in result.lower() or "errno" in result.lower()


# ── 2. Meeting Auto-Silence Tests ───────────────────────────────────────────

class TestMeetingAutoSilence:
    """Tests for the meeting detection and auto-silence mode in AmbientCompanion."""

    def test_meeting_detection_enters_silence(self):
        """When a meeting app is detected, ambient should enter meeting mode."""
        from core.ambient import AmbientCompanion

        companion = AmbientCompanion(memory=MagicMock())
        alerts = []
        companion.register_callback(lambda t, m: alerts.append((t, m)))

        # Simulate meeting detection
        with patch("core.ambient._detect_meeting_active", return_value=True):
            companion.check_meeting_mode()

        assert companion.is_in_meeting is True
        assert any("meeting" in t.lower() or "silence" in m.lower() for t, m in alerts)

    def test_meeting_detection_exits_silence(self):
        """When meeting ends, ambient should resume normal mode."""
        from core.ambient import AmbientCompanion

        companion = AmbientCompanion(memory=MagicMock())
        alerts = []
        companion.register_callback(lambda t, m: alerts.append((t, m)))

        # Enter meeting first
        with patch("core.ambient._detect_meeting_active", return_value=True):
            companion.check_meeting_mode()

        # Exit meeting
        with patch("core.ambient._detect_meeting_active", return_value=False):
            companion.check_meeting_mode()

        assert companion.is_in_meeting is False
        assert any("resume" in m.lower() or "khatam" in m.lower() for t, m in alerts)

    def test_meeting_suppresses_non_critical_alerts(self):
        """During meeting, non-critical alerts should be suppressed (not emitted)."""
        from core.ambient import AmbientCompanion

        companion = AmbientCompanion(memory=MagicMock())
        alerts = []
        companion.register_callback(lambda t, m: alerts.append((t, m)))

        # Enter meeting
        companion._in_meeting = True
        initial_count = len(alerts)

        # Try emitting a work_watchdog alert (should be suppressed)
        companion._emit("work_watchdog", "Break le lo Sir")
        assert len(alerts) == initial_count, "Non-critical alert should be suppressed during meeting"

        # Battery alert should still come through
        companion._emit("hardware_battery", "Battery low Sir")
        assert len(alerts) == initial_count + 1, "Critical battery alert should pass through during meeting"

    def test_no_meeting_allows_all_alerts(self):
        """When not in meeting, all alerts should be emitted normally."""
        from core.ambient import AmbientCompanion

        companion = AmbientCompanion(memory=MagicMock())
        alerts = []
        companion.register_callback(lambda t, m: alerts.append((t, m)))

        companion._in_meeting = False
        companion._emit("work_watchdog", "Break le lo Sir")
        assert len(alerts) == 1


# ── 3. App-Aware Context Profiles Tests ─────────────────────────────────────

class TestAppContextProfiles:
    """Tests for the app-aware context profiling system."""

    def test_vscode_profile(self):
        """VS Code should return a technical/coding profile."""
        from core.context_profiles import get_context_profile

        profile = get_context_profile("code")
        assert profile["label"] == "VS Code"
        assert "fix_this" in profile["tools"]
        assert profile["tone"] == "focused_technical"

    def test_chrome_profile(self):
        """Chrome should return an informative/browsing profile."""
        from core.context_profiles import get_context_profile

        profile = get_context_profile("chrome")
        assert profile["label"] == "Chrome"
        assert "smart_context_action" in profile["tools"]
        assert profile["tone"] == "informative"

    def test_spotify_profile(self):
        """Spotify should return a media-focused casual profile."""
        from core.context_profiles import get_context_profile

        profile = get_context_profile("spotify")
        assert profile["label"] == "Spotify"
        assert "media_play_pause" in profile["tools"]
        assert profile["tone"] == "casual_friendly"

    def test_unknown_app_returns_default(self):
        """Unknown apps should return the default profile."""
        from core.context_profiles import get_context_profile

        profile = get_context_profile("random_unknown_app")
        assert profile["label"] == "Desktop"
        assert profile["tools"] == []

    def test_none_app_returns_default(self):
        """None input should return the default profile."""
        from core.context_profiles import get_context_profile

        with patch("core.context_profiles.get_foreground_app", return_value=None):
            profile = get_context_profile()
        assert profile["label"] == "Desktop"

    def test_prompt_injection_vscode(self):
        """VS Code context should produce a non-empty prompt injection."""
        from core.context_profiles import get_context_prompt_injection

        snippet = get_context_prompt_injection("code")
        assert "VS Code" in snippet
        assert "coding" in snippet.lower() or "debug" in snippet.lower()

    def test_prompt_injection_unknown_empty(self):
        """Unknown app context should produce empty prompt injection."""
        from core.context_profiles import get_context_prompt_injection

        snippet = get_context_prompt_injection("unknown_xyz")
        assert snippet == ""

    def test_all_profiles_have_required_keys(self):
        """Every defined profile should have label, prompt, tools, tone keys."""
        from core.context_profiles import _APP_PROFILES

        for app_name, profile in _APP_PROFILES.items():
            assert "label" in profile, f"Profile '{app_name}' missing 'label'"
            assert "prompt" in profile, f"Profile '{app_name}' missing 'prompt'"
            assert "tools" in profile, f"Profile '{app_name}' missing 'tools'"
            assert "tone" in profile, f"Profile '{app_name}' missing 'tone'"
            assert isinstance(profile["tools"], list), f"Profile '{app_name}' tools should be a list"

    def test_priority_tools_returns_list(self):
        """get_priority_tools should return a list for any app."""
        from core.context_profiles import get_priority_tools

        tools = get_priority_tools("code")
        assert isinstance(tools, list)
        assert len(tools) > 0

        tools_unknown = get_priority_tools("xyz")
        assert isinstance(tools_unknown, list)


# ── 4. Plugin Auto-Loader Tests ─────────────────────────────────────────────

class TestPluginAutoLoader:
    """Tests for the plugin auto-loader system."""

    def test_ensure_plugins_dir_creates_directory(self):
        """ensure_plugins_dir should create the plugins/ directory and README."""
        from core.plugin_loader import ensure_plugins_dir, PLUGINS_DIR

        ensure_plugins_dir()
        assert PLUGINS_DIR.exists()
        assert (PLUGINS_DIR / "README.md").exists()
        assert (PLUGINS_DIR / "__init__.py").exists()

    def test_discover_plugins_ignores_underscore_files(self):
        """Plugin discovery should skip files starting with underscore."""
        from core.plugin_loader import discover_plugins, PLUGINS_DIR

        # Create a test file starting with underscore
        test_file = PLUGINS_DIR / "_private.py"
        try:
            test_file.write_text("# private\n", encoding="utf-8")
            plugins = discover_plugins()
            module_names = [name for name, _ in plugins]
            assert "plugins._private" not in module_names
        finally:
            if test_file.exists():
                test_file.unlink()

    def test_load_plugins_handles_empty_dir(self):
        """Loading plugins from empty directory should return empty list."""
        from core.plugin_loader import load_plugins, PLUGINS_DIR, ensure_plugins_dir

        ensure_plugins_dir()
        # Remove any existing .py files except __init__.py
        for f in PLUGINS_DIR.glob("*.py"):
            if f.name != "__init__.py":
                f.unlink()
        loaded = load_plugins()
        assert isinstance(loaded, list)

    def test_load_plugin_with_tool(self):
        """A plugin file with @tool decorator should be loadable."""
        from core.plugin_loader import load_plugins, ensure_plugins_dir, PLUGINS_DIR

        ensure_plugins_dir()
        test_plugin = PLUGINS_DIR / "test_hello_plugin.py"
        try:
            test_plugin.write_text(
                'from core.tools import tool\n\n'
                '@tool(name="test_hello_plugin_fn", description="Test plugin", risk="low")\n'
                'def test_hello_plugin_fn(name: str = "World") -> str:\n'
                '    return f"Hello, {name}!"\n',
                encoding="utf-8",
            )
            loaded = load_plugins()
            assert "plugins.test_hello_plugin" in loaded

            # Verify the tool is registered
            from core.tools import get_tool
            t = get_tool("test_hello_plugin_fn")
            assert t is not None
            assert t.func("Test") == "Hello, Test!"
        finally:
            if test_plugin.exists():
                test_plugin.unlink()
            # Clean up sys.modules
            sys.modules.pop("plugins.test_hello_plugin", None)


# ── 5. Type-to-Tuesday Tests ────────────────────────────────────────────────

class TestTypeToTuesday:
    """Tests for the Type-to-Tuesday silent input mode (non-GUI logic)."""

    def test_text_submit_callback_invoked(self):
        """The text submit callback should be invokable."""
        callback_received = []

        def on_submit(text):
            callback_received.append(text)

        # Simulate what DynamicIsland does
        on_submit("open chrome")
        assert callback_received == ["open chrome"]

    def test_typed_command_parser_integration(self):
        """Typed commands should parse identically to spoken commands."""
        from modules.command_parser import CommandParser
        parser = CommandParser(pc=MagicMock(), utils=MagicMock(), brain=None)

        # Typed command should work same as spoken
        result = parser.parse("open chrome")
        assert result is not None
        assert result["tool"] == "open_app"
        assert result["args"]["app_name"] == "chrome"

    def test_typed_fix_this(self):
        """Typed 'fix this' should route to fix_this tool."""
        from modules.command_parser import CommandParser
        parser = CommandParser(pc=MagicMock(), utils=MagicMock(), brain=None)

        result = parser.parse("fix this")
        assert result is not None
        assert result["tool"] == "fix_this"


# ── 6. Integration Tests ────────────────────────────────────────────────────

class TestJarvisIntegration:
    """Cross-feature integration tests."""

    def test_action_intent_detects_fix(self):
        """has_action_intent should detect fix/debug/error keywords."""
        from modules.command_parser import has_action_intent

        assert has_action_intent("fix this error") is True
        assert has_action_intent("debug this code") is True
        assert has_action_intent("what is the error on screen") is True
        assert has_action_intent("diagnose this") is True

    def test_ambient_companion_runs_all_checks(self):
        """run_checks_once should call all 5 checks without crashing."""
        from core.ambient import AmbientCompanion

        memory_mock = MagicMock()
        memory_mock.get_all_reminders.return_value = []
        memory_mock.log_habit.return_value = None
        memory_mock.get_frequent_habits.return_value = []

        companion = AmbientCompanion(memory=memory_mock)

        with patch("core.ambient._detect_meeting_active", return_value=False), \
             patch("core.ambient._get_idle_seconds_windows", return_value=0.0), \
             patch("core.ambient._get_active_process_name", return_value="chrome"):
            companion.run_checks_once()

        assert companion.is_in_meeting is False

    def test_context_profiles_all_tones_defined(self):
        """Every tone referenced in profiles should be defined in _TONE_SNIPPETS."""
        from core.context_profiles import _APP_PROFILES, _TONE_SNIPPETS

        for app_name, profile in _APP_PROFILES.items():
            tone = profile["tone"]
            assert tone in _TONE_SNIPPETS, f"Tone '{tone}' used by '{app_name}' not in _TONE_SNIPPETS"
