"""
Minimalist, dark-themed Configuration & First-Run Setup UI for T.U.E.S.D.A.Y.
Puts API keys, model selection, user name, city, assistant name, voice,
hotkeys, and optional integrations in one clean place.
"""

import ctypes
import sys
from pathlib import Path
from typing import Callable, Dict, Optional

from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QColor, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QButtonGroup,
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
    QSizePolicy,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.config import Config
from core.llm import PROVIDER_PRESETS, UniversalLLMClient
from core.memory import MemoryStore

_LOCAL_PROVIDERS = ("ollama", "lmstudio")

_PROVIDER_OPTIONS = [
    ("cloud", "Cloud (Fast OpenAI-Compatible)"),
    ("openai", "OpenAI"),
    ("openrouter", "OpenRouter"),
    ("deepseek", "DeepSeek"),
    ("ollama", "Ollama (Local)"),
    ("lmstudio", "LM Studio (Local)"),
]

_LANGUAGE_OPTIONS = ["en-IN", "hi-IN", "en-US", "en-GB"]
_TTS_OPTIONS = ["auto", "edge-tts", "gtts", "pyttsx3"]

_MINIMAL_STYLESHEET = """
QDialog {
    background-color: #0B0C0E;
    color: #F4F4F5;
    font-family: 'Segoe UI';
    font-size: 13px;
}
QWidget#ScrollPage {
    background-color: transparent;
}
QScrollArea {
    background-color: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 2px 0;
}
QScrollBar::handle:vertical {
    background: #272A34;
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: #3A3F4E;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
}
QLabel {
    color: #A1A1AA;
    font-size: 12px;
    background: transparent;
}
QLabel#HeaderTitle {
    color: #F4F4F5;
    font-size: 18px;
    font-weight: 600;
}
QLabel#HeaderSubtitle {
    color: #71717A;
    font-size: 12px;
}
QLabel#SectionTitle {
    color: #E4E4E7;
    font-size: 12px;
    font-weight: 600;
}
QLabel#HelperNote {
    color: #71717A;
    font-size: 11px;
}
QFrame#Divider {
    background-color: #1B1D24;
    max-height: 1px;
    min-height: 1px;
}
QFrame#SegmentedBar {
    background-color: #121419;
    border: 1px solid #1E2028;
    border-radius: 8px;
}
QPushButton#SegmentBtn {
    background-color: transparent;
    color: #71717A;
    border: none;
    border-radius: 6px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#SegmentBtn:hover {
    color: #D4D4D8;
}
QPushButton#SegmentBtn:checked {
    background-color: #1F222C;
    color: #F4F4F5;
}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #13151B;
    color: #F4F4F5;
    border: 1px solid #232630;
    border-radius: 7px;
    padding: 6px 10px;
    min-height: 20px;
    font-size: 13px;
    selection-background-color: #2E3444;
}
QLineEdit:hover, QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover {
    border-color: #323644;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #71717A;
    background-color: #161820;
}
QLineEdit:disabled {
    background-color: #0F1015;
    color: #52525B;
    border-color: #1A1C23;
}
QComboBox {
    padding-right: 28px;
}
QComboBox::drop-down {
    border: none;
    width: 26px;
}
QComboBox::down-arrow {
    image: none;
    width: 0px;
    height: 0px;
}
QComboBox QAbstractItemView {
    background-color: #13151B;
    color: #F4F4F5;
    border: 1px solid #272A35;
    border-radius: 6px;
    padding: 4px;
    selection-background-color: #222632;
    selection-color: #FFFFFF;
    outline: 0;
}
QCheckBox {
    color: #D4D4D8;
    font-size: 12px;
    spacing: 8px;
    background: transparent;
}
QCheckBox::indicator {
    width: 15px;
    height: 15px;
    border-radius: 4px;
    border: 1px solid #323644;
    background: #13151B;
}
QCheckBox::indicator:hover {
    border-color: #52525B;
}
QCheckBox::indicator:checked {
    background: #F4F4F5;
    border-color: #F4F4F5;
}
QPushButton {
    background-color: #161820;
    color: #D4D4D8;
    border: 1px solid #262934;
    border-radius: 7px;
    padding: 6px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #1D202A;
    border-color: #363B4A;
    color: #FFFFFF;
}
QPushButton#PrimaryBtn {
    background-color: #F4F4F5;
    color: #0B0C0E;
    border: none;
    padding: 7px 18px;
    font-weight: 600;
}
QPushButton#PrimaryBtn:hover {
    background-color: #E4E4E7;
}
QPushButton#GhostBtn {
    background-color: transparent;
    color: #A1A1AA;
    border: 1px solid transparent;
    padding: 7px 14px;
}
QPushButton#GhostBtn:hover {
    background-color: #161820;
    color: #F4F4F5;
}
"""


