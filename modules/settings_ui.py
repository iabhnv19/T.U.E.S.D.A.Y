"""
Compact, dark-themed Configuration & First-Run Setup UI for T.U.E.S.D.A.Y.
Puts API keys, model selection, user name, city, assistant name, voice,
hotkeys, and optional integrations in one easy place.
"""

from pathlib import Path
from typing import Callable, Dict, Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import Config
from core.llm import PROVIDER_PRESETS, UniversalLLMClient
from core.memory import MemoryStore

_LOCAL_PROVIDERS = ("ollama", "lmstudio")

_PROVIDER_OPTIONS = [
    ("cloud", "Cloud (Groq-compatible Fast Tier)"),
    ("openai", "OpenAI (GPT-4o / GPT-4o-mini)"),
    ("openrouter", "OpenRouter (Claude / Gemini / Llama)"),
    ("deepseek", "DeepSeek"),
    ("ollama", "Ollama (Local Offline)"),
    ("lmstudio", "LM Studio (Local Offline)"),
]

_LANGUAGE_OPTIONS = ["en-IN", "hi-IN", "en-US", "en-GB"]
_TTS_OPTIONS = ["auto", "edge-tts", "gtts", "pyttsx3"]

_DARK_STYLESHEET = """
QDialog {
    background-color: #090B10;
    color: #F5F6FA;
    font-family: 'Segoe UI';
    font-size: 13px;
}
QLabel {
    color: #E2E8F0;
}
QLabel#HeaderTitle {
    color: #FFFFFF;
    font-size: 18px;
    font-weight: 700;
}
QLabel#HeaderSubtitle {
    color: #94A3B8;
    font-size: 12px;
}
QLabel#CardTitle {
    color: #00E6FF;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.6px;
}
QLabel#HelperNote {
    color: #7C8BA1;
    font-size: 11px;
}
QFrame#Card {
    background-color: #111520;
    border: 1px solid #1E2638;
    border-radius: 10px;
}
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background: #111520;
    color: #94A3B8;
    border: 1px solid #1E2638;
    padding: 7px 16px;
    margin-right: 6px;
    border-radius: 8px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background: #162233;
    color: #00E6FF;
    border: 1px solid #00E6FF;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #0B0E17;
    color: #F5F6FA;
    border: 1px solid #263147;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 20px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border: 1px solid #00E6FF;
}
QLineEdit:disabled {
    background-color: #0D1018;
    color: #64748B;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox QAbstractItemView {
    background-color: #111520;
    color: #F5F6FA;
    selection-background-color: #1B2C42;
    selection-color: #00E6FF;
    border: 1px solid #263147;
}
QCheckBox {
    color: #E2E8F0;
    spacing: 8px;
}
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #334155;
    background: #0B0E17;
}
QCheckBox::indicator:checked {
    background: #00E6FF;
    border: 1px solid #00E6FF;
}
QPushButton {
    background-color: #161C2B;
    color: #E2E8F0;
    border: 1px solid #2A354D;
    border-radius: 7px;
    padding: 7px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1E273B;
    border-color: #3B4C6E;
}
QPushButton#PrimaryBtn {
    background-color: #00CBE6;
    color: #06090F;
    border: none;
    padding: 8px 18px;
    font-weight: 700;
}
QPushButton#PrimaryBtn:hover {
    background-color: #29ECFF;
}
QPushButton#TestBtn {
    background-color: #132230;
    color: #00E6FF;
    border: 1px solid #1E4960;
}
QPushButton#TestBtn:hover {
    background-color: #193145;
}
QScrollArea {
    border: none;
    background: transparent;
}
"""


