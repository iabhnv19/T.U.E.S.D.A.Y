import json
import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from core.config import Config
from core.llm import UniversalLLMClient, DEFAULT_FALLBACK_MODELS
from core.memory import MemoryStore
from core.tools import (
    ConfirmationManager,
    discover_and_register_tools,
    execute_tool,
    get_tool_schemas,
)
from modules.web_search import perform_live_web_search
from core.context_profiles import get_context_prompt_injection, get_foreground_app


# ── Pre-compiled regex patterns for text cleaning (shared across all cleaners) ──
_RE_CODE_BLOCK = re.compile(r"```(?:json)?\s*[\s\S]*?```")
_RE_ACTION_JSON = re.compile(r'\{[^{}]*"action"[^{}]*\}')
_RE_BOLD = re.compile(r"\*\*([^*]+)\*\*")
_RE_ITALIC = re.compile(r"\*([^*]+)\*")
_RE_DBOLD = re.compile(r"__([^_]+)__")
_RE_DITALIC = re.compile(r"_([^_]+)_")
_RE_INLINE_CODE = re.compile(r"`([^`]+)`")
_RE_STRIKE = re.compile(r"~~([^~]+)~~")
_RE_STRAY_MD = re.compile(r"[*_~#`>]")
_RE_TUESDAY_DOTS = re.compile(r"\bT\.?U\.?E\.?S\.?D\.?A\.?Y\.?\b", re.IGNORECASE)
_RE_EMOJI_SUPP = re.compile(r'[\U00010000-\U0010ffff]')
_RE_EMOJI_MISC = re.compile(r'[\u2600-\u27BF]')
_RE_EMOJI_SURR = re.compile(r'[\uD83C-\uDBFF\uDC00-\uDFFF]')
_RE_MULTI_DOT = re.compile(r'\.{2,}')
_RE_MULTI_DASH = re.compile(r'--+')
_RE_MULTI_COMMA = re.compile(r'[,;]{2,}')


def _clean_text_for_speech(text: str) -> str:
    """Shared fast text cleaner used by SentenceChunker, AIBrain, and VoiceEngine."""
    if not text:
        return ""
    c = text
    c = _RE_CODE_BLOCK.sub("", c)
    c = _RE_ACTION_JSON.sub("", c)
    c = c.replace("```json", "").replace("```", "")
    c = _RE_BOLD.sub(r"\1", c)
    c = _RE_ITALIC.sub(r"\1", c)
    c = _RE_DBOLD.sub(r"\1", c)
    c = _RE_DITALIC.sub(r"\1", c)
    c = _RE_INLINE_CODE.sub(r"\1", c)
    c = _RE_STRIKE.sub(r"\1", c)
    c = _RE_STRAY_MD.sub("", c)
    c = _RE_TUESDAY_DOTS.sub("Tuesday", c)
    c = _RE_EMOJI_SUPP.sub("", c)
    c = _RE_EMOJI_MISC.sub("", c)
    c = _RE_EMOJI_SURR.sub("", c)
    c = _RE_MULTI_DOT.sub(".", c)
    c = _RE_MULTI_DASH.sub("-", c)
    c = _RE_MULTI_COMMA.sub(",", c)
    return c.strip()


class SentenceChunker:
    """Buffers streaming text and yields clean, complete sentence clauses for real-time TTS."""

    def __init__(self):
        self.buffer = ""
        # Delimiters: split ONLY on complete sentence boundaries (. ! ? \n)
        # Never split on commas or semicolons to avoid unnatural audio loading pauses
        self.delimiters = re.compile(r'([.!?\n]+(?:\s+|$))')

    def add_token(self, token: str) -> List[str]:
        self.buffer += token
        chunks = []
        while True:
            match = self.delimiters.search(self.buffer)
            if not match:
                # If a single sentence without punctuation is extremely long (>120 chars), break at last space
                if len(self.buffer) > 120 and " " in self.buffer:
                    last_space = self.buffer.rfind(" ")
                    chunk = self.buffer[:last_space].strip()
                    self.buffer = self.buffer[last_space:].strip()
                    clean = self._clean(chunk)
                    if clean:
                        chunks.append(clean)
                break

            pos = match.end()
            chunk = self.buffer[:pos].strip()
            self.buffer = self.buffer[pos:]
            clean = self._clean(chunk)
            if clean:
                chunks.append(clean)
        return chunks

    def flush(self) -> List[str]:
        rem = self._clean(self.buffer.strip())
        self.buffer = ""
        return [rem] if rem else []

    @staticmethod
    def _clean(text: str) -> str:
        return _clean_text_for_speech(text)