class MinimalComboBox(QComboBox):
    """QComboBox with full-width alignment and a crisp custom-drawn monochrome chevron."""

    def __init__(self, parent: Optional[QWidget] = None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor("#71717A" if self.isEnabled() else "#3F3F46"), 1.5)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)

        cx = self.width() - 15
        cy = self.height() // 2
        painter.drawLine(cx - 4, cy - 2, cx, cy + 2)
        painter.drawLine(cx, cy + 2, cx + 4, cy - 2)


def _enable_windows_dark_titlebar(widget: QWidget):
    """Apply dark title bar on Windows 10/11 when supported."""
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)
            )
    except Exception:
        pass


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
                self.finished_signal.emit(True, f"Connected · {len(models)} models available")
                return

            resp = client.create_chat_completion(
                messages=[{"role": "user", "content": "Reply with OK."}],
                model=client.default_model,
                max_tokens=5,
                temperature=0.0,
            )
            if resp and resp.choices:
                self.finished_signal.emit(True, "Connected")
            else:
                self.finished_signal.emit(False, "Could not reach endpoint or verify key.")
        except Exception as exc:
            self.finished_signal.emit(False, f"Failed: {str(exc)[:55]}")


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


def _add_section(parent_layout: QVBoxLayout, title: str, first: bool = False) -> QFormLayout:
    """Add a clean minimalist section header + divider + form layout."""
    if not first:
        parent_layout.addSpacing(8)

    heading = QLabel(title)
    heading.setObjectName("SectionTitle")
    parent_layout.addWidget(heading)

    divider = QFrame()
    divider.setObjectName("Divider")
    divider.setFrameShape(QFrame.HLine)
    parent_layout.addWidget(divider)

    form = QFormLayout()
    form.setContentsMargins(0, 4, 0, 2)
    form.setHorizontalSpacing(18)
    form.setVerticalSpacing(8)
    form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
    parent_layout.addLayout(form)
    return form


