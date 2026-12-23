"""Error messages without a window."""
from __future__ import annotations

import sys
import subprocess
from unittest.mock import MagicMock

import dialogs


def test_windows_uses_its_message_box(monkeypatch):
    import ctypes

    windll = MagicMock(name="windll")
    monkeypatch.setattr(ctypes, "windll", windll, raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    # windowed builds have no console
    monkeypatch.setattr(sys, "stderr", None)
    dialogs.show_error("Title", "Text")
    assert windll.user32.MessageBoxW.call_args.args[:3] == (None, "Text", "Title")


def test_macos_passes_the_text_as_arguments(monkeypatch):
    run = MagicMock(name="run")
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(sys, "platform", "darwin")
    dialogs.show_error("Title", 'Text "with quotes"')
    assert run.call_args.args[0][-2:] == ["Title", 'Text "with quotes"']


def test_console_is_enough_without_gtk(monkeypatch, capsys):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setitem(sys.modules, "gi", None)
    dialogs.show_error("Title", "Text")
    assert capsys.readouterr().err == "Title: Text\n"
