"""Anki integration and background operation orchestration."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any, List

from aqt import gui_hooks, mw
from aqt.browser import Browser
from aqt.operations import CollectionOp
from aqt.qt import QAction, QMenu
from aqt.utils import showInfo, showWarning, tooltip

from .batch import BatchResult, run_batch
from .config import AppConfig

ADDON_MODULE = (__package__ or "batch_tts_audio").split(".")[0]
_registered = False
_tools_action: Any = None


def load_config() -> AppConfig:
    raw = mw.addonManager.getConfig(ADDON_MODULE) or {}
    return AppConfig.from_dict(raw)


def save_config(config: AppConfig) -> None:
    mw.addonManager.writeConfig(ADDON_MODULE, config.to_dict())


def open_config() -> None:
    from .ui import ConfigDialog

    ConfigDialog(parent=mw).exec()


def generate_audio(browser: Browser) -> None:
    note_ids: List[int] = list(browser.selectedNotes())
    if not note_ids:
        tooltip("Select one or more notes first.", parent=browser)
        return

    config = load_config()
    enabled_profiles = [profile for profile in config.profiles if profile.enabled]
    if not enabled_profiles:
        showWarning(
            "No enabled profiles are configured.\n\n"
            "Open Tools → Batch TTS Audio Settings to add one.",
            parent=browser,
        )
        return

    media_dir = Path(mw.col.media.dir())
    cancel_event = threading.Event()

    def report_progress(label: str, value: int, maximum: int) -> None:
        def update() -> None:
            if mw.progress.want_cancel():
                cancel_event.set()
            mw.progress.update(label=label, value=value, max=maximum)

        mw.taskman.run_on_main(update)

    def operation(collection: Any) -> BatchResult:
        return run_batch(
            collection=collection,
            note_ids=note_ids,
            config=config,
            media_dir=media_dir,
            progress=report_progress,
            is_cancelled=cancel_event.is_set,
        )

    def success(result: BatchResult) -> None:
        showInfo(result.summary(), parent=browser, title="Batch TTS Audio")

    def failure(error: Exception) -> None:
        showWarning(
            f"Batch audio generation stopped.\n\n{error}",
            parent=browser,
            title="Batch TTS Audio",
        )

    (
        CollectionOp(parent=browser, op=operation)
        .success(success)
        .failure(failure)
        .run_in_background(initiator=browser)
    )


def _on_browser_menus_init(browser: Browser) -> None:
    action = QAction("Generate TTS Audio", browser)
    action.setShortcut("Ctrl+Shift+V")
    action.triggered.connect(lambda: generate_audio(browser))
    browser.form.menuEdit.addSeparator()
    browser.form.menuEdit.addAction(action)


def _on_context_menu(browser: Browser, menu: QMenu) -> None:
    menu.addSeparator()
    action = menu.addAction("Generate TTS Audio")
    action.triggered.connect(lambda: generate_audio(browser))


def register() -> None:
    global _registered, _tools_action
    if _registered:
        return
    _registered = True

    gui_hooks.browser_menus_did_init.append(_on_browser_menus_init)
    gui_hooks.browser_will_show_context_menu.append(_on_context_menu)

    _tools_action = QAction("Batch TTS Audio Settings…", mw)
    _tools_action.triggered.connect(open_config)
    mw.form.menuTools.addAction(_tools_action)
