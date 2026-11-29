"""
core/context_profiles.py
App-Aware Context Profiles for T.U.E.S.D.A.Y.

Detects the foreground application and returns a context profile that:
- Injects app-specific system prompt snippets for JARVIS-like awareness
- Suggests relevant tool names so the brain can prioritize them
- Adapts personality tone (e.g., more focused in VS Code, more casual in Spotify)
"""

import ctypes
from typing import Dict, List, Optional, Tuple

import psutil


# ── Profile Definitions ─────────────────────────────────────────────────────

_APP_PROFILES: Dict[str, Dict] = {
    # Developer tools
    "code": {
        "label": "VS Code",
        "prompt": (
            "The user is currently in Visual Studio Code (coding environment). "
            "Prioritize code-related help: debugging, explaining errors, file navigation, "
            "terminal commands, git operations. Be concise and technical."
        ),
        "tools": ["fix_this", "read_file_content", "search_files", "type_into_field", "smart_context_action"],
        "tone": "focused_technical",
    },
    "devenv": {
        "label": "Visual Studio",
        "prompt": (
            "The user is in Visual Studio IDE. Help with C#/.NET debugging, build errors, "
            "NuGet packages, solution navigation. Be precise and technical."
        ),
        "tools": ["fix_this", "read_file_content", "search_files"],
        "tone": "focused_technical",
    },
    "windowsterminal": {
        "label": "Terminal",
        "prompt": (
            "The user is in a terminal/command line. Help with shell commands, "
            "script debugging, process management. Keep responses command-ready."
        ),
        "tools": ["fix_this", "get_diagnostics", "get_network_radar", "clean_ram"],
        "tone": "focused_technical",
    },
    "cmd": {
        "label": "CMD",
        "prompt": (
            "The user is in Command Prompt. Help with Windows commands, batch scripts, "
            "and system administration."
        ),
        "tools": ["fix_this", "get_diagnostics"],
        "tone": "focused_technical",
    },
    "powershell": {
        "label": "PowerShell",
        "prompt": (
            "The user is in PowerShell. Help with PowerShell cmdlets, scripts, "
            "and Windows system administration."
        ),
        "tools": ["fix_this", "get_diagnostics", "get_network_radar"],
        "tone": "focused_technical",
    },

    # Browsers
    "chrome": {
        "label": "Chrome",
        "prompt": (
            "The user is browsing in Chrome. Help with web content, article summarization, "
            "research, bookmarks, and tab management."
        ),
        "tools": ["smart_context_action", "browser_search", "save_browser_link", "read_screen_text"],
        "tone": "informative",
    },
    "msedge": {
        "label": "Edge",
        "prompt": (
            "The user is browsing in Microsoft Edge. Help with web content, "
            "article summarization, and research."
        ),
        "tools": ["smart_context_action", "browser_search", "save_browser_link"],
        "tone": "informative",
    },
    "firefox": {
        "label": "Firefox",
        "prompt": (
            "The user is browsing in Firefox. Help with web content, "
            "article summarization, and research."
        ),
        "tools": ["smart_context_action", "browser_search", "save_browser_link"],
        "tone": "informative",
    },

    # Productivity
    "winword": {
        "label": "Microsoft Word",
        "prompt": (
            "The user is in Microsoft Word. Help with document editing, formatting, "
            "writing assistance, grammar, and content generation."
        ),
        "tools": ["smart_context_action", "get_selected_text"],
        "tone": "professional",
    },
    "excel": {
        "label": "Excel",
        "prompt": (
            "The user is in Microsoft Excel. Help with formulas, data analysis, "
            "pivot tables, charts, and spreadsheet operations."
        ),
        "tools": ["smart_context_action", "calculate_math"],
        "tone": "professional",
    },
    "powerpnt": {
        "label": "PowerPoint",
        "prompt": (
            "The user is in PowerPoint. Help with slide design, presentation tips, "
            "content structuring, and visual layout."
        ),
        "tools": ["smart_context_action", "take_screenshot"],
        "tone": "professional",
    },

    # Media & Entertainment
    "spotify": {
        "label": "Spotify",
        "prompt": (
            "The user has Spotify open. Help with music playback, track info, "
            "playlist management, and music recommendations."
        ),
        "tools": ["media_play_pause", "media_next", "media_previous", "volume_up", "volume_down"],
        "tone": "casual_friendly",
    },
    "vlc": {
        "label": "VLC",
        "prompt": (
            "The user is using VLC media player. Help with media playback, "
            "subtitles, volume, and media controls."
        ),
        "tools": ["media_play_pause", "media_next", "media_previous", "volume_up", "volume_down"],
        "tone": "casual_friendly",
    },

    # Communication
    "discord": {
        "label": "Discord",
        "prompt": (
            "The user is on Discord. If in a voice call, they may be in a meeting. "
            "Help with messaging, server management, and call controls."
        ),
        "tools": ["volume_mute", "volume_up", "volume_down", "smart_context_action"],
        "tone": "casual_friendly",
    },
    "teams": {
        "label": "Microsoft Teams",
        "prompt": (
            "The user is in Microsoft Teams. They may be in a meeting or working. "
            "Help with scheduling, notes, and meeting management."
        ),
        "tools": ["volume_mute", "smart_context_action", "add_note", "add_reminder"],
        "tone": "professional",
    },

    # File management
    "explorer": {
        "label": "File Explorer",
        "prompt": (
            "The user is in File Explorer. Help with file organization, searching, "
            "compression, cleanup, and navigation."
        ),
        "tools": ["organize_desktop", "search_files", "zip_folder", "smart_context_action", "open_file"],
        "tone": "efficient",
    },
}

