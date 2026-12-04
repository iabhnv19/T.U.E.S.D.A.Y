"""
Minimalist Spotlight-style Command & Response Drawer for T.U.E.S.D.A.Y.
Expands smoothly beneath the Dynamic Island so users can read full replies,
copy text, run quick actions, navigate typed history, and undo file actions.
"""

import json
from pathlib import Path
from typing import Callable, List, Optional

from PyQt5.QtCore import Qt, QTimer, pyqtSignal, QObject
from PyQt5.QtGui import QColor, QKeyEvent
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from core.config import Config

_UNDO_JOURNAL_PATH = Path(__file__).parent.parent / "logs" / "undo_journal.json"

_QUICK_CHIPS = [
    ("Daily Briefing", "daily briefing"),
    ("What's on screen?", "analyze screen"),
    ("System Health", "system diagnostics"),
    ("My Todos", "list todos"),
]

_DRAWER_STYLESHEET = """
QWidget#DrawerRoot {
    background-color: #0B0C0E;
    border: 1px solid #22252F;
    border-radius: 14px;
    font-family: 'Segoe UI';
}
QLabel#BrandLabel {
    color: #F4F4F5;
    font-size: 12px;
    font-weight: 600;
    background: transparent;
}
QLabel#StatusPill {
    color: #A1A1AA;
    font-size: 11px;
    background-color: #14161D;
    border: 1px solid #22252F;
    border-radius: 9px;
    padding: 2px 8px;
}
QPushButton#IconBtn {
    background-color: transparent;
    color: #A1A1AA;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#IconBtn:hover {
    background-color: #171922;
    color: #F4F4F5;
    border-color: #262936;
}
QPushButton#ChipBtn {
    background-color: #13151C;
    color: #D4D4D8;
    border: 1px solid #22252F;
    border-radius: 12px;
    padding: 5px 11px;
    font-size: 11px;
    font-weight: 500;
}
QPushButton#ChipBtn:hover {
    background-color: #1B1E28;
    border-color: #363B4D;
    color: #FFFFFF;
}
QFrame#Divider {
    background-color: #1B1D24;
    max-height: 1px;
    min-height: 1px;
}
QScrollArea {
    background: transparent;
    border: none;
}
QWidget#FeedPage {
    background: transparent;
}
QScrollBar:vertical {
    background: transparent;
    width: 5px;
}
QScrollBar::handle:vertical {
    background: #272A34;
    border-radius: 2px;
    min-height: 20px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0px;
}
QFrame#UserBubble {
    background-color: #1A1D26;
    border: 1px solid #262A36;
    border-radius: 10px;
}
QFrame#AssistantBubble {
    background-color: #111319;
    border: 1px solid #1E212B;
    border-radius: 10px;
}
QLabel#MsgAuthor {
    color: #71717A;
    font-size: 10px;
    font-weight: 600;
    background: transparent;
}
QLabel#MsgText {
    color: #F4F4F5;
    font-size: 12.5px;
    background: transparent;
}
QPushButton#CopyBtn {
    background: transparent;
    color: #71717A;
    border: none;
    font-size: 10px;
    font-weight: 600;
    padding: 2px 6px;
    border-radius: 4px;
}
QPushButton#CopyBtn:hover {
    background-color: #1E212B;
    color: #E4E4E7;
}
QFrame#UndoBar {
    background-color: #12141B;
    border: 1px solid #222633;
    border-radius: 8px;
}
QLabel#UndoLabel {
    color: #A1A1AA;
    font-size: 11px;
    background: transparent;
}
QPushButton#UndoBtn {
    background-color: #1C202B;
    color: #F4F4F5;
    border: 1px solid #2E3445;
    border-radius: 6px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}
QPushButton#UndoBtn:hover {
    background-color: #262B3A;
}
QLineEdit#PromptInput {
    background-color: #13151B;
    color: #F4F4F5;
    border: 1px solid #242733;
    border-radius: 8px;
    padding: 8px 12px;
    font-size: 13px;
}
QLineEdit#PromptInput:focus {
    border-color: #52525B;
}
QPushButton#SendBtn {
    background-color: #F4F4F5;
    color: #0B0C0E;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 12px;
    font-weight: 600;
}
QPushButton#SendBtn:hover {
    background-color: #E4E4E7;
}
"""