class ConfigDialog(QDialog):
    """Minimalist, unified Configuration & First-Run Setup dialog."""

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

        self.setWindowFlags(self.windowFlags() & ~Qt.WindowContextHelpButtonHint)
        self.setWindowTitle(
            f"{Config.NAME} · Setup" if is_first_run else f"{Config.NAME} · Settings"
        )
        self.setMinimumSize(490, 540)
        self.resize(520, 715)
        self.setStyleSheet(_MINIMAL_STYLESHEET)

        self._build_ui()
        self._populate_values(load_current_settings(env_path=self.env_path, memory=self.memory))

    def showEvent(self, event):
        super().showEvent(event)
        _enable_windows_dark_titlebar(self)

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(14)

        # Header
        header_box = QVBoxLayout()
        header_box.setSpacing(3)
        header_title = QLabel("Quick Setup" if self.is_first_run else "Settings")
        header_title.setObjectName("HeaderTitle")
        header_sub = QLabel(
            "Configure your profile, city, and AI key to get started."
            if self.is_first_run
            else "Manage your profile, AI provider, voice, and integrations."
        )
        header_sub.setObjectName("HeaderSubtitle")
        header_sub.setWordWrap(True)
        header_box.addWidget(header_title)
        header_box.addWidget(header_sub)
        root.addLayout(header_box)

        # Minimal segmented pill switcher (no clipped QTabBar)
        seg_bar = QFrame()
        seg_bar.setObjectName("SegmentedBar")
        seg_layout = QHBoxLayout(seg_bar)
        seg_layout.setContentsMargins(3, 3, 3, 3)
        seg_layout.setSpacing(4)

        self._tab_group = QButtonGroup(self)
        self._tab_group.setExclusive(True)

        self._general_btn = QPushButton("General")
        self._general_btn.setObjectName("SegmentBtn")
        self._general_btn.setCheckable(True)
        self._general_btn.setChecked(True)
        self._general_btn.setCursor(Qt.PointingHandCursor)

        self._advanced_btn = QPushButton("Advanced")
        self._advanced_btn.setObjectName("SegmentBtn")
        self._advanced_btn.setCheckable(True)
        self._advanced_btn.setCursor(Qt.PointingHandCursor)

        self._tab_group.addButton(self._general_btn, 0)
        self._tab_group.addButton(self._advanced_btn, 1)
        seg_layout.addWidget(self._general_btn)
        seg_layout.addWidget(self._advanced_btn)
        root.addWidget(seg_bar)

        # Pages
        self.pages = QStackedWidget()
        self.pages.addWidget(self._build_general_page())
        self.pages.addWidget(self._build_advanced_page())
        self._tab_group.idClicked.connect(self.pages.setCurrentIndex)
        root.addWidget(self.pages, 1)

        # Footer divider + buttons
        footer_div = QFrame()
        footer_div.setObjectName("Divider")
        footer_div.setFrameShape(QFrame.HLine)
        root.addWidget(footer_div)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.cancel_btn = QPushButton("Skip" if self.is_first_run else "Cancel")
        self.cancel_btn.setObjectName("GhostBtn")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)

        self.save_btn = QPushButton(
            "Save & Continue" if self.is_first_run else "Save"
        )
        self.save_btn.setObjectName("PrimaryBtn")
        self.save_btn.setCursor(Qt.PointingHandCursor)
        self.save_btn.clicked.connect(self._on_save_clicked)
        btn_row.addWidget(self.save_btn)

        root.addLayout(btn_row)

    def _wrap_scroll(self, inner: QWidget) -> QScrollArea:
        inner.setObjectName("ScrollPage")
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.viewport().setStyleSheet("background-color: transparent;")
        scroll.setWidget(inner)
        return scroll

    def _build_general_page(self) -> QScrollArea:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 8, 4)
        layout.setSpacing(6)

        # Profile
        profile_form = _add_section(layout, "Profile", first=True)
        self.user_name_input = QLineEdit()
        self.user_name_input.setPlaceholderText("e.g. Aryan")
        profile_form.addRow("Your Name", self.user_name_input)

        self.city_input = QLineEdit()
        self.city_input.setPlaceholderText("e.g. Delhi, Mumbai, Amritsar")
        profile_form.addRow("City", self.city_input)

        self.assistant_name_input = QLineEdit()
        self.assistant_name_input.setPlaceholderText("T.U.E.S.D.A.Y")
        profile_form.addRow("Assistant Name", self.assistant_name_input)

        # AI & API
        ai_form = _add_section(layout, "Model & API")
        self.provider_combo = MinimalComboBox()
        for key, label in _PROVIDER_OPTIONS:
            self.provider_combo.addItem(label, key)
        self.provider_combo.currentIndexChanged.connect(self._on_provider_changed)
        ai_form.addRow("Provider", self.provider_combo)

        key_row = QHBoxLayout()
        key_row.setSpacing(6)
        self.api_key_input = QLineEdit()
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setPlaceholderText("Paste your API key")
        key_row.addWidget(self.api_key_input, 1)

        self.toggle_key_btn = QPushButton("Show")
        self.toggle_key_btn.setMinimumWidth(64)
        self.toggle_key_btn.setCursor(Qt.PointingHandCursor)
        self.toggle_key_btn.clicked.connect(self._toggle_key_visibility)
        key_row.addWidget(self.toggle_key_btn)
        ai_form.addRow("API Key", key_row)

        self.api_key_hint = QLabel("")
        self.api_key_hint.setObjectName("HelperNote")
        self.api_key_hint.hide()
        ai_form.addRow("", self.api_key_hint)

        self.model_combo = MinimalComboBox()
        self.model_combo.setEditable(True)
        self.model_combo.setInsertPolicy(QComboBox.NoInsert)
        ai_form.addRow("Model", self.model_combo)

        test_row = QHBoxLayout()
        test_row.setSpacing(10)
        self.test_conn_btn = QPushButton("Test Connection")
        self.test_conn_btn.setCursor(Qt.PointingHandCursor)
        self.test_conn_btn.clicked.connect(self._on_test_connection)
        test_row.addWidget(self.test_conn_btn)

        self.test_status_label = QLabel("")
        self.test_status_label.setObjectName("HelperNote")
        test_row.addWidget(self.test_status_label, 1)
        ai_form.addRow("", test_row)

        # Speech
        voice_form = _add_section(layout, "Speech")
        self.language_combo = MinimalComboBox()
        self.language_combo.setEditable(True)
        self.language_combo.addItems(_LANGUAGE_OPTIONS)
        voice_form.addRow("Language", self.language_combo)

        self.tts_combo = MinimalComboBox()
        self.tts_combo.addItems(_TTS_OPTIONS)
        voice_form.addRow("Voice Engine", self.tts_combo)

        layout.addStretch(1)
        return self._wrap_scroll(page)

    def _build_advanced_page(self) -> QScrollArea:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 4, 8, 4)
        layout.setSpacing(6)

        # Hotkeys & Voice Tuning
        hk_form = _add_section(layout, "Hotkeys & Voice Tuning", first=True)
        hk_row = QHBoxLayout()
        hk_row.setSpacing(6)
        self.hotkey_mod_input = QLineEdit()
        self.hotkey_mod_input.setPlaceholderText("right shift")
        self.hotkey_key_input = QLineEdit()
        self.hotkey_key_input.setPlaceholderText("enter")
        plus_lbl = QLabel("+")
        plus_lbl.setAlignment(Qt.AlignCenter)
        hk_row.addWidget(self.hotkey_mod_input, 1)
        hk_row.addWidget(plus_lbl)
        hk_row.addWidget(self.hotkey_key_input, 1)
        hk_form.addRow("Wake Hotkey", hk_row)

        self.voice_rate_spin = QSpinBox()
        self.voice_rate_spin.setRange(80, 320)
        self.voice_rate_spin.setSingleStep(5)
        hk_form.addRow("Speech Speed", self.voice_rate_spin)

        self.voice_vol_spin = QDoubleSpinBox()
        self.voice_vol_spin.setRange(0.0, 1.0)
        self.voice_vol_spin.setSingleStep(0.05)
        self.voice_vol_spin.setDecimals(2)
        hk_form.addRow("Speech Volume", self.voice_vol_spin)

        self.edge_en_input = QLineEdit()
        self.edge_en_input.setPlaceholderText("en-IN-NeerjaNeural")
        hk_form.addRow("English Voice", self.edge_en_input)

        self.edge_hi_input = QLineEdit()
        self.edge_hi_input.setPlaceholderText("hi-IN-SwaraNeural")
        hk_form.addRow("Hindi Voice", self.edge_hi_input)

        # Endpoint & Optional Keys
        adv_form = _add_section(layout, "Endpoint & Optional APIs")
        self.base_url_input = QLineEdit()
        self.base_url_input.setPlaceholderText("Provider default")
        adv_form.addRow("Base URL", self.base_url_input)

        self.vision_model_input = QLineEdit()
        self.vision_model_input.setPlaceholderText("llama-3.2-11b-vision-preview")
        adv_form.addRow("Vision Model", self.vision_model_input)

        self.weather_key_input = QLineEdit()
        self.weather_key_input.setEchoMode(QLineEdit.Password)
        self.weather_key_input.setPlaceholderText("Optional (works keyless)")
        adv_form.addRow("Weather Key", self.weather_key_input)

        self.news_key_input = QLineEdit()
        self.news_key_input.setEchoMode(QLineEdit.Password)
        self.news_key_input.setPlaceholderText("Optional (works via RSS)")
        adv_form.addRow("News Key", self.news_key_input)

        # Folders & Features
        feat_form = _add_section(layout, "Files & Integrations")
        dir_row = QHBoxLayout()
        dir_row.setSpacing(6)
        self.search_dirs_input = QLineEdit()
        self.search_dirs_input.setPlaceholderText("Default: Desktop, Documents, Downloads")
        dir_row.addWidget(self.search_dirs_input, 1)
        browse_btn = QPushButton("Add")
        browse_btn.setCursor(Qt.PointingHandCursor)
        browse_btn.clicked.connect(self._on_browse_folder)
        dir_row.addWidget(browse_btn)
        feat_form.addRow("Search Folders", dir_row)

        self.enable_rag_cb = QCheckBox("Document Knowledge RAG")
        self.enable_playwright_cb = QCheckBox("Browser Automation (Playwright)")
        self.enable_google_cb = QCheckBox("Google Workspace (Calendar & Gmail)")
        feat_form.addRow("", self.enable_rag_cb)
        feat_form.addRow("", self.enable_playwright_cb)
        feat_form.addRow("", self.enable_google_cb)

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
            self.api_key_hint.setText("No API key required for local models.")
            self.api_key_hint.show()
        else:
            self.api_key_hint.hide()

        preset_url = PROVIDER_PRESETS.get(provider, {}).get("base_url", "")
        if preset_url:
            self.base_url_input.setPlaceholderText(preset_url)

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
        self.test_status_label.setStyleSheet("color: #71717A; font-size: 11px;")
        self.test_status_label.setText("Testing...")

        self._test_worker = ConnectionTestWorker(provider, api_key, base_url, model)
        self._test_worker.finished_signal.connect(self._on_test_finished)
        self._test_worker.start()

    def _on_test_finished(self, ok: bool, message: str):
        self.test_conn_btn.setEnabled(True)
        color = "#4ADE80" if ok else "#F87171"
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