class ConnectionTestWorker(QThread):
    """Background worker to test LLM API connectivity without freezing the dialog."""

    finished_signal = pyqtSignal(bool, str)

    def __init__(self, provider: str, api_key: str, base_url: str, model: str):
        super().__init__()
        self.provider = provider
        self.api_key = api_key
        self.base_url = base_url
        self.model = model

    def run(self):
        try:
            if self.provider not in _LOCAL_PROVIDERS and not self.api_key.strip():
                self.finished_signal.emit(False, "Enter an API key first.")
                return

            client = UniversalLLMClient(
                provider=self.provider,
                api_key=self.api_key.strip(),
                base_url=self.base_url.strip(),
                default_model=self.model.strip(),
            )
            models = client.list_models()
            if models:
                self.finished_signal.emit(True, f"Connected ({len(models)} models found)")
                return

            # Fallback lightweight completion check when /models is restricted
            resp = client.create_chat_completion(
                messages=[{"role": "user", "content": "Reply with OK."}],
                model=client.default_model,
                max_tokens=5,
                temperature=0.0,
            )
            if resp and resp.choices:
                self.finished_signal.emit(True, "Connected successfully")
            else:
                self.finished_signal.emit(False, "Could not reach endpoint or verify key.")
        except Exception as exc:
            self.finished_signal.emit(False, f"Connection error: {str(exc)[:60]}")


def load_current_settings(
    env_path: Optional[Path] = None,
    memory: Optional[MemoryStore] = None,
) -> Dict[str, str]:
    """Load current editable settings from .env and MemoryStore user profile."""
    values = Config.read_env_values(env_path=env_path, strip_placeholders=True)

    try:
        store = memory or MemoryStore()
        facts = store.recall_facts(category="personal")
        fact_map = {f["key"]: f["value"] for f in facts}

        if (not values.get("USER_NAME") or values.get("USER_NAME") == "Sir") and fact_map.get("name"):
            values["USER_NAME"] = fact_map["name"]

        if not values.get("WEATHER_CITY") and fact_map.get("location"):
            loc = fact_map["location"]
            prefix = "User lives in "
            values["WEATHER_CITY"] = loc[len(prefix):].strip() if loc.startswith(prefix) else loc
    except Exception:
        pass

    return values


def save_user_settings(
    values: Dict[str, str],
    env_path: Optional[Path] = None,
    memory: Optional[MemoryStore] = None,
) -> Path:
    """Persist settings to .env, reload Config, and sync Name/City to MemoryStore."""
    payload = dict(values)
    payload["SETUP_COMPLETED"] = "true"

    target = Config.save_env_values(payload, env_path=env_path)

    try:
        store = memory or MemoryStore()
        user_name = (payload.get("USER_NAME") or "").strip()
        if user_name:
            store.save_fact(user_name, key="name", category="personal")

        city = (payload.get("WEATHER_CITY") or "").strip()
        if city:
            store.save_fact(f"User lives in {city}", key="location", category="personal")
    except Exception:
        pass

    return target


def _make_card(title: str) -> tuple[QFrame, QFormLayout]:
    """Create a dark card container with an uppercase accent title and form layout."""
    card = QFrame()
    card.setObjectName("Card")
    outer = QVBoxLayout(card)
    outer.setContentsMargins(14, 12, 14, 12)
    outer.setSpacing(10)

    heading = QLabel(title.upper())
    heading.setObjectName("CardTitle")
    outer.addWidget(heading)

    form = QFormLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(9)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    outer.addLayout(form)
    return card, form