class AIBrain:
    """Universal AI Brain supporting any LLM provider (OpenAI, OpenRouter, DeepSeek, Ollama, LM Studio, Cloud)."""

    def __init__(self):
        self.api_key = Config.LLM_API_KEY
        self.client = UniversalLLMClient(
            provider=Config.LLM_PROVIDER,
            api_key=Config.LLM_API_KEY,
            base_url=Config.LLM_BASE_URL,
            default_model=Config.LLM_MODEL,
        )

        self.memory = MemoryStore()
        from core.mood import MoodEngine
        self.mood_engine = MoodEngine(self.memory)
        from core.planner import ReActPlanner
        self.planner = ReActPlanner(client=self.client, brain=self, memory=self.memory)
        from core.agents import AgentSwarm
        self.swarm = AgentSwarm(client=self.client, brain=self, memory=self.memory)
        self.available_models: List[str] = list(self.client.fallback_models)
        self.current_model_index: int = 0
        self.turn_count: int = 0

        # Load recent turns from SQLite into working memory
        self.conversation: List[Dict[str, Any]] = self.memory.get_recent_turns(limit=10)

        # Initialize tools registry, load plugins, and refresh models
        discover_and_register_tools()
        self._load_user_plugins()
        self._refresh_available_models()

        # Pre-cache tool schemas so they aren't rebuilt on every request
        self._cached_tool_schemas: Optional[List[Dict[str, Any]]] = None
        self._tools_dirty: bool = True

        # Pre-compile regex patterns used in hot paths
        self._re_remember = re.compile(
            r"(?:please\s+)?(?:remember\s+(?:that\s+)?|yaad\s+rakhna\s+(?:ki\s+)?)\s*(.+)",
            re.IGNORECASE,
        )
        self._re_forget = re.compile(
            r"(?:please\s+)?(?:forget\s+(?:that\s+)?|bhool\s+jao\s+(?:ki\s+)?)\s*(.+)",
            re.IGNORECASE,
        )
        self._recall_phrases = frozenset([
            "what do you know about me", "who am i", "mera naam kya hai",
            "mere baare mein kya janti ho", "kya yaad hai mere baare mein", "what do you remember"
        ])
        self._past_triggers = frozenset([
            "what did i say", "what did we talk", "earlier you said", "pichli baar",
            "humne kya baat ki thi", "maine pehle kya bola", "did i mention"
        ])
        self._search_triggers = frozenset([
            "release date", "release", "kab aayegi", "kab release", "earnings", "box office",
            "who is", "what is the score", "latest", "price", "trailer",
            "avengers", "doomsday", "movie", "film",
            "news", "khabar", "samachar", "breaking", "headline", "taza", "tapti", "tadapti",
            "score", "match", "ipl", "result", "kitne ka", "cost"
        ])
        self._re_search_prefix = re.compile(
            r"^(?:bhai|yaar|tuesday|please|aur|mujhe batao|check kar|kuch|mere ko|batao|give me|tell me)\s+",
            re.IGNORECASE,
        )
        self._mood_triggers = frozenset([
            "how was my mood", "my mood this week", "mood history", "mood summary",
            "mera mood kaisa tha", "mera mood kaisa raha", "mood kaisa hai mera", "track my mood",
            "what was my mood", "mood analysis"
        ])

    def _load_user_plugins(self):
        """Auto-load custom @tool plugins from the plugins/ directory."""
        try:
            from core.plugin_loader import ensure_plugins_dir, load_plugins
            ensure_plugins_dir()
            loaded = load_plugins()
            if loaded:
                self._tools_dirty = True  # Force schema rebuild to include new tools
                print(f"  [Plugin] {len(loaded)} plugin(s) loaded successfully.")
        except Exception as e:
            print(f"  [Plugin] Plugin loader error: {e}")

    def _refresh_available_models(self):
        """Discover active chat models from the AI provider and arrange fallback chain."""
        if not self.client:
            return

        try:
            models_resp = self.client.models.list()
            active_ids = []

            # Filter out non-chat models
            ignore_keywords = [
                "whisper", "guard", "vision", "embed", "safeguard",
                "canopylabs", "orpheus", "allam"
            ]

            for m in models_resp.data:
                mid = m.id.lower()
                if any(x in mid for x in ignore_keywords):
                    continue
                active_ids.append(m.id)

            if active_ids:
                sorted_models = []
                preferred_default = self.client.default_model or Config.LLM_MODEL
                if preferred_default in active_ids:
                    sorted_models.append(preferred_default)

                for preferred in self.client.fallback_models:
                    if preferred in active_ids and preferred not in sorted_models:
                        sorted_models.append(preferred)

                for mid in active_ids:
                    if mid not in sorted_models:
                        sorted_models.append(mid)

                self.available_models = sorted_models
                self.current_model_index = 0
        except Exception:
            self.available_models = list(self.client.fallback_models)

    @property
    def current_model(self) -> str:
        if 0 <= self.current_model_index < len(self.available_models):
            return self.available_models[self.current_model_index]
        return self.client.default_model or Config.LLM_MODEL

    def _switch_to_next_model(self) -> Optional[str]:
        """Advance to next fallback model."""
        self.current_model_index += 1
        if self.current_model_index < len(self.available_models):
            next_model = self.available_models[self.current_model_index]
            print(f"[{Config.NAME}] Switching to fallback model: {next_model}")
            return next_model
        return None

    def _get_tool_schemas(self) -> Optional[List[Dict[str, Any]]]:
        """Return cached tool schemas, rebuilding only when dirty."""
        if self._tools_dirty or self._cached_tool_schemas is None:
            self._cached_tool_schemas = get_tool_schemas()
            self._tools_dirty = False
        return self._cached_tool_schemas

    def think(
        self,
        user_input: str,
        on_status: Optional[Callable[[str], None]] = None,
        on_sentence: Optional[Callable[[str], None]] = None,
        on_token: Optional[Callable[[str], None]] = None,
    ) -> str:
        """
        Agentic reasoning loop with persistent SQLite & ChromaDB memory:
        1. Checks safety confirmation gate
        2. Evaluates memory commands (remember, forget, recall)
        3. Semantic memory search and live web injection
        4. Multi-hop tool execution loop with Real-Time Streaming TTS
        5. Synthesizes clean Hinglish dialogue without JSON leaks
        6. Asynchronous durable-fact extraction
        """
        is_local = self.client.provider in ("ollama", "lmstudio")
        if not self.client.api_key and not is_local:
            msg = f"{self.client.provider.upper()} API key not configured. Please add LLM_API_KEY to your .env file."
            if on_sentence:
                on_sentence(msg)
            return msg

        user_lower = user_input.lower().strip()
        self.turn_count += 1

        # Track mood and sentiment asynchronously or locally in SQLite
        self.mood_engine.record_mood(user_input)

        def _send_fast_reply(text: str) -> str:
            if on_sentence:
                on_sentence(text)
            self._record_dialogue(user_input, text)
            return text

        # ── 1. Check Safety Confirmation Gate ─────────────────────────────
        pending = ConfirmationManager.get_pending()
        if pending:
            intent = ConfirmationManager.check_user_intent(user_input)
            if intent == "confirm":
                ConfirmationManager.clear()
                result = execute_tool(
                    pending["tool"],
                    pending.get("args", {}),
                    bypass_confirmation=True,
                )
                reply = f"Theek hai Sir, maine {pending['tool'].replace('_', ' ')} execute kar diya: {result}"
                return _send_fast_reply(reply)
            elif intent == "deny":
                ConfirmationManager.clear()
                reply = "Theek hai Sir, action cancel kar diya."
                return _send_fast_reply(reply)
            else:
                ConfirmationManager.clear()

        # ── 2. Explicit Memory Commands ───────────────────────────────────
        # Remember fact: "remember that ...", "yaad rakhna ki ..."
        remember_match = self._re_remember.search(user_input)
        if remember_match:
            fact = remember_match.group(1).strip()
            if fact:
                self.memory.save_fact(fact)
                reply = f"Theek hai, maine SQLite memory mein yaad rakh liya: {fact}."
                return _send_fast_reply(reply)

        # Forget fact: "forget that ...", "bhool jao ki ..."
        forget_match = self._re_forget.search(user_input)
        if forget_match:
            fact = forget_match.group(1).strip()
            if fact:
                res = self.memory.forget_fact(fact)
                reply = f"Theek hai, {res}"
                return _send_fast_reply(reply)

        # Recall profile / facts: "who am i", "what do you know about me", etc.
        if any(x in user_lower for x in self._recall_phrases):
            facts = self.memory.recall_facts()
            if facts:
                facts_text = "; ".join([f"{f['key']}: {f['value']}" for f in facts[:8]])
                reply = f"Mujhe aapke baare mein ye durable facts yaad hain Sir: {facts_text}."
            else:
                reply = "Abhi mere paas aapke baare mein koi specific facts save nahi hain, Sir."
            return _send_fast_reply(reply)

        # Mood history / analytics: "how was my mood this week", "mera mood kaisa tha", etc.
        if any(x in user_lower for x in self._mood_triggers):
            summary = self.mood_engine.get_mood_summary(days=7)
            reply = f"Sir, yahan aapka mood analysis hai: {summary}"
            return _send_fast_reply(reply)

        # ── 3. Semantic Memory Retrieval from Past Conversations ──────────
        memory_snippet = ""
        if any(pt in user_lower for pt in self._past_triggers):
            past_results = self.memory.search_memory(user_input, limit=2)
            if "Relevant past dialogue" in past_results or "Past dialogue" in past_results:
                memory_snippet = f"\n[RETRIEVED PAST CONVERSATION MEMORY]:\n{past_results}\n"

        # ── 4. Single-Turn Live Facts Injection ───────────────────────────
        web_context = ""
        if any(k in user_lower for k in self._search_triggers):
            clean_search_query = self._re_search_prefix.sub("", user_lower).strip()
            if clean_search_query:
                if on_status:
                    on_status(f"Searching web for '{clean_search_query[:30]}'...")
                print(f"[{Config.NAME}] Checking live web for: '{clean_search_query}'...")
                search_data = perform_live_web_search(clean_search_query)
                if search_data:
                    web_context = f"\n[LIVE FACTS]:\n{search_data[:1000]}\nUse these live facts to answer accurately."

        # ── 5. Specialist Multi-Agent Swarm for Deep Research / Comparison ─
        if hasattr(self, "swarm") and self.swarm and self.swarm.is_swarm_query(user_input):
            return self.swarm.run_swarm(
                user_input,
                on_status=on_status,
                on_sentence=on_sentence,
            )

        # ── 6. Autonomous ReAct Planner for Multi-Step Goals ──────────────
        if hasattr(self, "planner") and self.planner and self.planner.is_complex_goal(user_input):
            return self.planner.execute_goal(
                user_input,
                on_status=on_status,
                on_sentence=on_sentence,
            )

        return self._execute_standard_agent_turn(
            user_input=user_input,
            on_status=on_status,
            on_sentence=on_sentence,
            memory_snippet=memory_snippet,
            web_context=web_context,
        )

    def _execute_standard_agent_turn(
        self,
        user_input: str,
        on_status: Optional[Callable[[str], None]] = None,
        on_sentence: Optional[Callable[[str], None]] = None,
        memory_snippet: str = "",
        web_context: str = "",
    ) -> str:
        # Keep recent dialogue memory compact
        self.conversation.append({"role": "user", "content": user_input})
        if self._estimate_tokens() > Config.COMPRESSION_THRESHOLD:
            self._compress_history()

        timestamp = datetime.now().strftime("%A, %B %d, %Y at %I:%M %p")
        current_enriched = f"[{timestamp}] {user_input}{memory_snippet}{web_context}"

        profile_snippet = self.memory.get_profile_summary()
        mood_snippet = self.mood_engine.get_prompt_injection(user_input)
        app_context_snippet = get_context_prompt_injection()

        messages: List[Dict[str, Any]] = [
            {"role": "system", "content": Config.SYSTEM_PROMPT + profile_snippet + mood_snippet + app_context_snippet}
        ]
        messages.extend(self.conversation[-9:-1])
        messages.append({"role": "user", "content": current_enriched})

        # Dynamically attach tool schemas ONLY if action/tool intent is detected
        # Pure conversational chat skips tools completely to save rate limits & boost speed
        from modules.command_parser import has_action_intent
        needs_tools = has_action_intent(user_input) or bool(ConfirmationManager.get_pending())

        tools_schema = self._get_tool_schemas() if needs_tools else None
        max_hops = 6
        hop = 0
        final_reply = ""

        # ── 5. Agent Loop with AI Tool Calling & Streaming Output ─────────
        while hop < max_hops:
            hop += 1
            response = self._call_llm_with_fallback(messages, tools=tools_schema)
            if not response:
                final_reply = "Mujhe samajh nahi aaya ya connection issue ho gaya tha, Sir. Ek baar fir se bolna?"
                if on_sentence:
                    on_sentence(final_reply)
                break

            choice = response.choices[0]
            message = choice.message
            tool_calls = getattr(message, "tool_calls", None)

            if not tool_calls:
                raw_text = message.content or ""
                final_reply = self.clean_response(raw_text)
                if on_sentence and final_reply:
                    chunker = SentenceChunker()
                    chunks = chunker.add_token(final_reply) + chunker.flush()
                    for ch in chunks:
                        on_sentence(ch)
                break

            # Append assistant's tool-call request to messages
            assistant_turn = {
                "role": "assistant",
                "content": message.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in tool_calls
                ],
            }
            messages.append(assistant_turn)

            # Execute every tool call returned by the model
            for tc in tool_calls:
                func_name = tc.function.name
                try:
                    args = json.loads(tc.function.arguments) if tc.function.arguments else {}
                except json.JSONDecodeError:
                    args = {}

                readable_action = f"{func_name}({', '.join(f'{k}={v}' for k, v in args.items())})"
                print(f"[{Config.NAME}] ⚙️ Tool call: {readable_action}")
                if on_status:
                    on_status(f"Running {func_name}...")

                tool_result = execute_tool(func_name, args, context={"source": "agent_loop"})

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "name": func_name,
                    "content": str(tool_result),
                })

        if not final_reply:
            final_reply = "Maine sab execute kar diya hai boss."
            if on_sentence:
                on_sentence(final_reply)

        # Save to SQLite and ChromaDB
        self._record_dialogue(user_input, final_reply)

        # Trigger background fact extraction every 5 turns
        if self.turn_count % 5 == 0 and self.client:
            recent_turns = self.memory.get_recent_turns(limit=6)
            self.memory.auto_extract_facts_async(self.client, self.current_model, recent_turns)

        return final_reply

    def _call_llm_with_fallback(
        self,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
    ) -> Optional[Any]:
        """Execute chat completion with automatic model fallback on rate limits or errors."""
        attempts = 0
        max_attempts = max(1, len(self.available_models))

        while attempts < max_attempts:
            active_model = self.current_model
            try:
                response = self.client.create_chat_completion(
                    messages=messages,
                    model=active_model,
                    tools=tools,
                    temperature=0.7,
                    max_tokens=500,
                )
                if response:
                    return response
                attempts += 1
                if not self._switch_to_next_model():
                    break
            except Exception as e:
                attempts += 1
                if not self._switch_to_next_model():
                    break

        return None

    def _record_dialogue(self, user_text: str, reply_text: str):
        """Persist turn to SQLite database and ChromaDB vector index.
        Note: conversation list is managed inside think() to avoid double-append."""
        self.memory.add_turn("user", user_text)
        self.memory.add_turn("assistant", reply_text)
        self.conversation.append({"role": "assistant", "content": reply_text})

    def clean_response(self, response: str) -> str:
        """Strip raw action code blocks, JSON markdown, asterisks, and emojis so TTS speaks clean dialogue."""
        return _clean_text_for_speech(response)

    def extract_action(self, response: str) -> Optional[dict]:
        """Legacy helper for backward-compatibility if needed."""
        try:
            if "{" in response and "}" in response:
                first_brace = response.find("{")
                last_brace = response.rfind("}")
                json_str = response[first_brace:last_brace + 1]
                action = json.loads(json_str)
                if "action" in action:
                    return action
        except (json.JSONDecodeError, ValueError):
            pass
        return None

    def reload_client(self):
        """Re-initialize the LLM client and model list after runtime config changes."""
        self.api_key = Config.LLM_API_KEY
        self.client = UniversalLLMClient(
            provider=Config.LLM_PROVIDER,
            api_key=Config.LLM_API_KEY,
            base_url=Config.LLM_BASE_URL,
            default_model=Config.LLM_MODEL,
        )
        if hasattr(self, "planner") and self.planner:
            self.planner.client = self.client
        if hasattr(self, "swarm") and self.swarm:
            self.swarm.client = self.client
        self.available_models = list(self.client.fallback_models)
        self.current_model_index = 0
        self._refresh_available_models()

    def reset_conversation(self):
        """Reset active conversation context."""
        self.conversation = []

    def _estimate_tokens(self) -> int:
        total_chars = sum(len(msg.get("content", "")) for msg in self.conversation)
        return total_chars // 4

    def _compress_history(self):
        """Summarize older messages to keep memory fast and within context budget."""
        if len(self.conversation) <= 6:
            return
        old_messages = self.conversation[:-4]
        recent_messages = self.conversation[-4:]

        summary_parts = []
        for msg in old_messages:
            role = "User" if msg.get("role") == "user" else Config.NAME
            content = str(msg.get("content", ""))[:100]
            summary_parts.append(f"{role}: {content}")

        summary = "Previous context: " + " | ".join(summary_parts)
        self.conversation = [{"role": "system", "content": summary}] + recent_messages
