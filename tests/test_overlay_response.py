"""
Unit tests for ScreenScanOverlay activation whenever Tuesday delivers a response.
"""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from PyQt5.QtWidgets import QApplication

from modules.overlay import (
    DynamicIsland,
    ScreenScanOverlay,
    start_screen_scan,
    stop_screen_scan,
)


@pytest.fixture(scope="module")
def qt_app():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def test_response_activates_screen_scan_overlay(qt_app):
    scan_overlay = ScreenScanOverlay()
    island = DynamicIsland()

    try:
        # 1. Speaking response activates ScreenScanOverlay in continuous mode
        island.show_status("speaking", "Hello Sir, how can I help?")
        qt_app.processEvents()

        assert scan_overlay._response_active is True
        assert scan_overlay.isVisible() is True
        assert "Speaking" in scan_overlay._label
        assert scan_overlay._fading_out is False

        # 2. Transitioning back to listening stops the response overlay cleanly
        island.update_status("listening", "Listening...")
        qt_app.processEvents()
        assert scan_overlay._response_active is False

        # 3. Silent/typed ready response activates overlay with auto-stop timer
        island.show_status("ready", "Your meeting is at 4 PM.", auto_hide_ms=3500)
        qt_app.processEvents()
        assert scan_overlay._response_active is True
        assert scan_overlay.isVisible() is True
        assert scan_overlay._pulse_timer.isActive() is True

        # 4. Alert / error states set matching accent colors
        island.show_status("alert", "Reminder: Stand up", auto_hide_ms=4000)
        qt_app.processEvents()
        assert scan_overlay._target_rgb == [245.0, 158.0, 11.0]

        island.show_status("error", "Something went wrong", auto_hide_ms=2500)
        qt_app.processEvents()
        assert scan_overlay._target_rgb == [244.0, 63.0, 94.0]
    finally:
        island.hide_bar()
        qt_app.processEvents()
        scan_overlay.close()
        island.close()


def test_response_overlay_does_not_clobber_active_ocr_scan(qt_app):
    scan_overlay = ScreenScanOverlay()
    island = DynamicIsland()

    try:
        start_screen_scan("Analyzing screen...", accent_rgb=(59, 130, 246))
        qt_app.processEvents()
        assert scan_overlay._scan_active is True

        # Speaking while an OCR scan is active must preserve the OCR scan state
        island.update_status("speaking", "Found an error dialog.")
        qt_app.processEvents()
        assert scan_overlay._scan_active is True
        assert scan_overlay._label == "Analyzing screen..."

        # Stopping response must NOT stop the active OCR scan
        island.update_status("sleeping", "Standing by")
        qt_app.processEvents()
        assert scan_overlay._response_active is False
        assert scan_overlay._scan_active is True
        assert scan_overlay._pending_stop is False
        assert scan_overlay._fading_out is False

        # Finishing OCR scan clears scan_active
        stop_screen_scan()
        qt_app.processEvents()
        assert scan_overlay._scan_active is False
    finally:
        scan_overlay.close()
        island.close()