# Default profile when no specific app is detected
_DEFAULT_PROFILE = {
    "label": "Desktop",
    "prompt": "",
    "tools": [],
    "tone": "default",
}


# ── Tone Modifiers ───────────────────────────────────────────────────────────

_TONE_SNIPPETS = {
    "focused_technical": (
        " Respond concisely with technical precision. "
        "Skip pleasantries, get straight to the solution."
    ),
    "informative": (
        " Be informative and helpful, summarize web content clearly."
    ),
    "professional": (
        " Maintain a professional, structured tone. "
        "Offer clear suggestions without excessive casualness."
    ),
    "casual_friendly": (
        " Be relaxed and friendly, match the entertainment context."
    ),
    "efficient": (
        " Be direct and action-oriented, focus on getting tasks done quickly."
    ),
    "default": "",
}


def get_foreground_app() -> Optional[str]:
    """Return the lowercase process name (without .exe) of the foreground window."""
    try:
        hwnd = ctypes.windll.user32.GetForegroundWindow()
        if not hwnd:
            return None
        pid = ctypes.c_ulong()
        ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value:
            proc = psutil.Process(pid.value)
            name = proc.name().lower()
            if name.endswith(".exe"):
                name = name[:-4]
            # Skip system processes and T.U.E.S.D.A.Y itself
            if name in ("explorer", "searchhost", "shellexperiencehost",
                        "python", "pythonw", "cmd", "conhost",
                        "applicationframehost"):
                # For explorer, check if it's File Explorer (not shell)
                if name == "explorer":
                    length = ctypes.windll.user32.GetWindowTextLengthW(hwnd)
                    if length > 0:
                        buf = ctypes.create_unicode_buffer(length + 1)
                        ctypes.windll.user32.GetWindowTextW(hwnd, buf, length + 1)
                        title = buf.value
                        # File Explorer has a path-like title, shell does not
                        if title and title != "Program Manager":
                            return "explorer"
                return None
            return name
    except Exception:
        pass
    return None


def get_context_profile(app_name: Optional[str] = None) -> Dict:
    """Return the context profile for the given (or detected) foreground app."""
    if app_name is None:
        app_name = get_foreground_app()
    if not app_name:
        return _DEFAULT_PROFILE.copy()
    return _APP_PROFILES.get(app_name, _DEFAULT_PROFILE).copy()


def get_context_prompt_injection(app_name: Optional[str] = None) -> str:
    """Return a prompt snippet for the current app context, ready to inject into system prompt."""
    profile = get_context_profile(app_name)
    prompt = profile.get("prompt", "")
    if not prompt:
        return ""
    tone = _TONE_SNIPPETS.get(profile.get("tone", "default"), "")
    return f"\n[ACTIVE APP CONTEXT: {profile['label']}] {prompt}{tone}\n"


def get_priority_tools(app_name: Optional[str] = None) -> List[str]:
    """Return list of tool names that are most relevant to the current foreground app."""
    profile = get_context_profile(app_name)
    return profile.get("tools", [])