class ConfigDialog(QDialog):
    """Unified, beginner-friendly Configuration & First-Run Setup dialog."""

    def __init__(
        self,
        parent: Optional[QWidget] = None,
        is_first_run: bool = False,
        env_path: Optional[Path] = None,
        memory: Optional[MemoryStore] = None,
    ):
        super().__init__(parent)
        self.is_first_run = is_first_run
        self.env_path = env_path
        self.memory = memory
        self._test_worker: Optional[ConnectionTestWorker] = None
        self.saved = False

        self.setWindowTitle(
            f"{Config.NAME} — Quick Setup" if is_first_run else f"{Config.NAME} — Configuration"
        )
        self.setMinimumSize(540, 560)
        self.resize(560, 620)
        self.setStyleSheet(_DARK_STYLESHEET)

        self._build_ui()
        self._populate_values(load_current_settings(env_path=self.env_path, memory=self.memory))

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # Header
        title_text = (
            "Welcome! Let's Set Up Your Assistant"
            if self.is_first_run
            else "Assistant Configuration"
        )
        subtitle_text = (
            "Enter your name, city, and AI key in one place so everything works out of the box."
            if self.is_first_run
            else "Update your API, profile, voice, hotkeys, and optional integrations anytime."
        )
        header_title = QLabel(title_text)
        header_title.setObjectName("HeaderTitle")
        header_sub = QLabel(subtitle_text)
        header_sub.setObjectName("HeaderSubtitle")
        header_sub.setWordWrap(True)
        root.addWidget(header_title)
        root.addWidget(header_sub)

        # Tabs
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_essentials_tab(), "Quick Setup")
        self.tabs.addTab(self._build_extras_tab(), "Voice, Hotkeys & Extras")
        root.addWidget(self.tabs, 1)

        # Bottom action buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton("Skip for Now" if self.is_first_run else "Cancel")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton(
            "Save & Start Assistant" if self.is_first_run else "Save Settings"
        )
        self.save_btn.setObjectName("PrimaryBtn")
        self.save_btn.clicked.connect(self._on_save_clicked)
        btn_row.addWidget(self.save_btn)

        root.addLayout(btn_row)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(inner)
        return scroll

    def _build_essentials_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(2, 8, 6, 8)
        layout.setSpacing(12)

        # 1. Profile card
        profile_card, profile_form = _make_card("Your Profile")
        self.user_name_input = QLineEdit()
        self.user_name_input.setPlaceholderText("e.g. Aryan (how should the AI know you?)")
        profile_form.addRow("Your Name", self.user_name_input)

        self.city_input = QLineEdit()
        self.city_input.setPlaceholderText("e.g. Delhi, Mumbai, Amritsar (for weather & briefing)")
        profile_form.addRow("Your City", self.city_input)

        self.assistant_name_input = QLineEdit()
        self.assistant_name_input.setPlaceholderText("T.U.E.S.D.A.Y")
        profile_form.addRow("Assistant Name", self.assistant_name_input)
        layout.addWidget(profile_card)

        # 2. AI & API card
        ai_card, ai_form = _make_card("AI Provider & API")
        self.provider_combo = QComboBox()
        for key, label in _PROVIDER_OPTIONS:
            self.provider_combo.addItem(label, key)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        ai_form.addRow("AI Provider", self.provider_combo)

        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setPlaceholderText("Paste your API key here")
        key_row.addWidget(self.api_key_input, 1)

        self.toggle_key_btn = QPushButton("Show")
        self.toggle_key_btn.setFixedWidth(64)
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.toggle_key_btn)
        ai_form.addRow("API Key", key_row)

        self.api_key_hint = QLabel("")
        self.api_key_hint.setObjectName("HelperNote")
        self.api_key_hint.hide()
        ai_form.addRow("", self.api_key_hint)

        self.model_combo = QComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.NoInsert)
        ai_form.addRow("AI Model", self.model_combo)

        test_row = QHBoxLayout()
        test_row.setSpacing(10)
        self.test_conn_btn = QPushButton("Test Connection")
        self.test_conn_btn.setObjectName("TestBtn")
        self.test_conn_btn.clicked.connect(self._on_test_connection)
        test_row.addWidget(self.test_conn_btn)

        self.test_status_label = QLabel("")
        self.test_status_label.setObjectName("HelperNote")
        test_row.addWidget(self.test_status_label, 1)
        ai_form.addRow("", test_row)
        layout.addWidget(ai_card)

        # 3. Quick Voice & Language card
        voice_card, voice_form = _make_card("Language & Voice")
        self.language_combo = QComboBox()
        self.language_combo.setEditable(True)
        self.language_combo.addItems(_LANGUAGE_OPTIONS)
        voice_form.addRow("Speech Language", self.language_combo)

        self.tts_combo = QComboBox()
        self.tts_combo.addItems(_TTS_OPTIONS)
        voice_form.addRow("Voice Engine", self.tts_combo)
        layout.addWidget(voice_card)

        layout.addStretch(1)
        return self._wrap_scroll(page)

    def _build_extras_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(2, 8, 6, 8)
        layout.setSpacing(12)

        # 1. Hotkeys & Speech Tuning
        hk_card, hk_form = _make_card("Hotkeys & Speech Tuning")
        hk_row = QHBoxLayout()
        hk_row.setSpacing(8)
        self.hotkey_mod_input = QLineEdit()
        self.hotkey_mod_input.setPlaceholderText("right shift")
        self.hotkey_key_input = QLineEdit()
        self.hotkey_key_input.setPlaceholderText("enter")
        hk_row.addWidget(self.hotkey_mod_input, 1)
        hk_row.addWidget(QLabel("+"))
        hk_row.addWidget(self.hotkey_key_input, 1)
        hk_form.addRow("Wake Hotkey", hk_row)

        self.voice_rate_spin = QSpinBox()
        self.voice_rate_spin.setRange(80, 320)
        self.voice_rate_spin.setSingleStep(5)
        hk_form.addRow("Voice Speed", self.voice_rate_spin)

        self.voice_vol_spin = QDoubleSpinBox()
        self.voice_vol_spin.setRange(0.0, 1.0)
        self.voice_vol_spin.setSingleStep(0.05)
        self.voice_vol_spin.setDecimals(2)
        hk_form.addRow("Voice Volume", self.voice_vol_spin)

        self.edge_en_input = QLineEdit()
        self.edge_en_input.setPlaceholderText("en-IN-NeerjaNeural")
        hk_form.addRow("English Voice", self.edge_en_input)

        self.edge_hi_input = QLineEdit()
        self.edge_hi_input.setPlaceholderText("hi-IN-SwaraNeural")
        hk_form.addRow("Hindi Voice", self.edge_hi_input)
        layout.addWidget(hk_card)

        # 2. Advanced LLM & Optional API Keys
        adv_card, adv_form = _make_card("Advanced Endpoint & Optional Keys")
        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("Leave empty to use provider default")
        adv_form.addRow("Custom Base URL", self.base_url_input)

        self.vision_model_input = QLineEdit()
        self.vision_model_input.setPlaceholderText("llama-3.2-11b-vision-preview")
        adv_form.addRow("Vision Model", self.vision_model_input)

        self.weather_key_input = QLineEdit()
        self.weather_key_input.setEchoMode(QLineEdit.Password)
        self.weather_key_input.setPlaceholderText("Optional (weather already works keyless)")
        adv_form.addRow("Weather API Key", self.weather_key_input)

        self.news_key_input = QLineEdit()
        self.news_key_input.setEchoMode(QLineEdit.Password)
        self.news_key_input.setPlaceholderText("Optional (news already works via RSS)")
        adv_form.addRow("News API Key", self.news_key_input)
        layout.addWidget(adv_card)

        # 3. Search & Feature Toggles
        feat_card, feat_form = _make_card("Folders & Optional Features")
        dir_row = QHBoxLayout()
        dir_row.setSpacing(6)
        self.search_dirs_input = QLineEdit()
        self.search_dirs_input.setPlaceholderText("Comma-separated folders (blank = Desktop, Documents, Downloads)")
        dir_row.addWidget(self.search_dirs_input, 1)
        browse_btn = QPushButton("Add Folder")
        browse_btn.clicked.connect(self._on_browse_folder)
        dir_row.addWidget(browse_btn)
        feat_form.addRow("Search Folders", dir_row)

        self.enable_rag_cb = QCheckBox("Enable Document Knowledge RAG")
        self.enable_playwright_cb = QCheckBox("Enable Browser Automation (Playwright)")
        self.enable_google_cb = QCheckBox("Enable Google Workspace (Calendar & Gmail)")
        feat_form.addRow("", self.enable_rag_cb)
        feat_form.addRow("", self.enable_playwright_cb)
        feat_form.addRow("", self.enable_google_cb)
        layout.addWidget(feat_card)

        layout.addStretch(1)
        return self._wrap_scroll(page)

    def _populate_values(self, vals: Dict[str, str]):
        self.user_name_input.setText(vals.get("USER_NAME", ""))
        self.city_input.setText(vals.get("WEATHER_CITY", ""))
        self.assistant_name_input.setText(vals.get("ASSISTANT_NAME", "T.U.E.S.D.A.Y"))

        provider = (vals.get("LLM_PROVIDER") or "cloud").lower().strip()
        idx = self.provider_combo.findData(provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)

        self.api_key_input.setText(vals.get("LLM_API_KEY", ""))
        self.base_url_input.setText(vals.get("LLM_BASE_URL", ""))
        self._refresh_model_choices(provider, preferred_model=vals.get("LLM_MODEL", ""))

        lang = vals.get("VOICE_LANGUAGE", "en-IN")
        self.language_combo.setCurrentText(lang)

        tts = vals.get("TTS_ENGINE", "auto")
        tts_idx = self.tts_combo.findText(tts)
        if tts_idx >= 0:
            self.tts_combo.setCurrentIndex(tts_idx)

        self.hotkey_mod_input.setText(vals.get("HOTKEY_MODIFIER", "right shift"))
        self.hotkey_key_input.setText(vals.get("HOTKEY_KEY", "enter"))

        try:
            self.voice_rate_spin.setValue(int(vals.get("VOICE_RATE", 175)))
        except (TypeError, ValueError):
            self.voice_rate_spin.setValue(175)

        try:
            self.voice_vol_spin.setValue(float(vals.get("VOICE_VOLUME", 0.9)))
        except (TypeError, ValueError):
            self.voice_vol_spin.setValue(0.9)

        self.edge_en_input.setText(vals.get("EDGE_VOICE_EN", "en-IN-NeerjaNeural"))
        self.edge_hi_input.setText(vals.get("EDGE_VOICE_HI", "hi-IN-SwaraNeural"))
        self.vision_model_input.setText(vals.get("VISION_MODEL", "llama-3.2-11b-vision-preview"))
        self.weather_key_input.setText(vals.get("WEATHER_API_KEY", ""))
        self.news_key_input.setText(vals.get("NEWS_API_KEY", ""))
        self.search_dirs_input.setText(vals.get("SEARCH_DIRS", ""))

        self.enable_rag_cb.setChecked(vals.get("ENABLE_RAG", "true").lower() in ("true", "1", "yes"))
        self.enable_playwright_cb.setChecked(vals.get("ENABLE_PLAYWRIGHT", "true").lower() in ("true", "1", "yes"))
        self.enable_google_cb.setChecked(vals.get("ENABLE_GOOGLE", "false").lower() in ("true", "1", "yes"))

        self._sync_provider_ui(provider)

    def _refresh_model_choices(self, provider: str, preferred_model: str = ""):
        preset = PROVIDER_PRESETS.get(provider, PROVIDER_PRESETS["cloud"])
        models = list(preset.get("fallback_models") or [])
        default_model = preset.get("default_model", "")
        if default_model and default_model not in models:
            models.insert(0, default_model)

        self.model_combo.clear()
        self.model_combo.addItems(models)
        target = preferred_model.strip() or default_model
        if target:
            self.model_combo.setCurrentText(target)

    def _sync_provider_ui(self, provider: str):
        is_local = provider in _LOCAL_PROVIDERS
        self.api_key_input.setEnabled(not is_local)
        self.toggle_key_btn.setEnabled(not is_local)
        if is_local:
            self.api_key_hint.setText("No API key required for local Ollama / LM Studio.")
            self.api_key_hint.show()
        else:
            self.api_key_hint.hide()

        preset_url = PROVIDER_PRESETS.get(provider, {}).get("base_url", "")
        if preset_url:
            self.base_url_input.setPlaceholderText(f"Default: {preset_url}")

    def _on_provider_changed(self):
        provider = self.provider_combo.currentData() or "cloud"
        self._sync_provider_ui(provider)
        self._refresh_model_choices(provider)
        self.test_status_label.setText("")

    def _toggle_key_visibility(self):
        if self.api_key_input.echoMode() == QLineEdit.Password:
            self.api_key_input.setEchoMode(QLineEdit.Normal)
            self.toggle_key_btn.setText("Hide")
        else:
            self.api_key_input.setEchoMode(QLineEdit.Password)
            self.toggle_key_btn.setText("Show")

    def _on_browse_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Select Search Folder")
        if folder:
            existing = [p.strip() for p in self.search_dirs_input.text().split(",") if p.strip()]
            if folder not in existing:
                existing.append(folder)
            self.search_dirs_input.setText(", ".join(existing))

    def _on_test_connection(self):
        provider = self.provider_combo.currentData() or "cloud"
        api_key = self.api_key_input.text().strip()
        base_url = self.base_url_input.text().strip()
        model = self.model_combo.currentText().strip()

        self.test_conn_btn.setEnabled(False)
        self.test_status_label.setStyleSheet("color: #94A3B8; font-size: 11px;")
        self.test_status_label.setText("Testing connection...")

        self._test_worker = ConnectionTestWorker(provider, api_key, base_url, model)
        self._test_worker.finished_signal.connect(self._on_test_finished)
        self._test_worker.start()

    def _on_test_finished(self, ok: bool, message: str):
        self.test_conn_btn.setEnabled(True)
        color = "#34D399" if ok else "#F87171"
        self.test_status_label.setStyleSheet(f"color: {color}; font-size: 11px; font-weight: 600;")
        self.test_status_label.setText(message)

    def collect_values(self) -> Dict[str, str]:
        """Collect all form fields as an .env-ready string dictionary."""
        provider = self.provider_combo.currentData() or "cloud"
        return {
            "USER_NAME": self.user_name_input.text().strip() or "Sir",
            "WEATHER_CITY": self.city_input.text().strip() or "Amritsar",
            "ASSISTANT_NAME": self.assistant_name_input.text().strip() or "T.U.E.S.D.A.Y",
            "LLM_PROVIDER": provider,
            "LLM_API_KEY": "" if provider in _LOCAL_PROVIDERS else self.api_key_input.text().strip(),
            "LLM_MODEL": self.model_combo.currentText().strip(),
            "LLM_BASE_URL": self.base_url_input.text().strip(),
            "VOICE_LANGUAGE": self.language_combo.currentText().strip() or "en-IN",
            "TTS_ENGINE": self.tts_combo.currentText().strip() or "auto",
            "HOTKEY_MODIFIER": self.hotkey_mod_input.text().strip() or "right shift",
            "HOTKEY_KEY": self.hotkey_key_input.text().strip() or "enter",
            "VOICE_RATE": str(self.voice_rate_spin.value()),
            "VOICE_VOLUME": f"{self.voice_vol_spin.value():.2f}",
            "EDGE_VOICE_EN": self.edge_en_input.text().strip() or "en-IN-NeerjaNeural",
            "EDGE_VOICE_HI": self.edge_hi_input.text().strip() or "hi-IN-SwaraNeural",
            "VISION_MODEL": self.vision_model_input.text().strip() or "llama-3.2-11b-vision-preview",
            "WEATHER_API_KEY": self.weather_key_input.text().strip(),
            "NEWS_API_KEY": self.news_key_input.text().strip(),
            "SEARCH_DIRS": self.search_dirs_input.text().strip(),
            "ENABLE_RAG": "true" if self.enable_rag_cb.isChecked() else "false",
            "ENABLE_PLAYWRIGHT": "true" if self.enable_playwright_cb.isChecked() else "false",
            "ENABLE_GOOGLE": "true" if self.enable_google_cb.isChecked() else "false",
        }

    def _on_save_clicked(self):
        provider = self.provider_combo.currentData() or "cloud"
        api_key = self.api_key_input.text().strip()

        if provider not in _LOCAL_PROVIDERS and not api_key:
            reply = QMessageBox.question(
                self,
                "API Key Empty",
                "No API key is entered for the selected cloud provider. "
                "Local commands will still work, but AI chat will need an API key.\n\n"
                "Save settings anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No,
            )
            if reply != QMessageBox.Yes:
                return

        values = self.collect_values()
        save_user_settings(values, env_path=self.env_path, memory=self.memory)
        self.saved = True
        self.accept()


def open_settings_dialog(
    parent: Optional[QWidget] = None,
    is_first_run: bool = False,
    on_saved: Optional[Callable[[], None]] = None,
) -> bool:
    """Open the Configuration dialog cleanly on the Qt UI thread."""
    app = QApplication.instance()
    created_app = False
    if app is None:
        app = QApplication([])
        created_app = True

    dialog = ConfigDialog(parent=parent, is_first_run=is_first_run)
    result = dialog.exec_() == QDialog.Accepted and dialog.saved
    if result and on_saved:
        on_saved()

    if created_app:
        app.quit()
    return result
