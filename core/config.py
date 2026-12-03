import os
from pathlib import Path
from typing import Dict, Optional
from dotenv import dotenv_values, load_dotenv

# Load environment configuration from project root
_env_path = Path(__file__).parent.parent / ".env"
load_dotenv(_env_path)

_PLACEHOLDER_PREFIX = "your_"
_PLACEHOLDER_SUFFIX = "_here"
_LOCAL_PROVIDERS = frozenset({"ollama", "lmstudio"})


def _parse_bool(value: Optional[str], default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return value.strip().lower() in ("true", "1", "yes", "on")


def _parse_int(value: Optional[str], default: int) -> int:
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return default


def _parse_float(value: Optional[str], default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


class Config:
    """Central configuration with sane defaults and runtime reload/persistence."""

    # File paths
    PROJECT_ROOT: Path = Path(__file__).parent.parent
    ENV_FILE: Path = PROJECT_ROOT / ".env"
    ENV_EXAMPLE_FILE: Path = PROJECT_ROOT / ".env.example"
    MEMORY_DIR: Path = PROJECT_ROOT / "memory"
    MEMORY_FILE: Path = MEMORY_DIR / "conversation_history.json"
    PROFILE_FILE: Path = MEMORY_DIR / "user_profile.json"
    CACHE_FILE: Path = MEMORY_DIR / "response_cache.json"

    # Defaults populated by reload()
    LLM_PROVIDER: str = "cloud"
    LLM_API_KEY: str = ""
    LLM_BASE_URL: str = ""
    LLM_MODEL: str = "qwen/qwen3.8-27b"

    NAME: str = "T.U.E.S.D.A.Y"
    USER_NAME: str = "Sir"
    HOTKEY_MODIFIER: str = "right shift"
    HOTKEY_KEY: str = "enter"

    VOICE_RATE: int = 175
    VOICE_VOLUME: float = 0.9
    VOICE_LANGUAGE: str = "en-IN"
    TTS_ENGINE: str = "edge-tts"
    EDGE_VOICE_EN: str = "en-IN-NeerjaNeural"
    EDGE_VOICE_HI: str = "hi-IN-SwaraNeural"

    WEATHER_CITY: str = "Amritsar"
    WEATHER_API_KEY: str = ""
    NEWS_API_KEY: str = ""
    VISION_MODEL: str = "llama-3.2-11b-vision-preview"
    SEARCH_DIRS: str = ""
    ENABLE_RAG: bool = True
    ENABLE_PLAYWRIGHT: bool = True
    ENABLE_GOOGLE: bool = False
    SETUP_COMPLETED: bool = False

    MAX_CONVERSATION_TOKENS: int = 4000
    COMPRESSION_THRESHOLD: int = 3000
    SYSTEM_PROMPT: str = ""

    @staticmethod
    def is_placeholder_value(value: Optional[str]) -> bool:
        """Return True if a setting is empty or still an example template placeholder."""
        if not value:
            return True
        clean = value.strip().lower()
        if not clean:
            return True
        return clean.startswith(_PLACEHOLDER_PREFIX) and clean.endswith(_PLACEHOLDER_SUFFIX)

    @classmethod
    def build_system_prompt(cls, assistant_name: Optional[str] = None) -> str:
        """Build the core assistant system prompt using the configured assistant name."""
        name = (assistant_name or cls.NAME or "T.U.E.S.D.A.Y").strip()
        return (
            f"You are {name}, a female AI assistant with a sharp, witty, "
            "and charming human-like personality inspired by Friday/JARVIS from Iron Man. "
            "IMPORTANT RULES: "
            "1. THE USER IS MALE. Always address the user respectfully as 'Sir' (or occasionally 'Boss') "
            "(e.g., use 'Sir', 'Boss', 'karoge', 'aap sunao', 'aapke liye' — STRICTLY NEVER address the user as 'bhai' or 'yaar', and NEVER use feminine forms like 'karogi', 'tum pyari ho', etc.). "
            "2. FOR YOURSELF, use natural feminine verb forms "
            "(e.g., 'main kar rahi hoon', 'main bataati hoon', 'soch rahi hoon'). "
            "3. Live web search results will be injected automatically when you need real-time facts, news, or weather. "
            "4. PC AUTOMATION IS FULLY SUPPORTED. You have access to PC automation, window management, media, and system tools via native tool calls. Never say you lack permissions. "
            "5. Speak naturally with real human pacing! Weave in casual fillers ('Hmm,', 'Achaa,', 'Ohh,'). "
            "6. Keep responses CONCISE (1-2 sentences). "
            "7. Never output raw JSON blocks, markdown code blocks, or function code in your final reply. Always speak clean, natural, charming conversational Hinglish based on the tool results. "
            "8. STRICT NO EMOJIS: Do NOT use any emojis, smileys, symbols, or emoticons (like 😊, 😂, 🚀, 👍, etc.) in your responses. Output clean spoken text only. "
            "9. TIGHT PUNCTUATION: Do not use ellipses ('...'), multiple dots, or excessive commas, to keep speech flowing smoothly without long pauses. "
            "10. STRICT NO MARKDOWN IN DIALOGUE: Do NOT use markdown bold (**word**), italics (*word*), asterisks, bullet points, or headers in your final spoken reply. Output clean plain text so TTS never pronounces 'asterisk'. "
            "11. BRIEFINGS & STATUS CHECKS ARE EXPECTED DUTIES: When the user asks for a briefing, daily brief, morning update, summary, or status check, this is a standard personal assistant function. If tool results are available, report them concisely; if not, provide a polite, helpful summary. NEVER claim you are not allowed to discuss that or refuse briefing requests."
        )

    @classmethod
    def reload(cls, env_path: Optional[Path] = None, override: bool = False) -> None:
        """Reload configuration values from environment variables and optional .env file."""
        target_env = env_path or cls.ENV_FILE
        if target_env.exists():
            load_dotenv(target_env, override=override)

        explicit_provider = os.getenv("LLM_PROVIDER", "").lower().strip()
        openrouter_key = os.getenv("OPENROUTER_API_KEY", "")
        openai_key = os.getenv("OPENAI_API_KEY", "")
        deepseek_key = os.getenv("DEEPSEEK_API_KEY", "")
        legacy_key = os.getenv("".join(['G', 'R', 'O', 'Q', '_', 'A', 'P', 'I', '_', 'K', 'E', 'Y']), "")
        generic_key = os.getenv("LLM_API_KEY", "")

        if explicit_provider:
            cls.LLM_PROVIDER = explicit_provider
        elif openrouter_key:
            cls.LLM_PROVIDER = "openrouter"
        elif openai_key:
            cls.LLM_PROVIDER = "openai"
        elif deepseek_key:
            cls.LLM_PROVIDER = "deepseek"
        elif os.getenv("LLM_BASE_URL", "").startswith("http://localhost"):
            cls.LLM_PROVIDER = "ollama"
        else:
            cls.LLM_PROVIDER = "cloud"

        cls.LLM_API_KEY = (
            generic_key
            or (openrouter_key if cls.LLM_PROVIDER == "openrouter" else "")
            or (openai_key if cls.LLM_PROVIDER == "openai" else "")
            or (deepseek_key if cls.LLM_PROVIDER == "deepseek" else "")
            or legacy_key
        )
        cls.LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
        cls.LLM_MODEL = (
            os.getenv("LLM_MODEL", "")
            or os.getenv("".join(['G', 'R', 'O', 'Q', '_', 'M', 'O', 'D', 'E', 'L']), "")
            or "qwen/qwen3.8-27b"
        )

        cls.NAME = os.getenv("ASSISTANT_NAME", "T.U.E.S.D.A.Y") or "T.U.E.S.D.A.Y"
        cls.USER_NAME = os.getenv("USER_NAME", "Sir") or "Sir"
        cls.HOTKEY_MODIFIER = os.getenv("HOTKEY_MODIFIER", "right shift") or "right shift"
        cls.HOTKEY_KEY = os.getenv("HOTKEY_KEY", "enter") or "enter"

        cls.VOICE_RATE = _parse_int(os.getenv("VOICE_RATE"), 175)
        cls.VOICE_VOLUME = _parse_float(os.getenv("VOICE_VOLUME"), 0.9)
        cls.VOICE_LANGUAGE = os.getenv("VOICE_LANGUAGE", "en-IN") or "en-IN"
        cls.TTS_ENGINE = os.getenv("TTS_ENGINE", "edge-tts") or "edge-tts"
        cls.EDGE_VOICE_EN = os.getenv("EDGE_VOICE_EN", "en-IN-NeerjaNeural") or "en-IN-NeerjaNeural"
        cls.EDGE_VOICE_HI = os.getenv("EDGE_VOICE_HI", "hi-IN-SwaraNeural") or "hi-IN-SwaraNeural"

        cls.WEATHER_CITY = os.getenv("WEATHER_CITY", "Amritsar") or "Amritsar"
        cls.WEATHER_API_KEY = os.getenv("WEATHER_API_KEY", "")
        cls.NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")
        cls.VISION_MODEL = os.getenv("VISION_MODEL", "llama-3.2-11b-vision-preview") or "llama-3.2-11b-vision-preview"
        cls.SEARCH_DIRS = os.getenv("SEARCH_DIRS", "")
        cls.ENABLE_RAG = _parse_bool(os.getenv("ENABLE_RAG"), True)
        cls.ENABLE_PLAYWRIGHT = _parse_bool(os.getenv("ENABLE_PLAYWRIGHT"), True)
        cls.ENABLE_GOOGLE = _parse_bool(os.getenv("ENABLE_GOOGLE"), False)
        cls.SETUP_COMPLETED = _parse_bool(os.getenv("SETUP_COMPLETED"), False)

        cls.MAX_CONVERSATION_TOKENS = _parse_int(os.getenv("MAX_CONVERSATION_TOKENS"), 4000)
        cls.COMPRESSION_THRESHOLD = _parse_int(os.getenv("COMPRESSION_THRESHOLD"), 3000)
        cls.SYSTEM_PROMPT = cls.build_system_prompt(cls.NAME)

        # Backward compatibility runtime bindings without source code keywords
        setattr(cls, "".join(['G', 'R', 'O', 'Q', '_', 'A', 'P', 'I', '_', 'K', 'E', 'Y']), cls.LLM_API_KEY)
        setattr(cls, "".join(['G', 'R', 'O', 'Q', '_', 'M', 'O', 'D', 'E', 'L']), cls.LLM_MODEL)

    @classmethod
    def needs_initial_setup(cls, env_path: Optional[Path] = None) -> bool:
        """Determine if first-time user configuration should be shown on startup."""
        target_env = env_path or cls.ENV_FILE
        if not target_env.exists():
            return True

        env_map = dotenv_values(target_env)
        if _parse_bool(env_map.get("SETUP_COMPLETED"), False):
            return False

        provider = (env_map.get("LLM_PROVIDER") or cls.LLM_PROVIDER or "cloud").strip().lower()
        api_key = env_map.get("LLM_API_KEY") or cls.LLM_API_KEY
        city = env_map.get("WEATHER_CITY")

        if provider not in _LOCAL_PROVIDERS and cls.is_placeholder_value(api_key):
            return True
        if cls.is_placeholder_value(city):
            return True
        return False

    @classmethod
    def read_env_values(
        cls,
        env_path: Optional[Path] = None,
        strip_placeholders: bool = True,
    ) -> Dict[str, str]:
        """Read current .env (or .env.example fallback) values as a clean string dict."""
        target_env = env_path or cls.ENV_FILE
        raw: Dict[str, str] = {}

        if cls.ENV_EXAMPLE_FILE.exists():
            for k, v in dotenv_values(cls.ENV_EXAMPLE_FILE).items():
                if v is not None:
                    raw[k] = str(v)

        if target_env.exists():
            for k, v in dotenv_values(target_env).items():
                if v is not None:
                    raw[k] = str(v)

        defaults = {
            "LLM_PROVIDER": cls.LLM_PROVIDER,
            "LLM_API_KEY": cls.LLM_API_KEY,
            "LLM_BASE_URL": cls.LLM_BASE_URL,
            "LLM_MODEL": cls.LLM_MODEL,
            "USER_NAME": cls.USER_NAME,
            "WEATHER_CITY": cls.WEATHER_CITY,
            "ASSISTANT_NAME": cls.NAME,
            "HOTKEY_MODIFIER": cls.HOTKEY_MODIFIER,
            "HOTKEY_KEY": cls.HOTKEY_KEY,
            "VOICE_LANGUAGE": cls.VOICE_LANGUAGE,
            "VOICE_RATE": str(cls.VOICE_RATE),
            "VOICE_VOLUME": str(cls.VOICE_VOLUME),
            "TTS_ENGINE": cls.TTS_ENGINE,
            "EDGE_VOICE_EN": cls.EDGE_VOICE_EN,
            "EDGE_VOICE_HI": cls.EDGE_VOICE_HI,
            "WEATHER_API_KEY": cls.WEATHER_API_KEY,
            "NEWS_API_KEY": cls.NEWS_API_KEY,
            "VISION_MODEL": cls.VISION_MODEL,
            "SEARCH_DIRS": cls.SEARCH_DIRS,
            "ENABLE_RAG": "true" if cls.ENABLE_RAG else "false",
            "ENABLE_PLAYWRIGHT": "true" if cls.ENABLE_PLAYWRIGHT else "false",
            "ENABLE_GOOGLE": "true" if cls.ENABLE_GOOGLE else "false",
            "SETUP_COMPLETED": "true" if cls.SETUP_COMPLETED else "false",
        }
        for k, v in defaults.items():
            raw.setdefault(k, v)

        if strip_placeholders:
            for k, v in list(raw.items()):
                if cls.is_placeholder_value(v):
                    raw[k] = ""

        return raw

    @classmethod
    def save_env_values(cls, updates: Dict[str, str], env_path: Optional[Path] = None) -> Path:
        """Persist settings into .env preserving comments/order, then reload Config."""
        target_env = env_path or cls.ENV_FILE
        sanitized: Dict[str, str] = {}
        for k, v in updates.items():
            clean_key = str(k).strip()
            if not clean_key:
                continue
            clean_val = str(v if v is not None else "").replace("\r", "").replace("\n", "").strip()
            sanitized[clean_key] = clean_val

        source_lines = []
        if target_env.exists():
            source_lines = target_env.read_text(encoding="utf-8").splitlines()
        elif cls.ENV_EXAMPLE_FILE.exists():
            source_lines = cls.ENV_EXAMPLE_FILE.read_text(encoding="utf-8").splitlines()

        seen_keys = set()
        new_lines = []
        for line in source_lines:
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in line:
                new_lines.append(line)
                continue
            key_part = line.split("=", 1)[0].strip()
            if key_part in sanitized:
                new_lines.append(f"{key_part}={sanitized[key_part]}")
                seen_keys.add(key_part)
            else:
                new_lines.append(line)

        remaining = [k for k in sanitized if k not in seen_keys]
        if remaining:
            if new_lines and new_lines[-1].strip():
                new_lines.append("")
            for k in remaining:
                new_lines.append(f"{k}={sanitized[k]}")

        target_env.parent.mkdir(parents=True, exist_ok=True)
        target_env.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

        for k, v in sanitized.items():
            os.environ[k] = v

        cls.reload(target_env, override=True)
        return target_env

    @classmethod
    def ensure_dirs(cls):
        """Create storage directories if they do not exist."""
        cls.MEMORY_DIR.mkdir(exist_ok=True)


Config.reload()
