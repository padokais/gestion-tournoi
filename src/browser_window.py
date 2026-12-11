"""
Ouverture de l'écran public dans une fenêtre à part (et non un onglet).

L'application tourne sur le PC de l'organisateur : elle lance elle-même le
navigateur. Edge, Chrome ou Chromium ouvrent une fenêtre « application », sans
onglets ni barre d'adresse ; Firefox une nouvelle fenêtre classique.
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys

# Navigateurs Chromium : l'option --app ouvre une fenêtre sans onglets.
_APP_COMMANDS = (
    "msedge", "microsoft-edge", "microsoft-edge-stable",
    "google-chrome", "google-chrome-stable", "chrome", "chromium", "chromium-browser", "brave-browser",
)
_FIREFOX_COMMANDS = ("firefox",)


def _windows_paths() -> list[tuple[Path, str]]:
    roots = [os.environ.get(name) for name in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    relative = [
        (("Microsoft", "Edge", "Application", "msedge.exe"), "app"),
        (("Google", "Chrome", "Application", "chrome.exe"), "app"),
        (("Mozilla Firefox", "firefox.exe"), "firefox"),
    ]
    return [(Path(root, *parts), kind) for parts, kind in relative for root in roots if root]


def _mac_paths() -> list[tuple[Path, str]]:
    return [
        (Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"), "app"),
        (Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge"), "app"),
        (Path("/Applications/Firefox.app/Contents/MacOS/firefox"), "firefox"),
    ]


def find_window_browser() -> tuple[str, str] | None:
    """(exécutable, "app" ou "firefox"), en préférant les navigateurs Chromium."""
    found = [(shutil.which(name), "app") for name in _APP_COMMANDS]
    found += [(shutil.which(name), "firefox") for name in _FIREFOX_COMMANDS]
    if sys.platform == "win32":
        found += [(str(path), kind) for path, kind in _windows_paths() if path.is_file()]
    elif sys.platform == "darwin":
        found += [(str(path), kind) for path, kind in _mac_paths() if path.is_file()]
    candidates = [(path, kind) for path, kind in found if path]
    for wanted in ("app", "firefox"):
        for path, kind in candidates:
            if kind == wanted:
                return path, kind
    return None


def window_command(browser: tuple[str, str], url: str) -> list[str]:
    path, kind = browser
    return [path, f"--app={url}"] if kind == "app" else [path, "--new-window", url]


def _child_environment() -> dict[str, str]:
    # Exe Linux (PyInstaller) : rendre au navigateur les bibliothèques du système.
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is not None:
            env["LD_LIBRARY_PATH"] = original
        else:
            env.pop("LD_LIBRARY_PATH", None)
    return env


def open_in_window(url: str) -> bool:
    """Ouvre ``url`` dans une nouvelle fenêtre ; False si aucun navigateur ne convient."""
    browser = find_window_browser()
    if browser is None:
        return False
    options = {"start_new_session": True} if sys.platform != "win32" else {}
    try:
        subprocess.Popen(
            window_command(browser, url),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            env=_child_environment(),
            **options,
        )
    except OSError:
        return False
    return True