class DrawerSignals(QObject):
    """Thread-safe signals for updating the CommandDrawer from worker threads."""

    add_message_signal = pyqtSignal(str, str)
    status_signal = pyqtSignal(str)
    toggle_signal = pyqtSignal()
    refresh_undo_signal = pyqtSignal()


class _HistoryLineEdit(QLineEdit):
    """Input box supporting Up/Down history cycling and Escape to close."""

    def __init__(self, on_history_prev, on_history_next, on_escape, parent=None):
        super().__init__(parent)
        self._on_prev = on_history_prev
        self._on_next = on_history_next
        self._on_escape = on_escape

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() == Qt.Key_Up:
            self._on_prev()
            return
        if event.key() == Qt.Key_Down:
            self._on_next()
            return
        if event.key() == Qt.Key_Escape:
            self._on_escape()
            return
        super().keyPressEvent(event)


class CommandDrawer(QWidget):
    """Floating minimalist command center & conversation drawer below DynamicIsland."""

    def __init__(self):
        super().__init__()
        self.signals = DrawerSignals()
        self.signals.add_message_signal.connect(self._append_message)
        self.signals.status_signal.connect(self._set_status_text)
        self.signals.toggle_signal.connect(self._toggle_visibility)
        self.signals.refresh_undo_signal.connect(self._refresh_undo_bar)

        self._on_submit: Optional[Callable[[str], None]] = None
        self._on_voice_toggle: Optional[Callable[[], None]] = None
        self._on_open_settings: Optional[Callable[[], None]] = None
        self._on_undo: Optional[Callable[[], None]] = None

        self._history: List[str] = []
        self._history_idx: int = -1
        self._message_count: int = 0

        self._setup_window()
        self._build_ui()
        self._refresh_undo_bar()

    def _setup_window(self):
        self.setObjectName("DrawerRoot")
        self.setWindowFlags(
            Qt.FramelessWindowHint
            | Qt.WindowStaysOnTopHint
            | Qt.Tool
        )
        self.setAttribute(Qt.WA_TranslucentBackground, False)
        self.setFixedWidth(540)
        self.setMinimumHeight(250)
        self.setMaximumHeight(460)
        self.setStyleSheet(_DRAWER_STYLESHEET)
        self.hide()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Header
        header = QHBoxLayout()
        header.setSpacing(8)

        self._brand_lbl = QLabel(Config.NAME)
        self._brand_lbl.setObjectName("BrandLabel")
        header.addWidget(self._brand_lbl)

        self._status_lbl = QLabel("Ready")
        self._status_lbl.setObjectName("StatusPill")
        header.addWidget(self._status_lbl)

        header.addStretch(1)

        self._mic_btn = QPushButton("Mic")
        self._mic_btn.setObjectName("IconBtn")
        self._mic_btn.setCursor(Qt.PointingHandCursor)
        self._mic_btn.setToolTip("Toggle voice listening")
        self._mic_btn.clicked.connect(self._handle_voice_click)
        header.addWidget(self._mic_btn)

        self._screen_btn = QPushButton("Screen")
        self._screen_btn.setObjectName("IconBtn")
        self._screen_btn.setCursor(Qt.PointingHandCursor)
        self._screen_btn.setToolTip("Analyze what is on your screen")
        self._screen_btn.clicked.connect(lambda: self._submit_text("analyze screen"))
        header.addWidget(self._screen_btn)

        self._settings_btn = QPushButton("Settings")
        self._settings_btn.setObjectName("IconBtn")
        self._settings_btn.setCursor(Qt.PointingHandCursor)
        self._settings_btn.clicked.connect(self._handle_settings_click)
        header.addWidget(self._settings_btn)

        self._clear_btn = QPushButton("Clear")
        self._clear_btn.setObjectName("IconBtn")
        self._clear_btn.setCursor(Qt.PointingHandCursor)
        self._clear_btn.clicked.connect(self.clear_feed)
        header.addWidget(self._clear_btn)

        close_btn = QPushButton("×")
        close_btn.setObjectName("IconBtn")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.hide)
        header.addWidget(close_btn)

        root.addLayout(header)

        div = QFrame()
        div.setObjectName("Divider")
        div.setFrameShape(QFrame.HLine)
        root.addWidget(div)

        # Quick action chips
        self._chips_widget = QWidget()
        chips_layout = QHBoxLayout(self._chips_widget)
        chips_layout.setContentsMargins(0, 0, 0, 0)
        chips_layout.setSpacing(6)
        for label, command in _QUICK_CHIPS:
            chip = QPushButton(label)
            chip.setObjectName("ChipBtn")
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _=False, cmd=command: self._submit_text(cmd))
            chips_layout.addWidget(chip)
        chips_layout.addStretch(1)
        root.addWidget(self._chips_widget)

        # Scrollable feed
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.viewport().setStyleSheet("background: transparent;")

        self._feed_page = QWidget()
        self._feed_page.setObjectName("FeedPage")
        self._feed_layout = QVBoxLayout(self._feed_page)
        self._feed_layout.setContentsMargins(0, 2, 4, 2)
        self._feed_layout.setSpacing(8)

        self._empty_hint = QLabel("Type a command, ask a question, or pick a quick action above.")
        self._empty_hint.setStyleSheet("color: #52525B; font-size: 12px; padding: 18px 4px;")
        self._empty_hint.setAlignment(Qt.AlignCenter)
        self._feed_layout.addWidget(self._empty_hint)
        self._feed_layout.addStretch(1)

        self._scroll.setWidget(self._feed_page)
        root.addWidget(self._scroll, 1)

        # Optional 1-click Undo Bar
        self._undo_bar = QFrame()
        self._undo_bar.setObjectName("UndoBar")
        undo_layout = QHBoxLayout(self._undo_bar)
        undo_layout.setContentsMargins(10, 6, 8, 6)
        undo_layout.setSpacing(8)
        self._undo_label = QLabel("")
        self._undo_label.setObjectName("UndoLabel")
        undo_layout.addWidget(self._undo_label, 1)
        self._undo_btn = QPushButton("Undo")
        self._undo_btn.setObjectName("UndoBtn")
        self._undo_btn.setCursor(Qt.PointingHandCursor)
        self._undo_btn.clicked.connect(self._handle_undo_click)
        undo_layout.addWidget(self._undo_btn)
        self._undo_bar.hide()
        root.addWidget(self._undo_bar)

        # Input row
        input_row = QHBoxLayout()
        input_row.setSpacing(8)

        self._input = _HistoryLineEdit(
            self._history_prev,
            self._history_next,
            self.hide,
            parent=self,
        )
        self._input.setObjectName("PromptInput")
        self._input.setPlaceholderText("Ask anything or run a command... (Esc to hide)")
        self._input.returnPressed.connect(self._on_return_pressed)
        input_row.addWidget(self._input, 1)

        send_btn = QPushButton("Send")
        send_btn.setObjectName("SendBtn")
        send_btn.setCursor(Qt.PointingHandCursor)
        send_btn.clicked.connect(self._on_return_pressed)
        input_row.addWidget(send_btn)

        root.addLayout(input_row)

    # ── Public Thread-Safe API ─────────────────────────────────────────────

    def set_callbacks(
        self,
        on_submit: Optional[Callable[[str], None]] = None,
        on_voice_toggle: Optional[Callable[[], None]] = None,
        on_open_settings: Optional[Callable[[], None]] = None,
        on_undo: Optional[Callable[[], None]] = None,
    ):
        self._on_submit = on_submit
        self._on_voice_toggle = on_voice_toggle
        self._on_open_settings = on_open_settings
        self._on_undo = on_undo

    def toggle(self):
        self.signals.toggle_signal.emit()

    def add_message(self, role: str, text: str):
        if text and text.strip():
            self.signals.add_message_signal.emit(role, text.strip())
            self.signals.refresh_undo_signal.emit()

    def set_status(self, status_text: str):
        self.signals.status_signal.emit(status_text)

    # ── Internal UI Slots ──────────────────────────────────────────────────

    def _position_drawer(self):
        screen = QApplication.primaryScreen()
        if screen:
            geo = screen.availableGeometry()
            x = geo.x() + (geo.width() - self.width()) // 2
            y = geo.y() + 86
            self.move(int(x), int(y))

    def _toggle_visibility(self):
        if self.isVisible():
            self.hide()
        else:
            self.open_drawer()

    def open_drawer(self):
        self._brand_lbl.setText(Config.NAME)
        self._refresh_undo_bar()
        self.adjustSize()
        self._position_drawer()
        self.show()
        self.raise_()
        self.activateWindow()
        self._input.setFocus()

    def _set_status_text(self, status_text: str):
        clean = " ".join((status_text or "Ready").split())
        if len(clean) > 36:
            clean = clean[:33] + "..."
        self._status_lbl.setText(clean)

    def _append_message(self, role: str, text: str):
        self._empty_hint.hide()

        bubble = QFrame()
        is_user = role.lower() == "user"
        bubble.setObjectName("UserBubble" if is_user else "AssistantBubble")

        b_layout = QVBoxLayout(bubble)
        b_layout.setContentsMargins(11, 8, 11, 8)
        b_layout.setSpacing(4)

        top = QHBoxLayout()
        author = QLabel("You" if is_user else Config.NAME)
        author.setObjectName("MsgAuthor")
        top.addWidget(author)
        top.addStretch(1)

        if not is_user:
            copy_btn = QPushButton("Copy")
            copy_btn.setObjectName("CopyBtn")
            copy_btn.setCursor(Qt.PointingHandCursor)
            copy_btn.clicked.connect(lambda _=False, t=text, btn=copy_btn: self._copy_text(t, btn))
            top.addWidget(copy_btn)

        b_layout.addLayout(top)

        body = QLabel(text)
        body.setObjectName("MsgText")
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        b_layout.addWidget(body)

        # Insert right before trailing stretch
        insert_idx = max(0, self._feed_layout.count() - 1)
        self._feed_layout.insertWidget(insert_idx, bubble)
        self._message_count += 1

        # Cap displayed bubbles to keep drawer fast
        while self._message_count > 30 and self._feed_layout.count() > 2:
            item = self._feed_layout.takeAt(1)  # keep _empty_hint at index 0
            if item and item.widget():
                item.widget().deleteLater()
                self._message_count -= 1

        QTimer.singleShot(25, self._scroll_to_bottom)

    def _scroll_to_bottom(self):
        sb = self._scroll.verticalScrollBar()
        sb.setValue(sb.maximum())

    def _copy_text(self, text: str, btn: QPushButton):
        cb = QApplication.clipboard()
        if cb:
            cb.setText(text)
            btn.setText("Copied")
            QTimer.singleShot(1400, lambda: btn.setText("Copy"))

    def clear_feed(self):
        while self._feed_layout.count() > 2:
            item = self._feed_layout.takeAt(1)
            if item and item.widget():
                item.widget().deleteLater()
        self._message_count = 0
        self._empty_hint.show()

    def _refresh_undo_bar(self, journal_path: Optional[Path] = None):
        target = journal_path or _UNDO_JOURNAL_PATH
        try:
            if target.exists():
                entries = json.loads(target.read_text(encoding="utf-8"))
                if isinstance(entries, list) and entries:
                    last = entries[-1]
                    action = str(last.get("action") or "action").replace("_", " ")
                    self._undo_label.setText(f"Reversible action available: {action}")
                    self._undo_bar.show()
                    return
        except Exception:
            pass
        self._undo_bar.hide()

    def _on_return_pressed(self):
        text = self._input.text().strip()
        if not text:
            return
        self._input.clear()
        self._submit_text(text)

    def _submit_text(self, text: str):
        clean = text.strip()
        if not clean:
            return
        if not self._history or self._history[-1] != clean:
            self._history.append(clean)
        self._history_idx = len(self._history)

        self._append_message("user", clean)
        self._set_status_text("Thinking...")
        if self._on_submit:
            self._on_submit(clean)

    def _history_prev(self):
        if not self._history:
            return
        if self._history_idx <= 0:
            self._history_idx = 0
        else:
            self._history_idx -= 1
        self._input.setText(self._history[self._history_idx])

    def _history_next(self):
        if not self._history:
            return
        if self._history_idx >= len(self._history) - 1:
            self._history_idx = len(self._history)
            self._input.clear()
        else:
            self._history_idx += 1
            self._input.setText(self._history[self._history_idx])

    def _handle_voice_click(self):
        if self._on_voice_toggle:
            self._on_voice_toggle()

    def _handle_settings_click(self):
        if self._on_open_settings:
            self._on_open_settings()

    def _handle_undo_click(self):
        if self._on_undo:
            self._on_undo()
        else:
            self._submit_text("undo that")
