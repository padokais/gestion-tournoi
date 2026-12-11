"""Écran public ouvert dans une fenêtre à part plutôt qu'un onglet."""

import browser_window
from browser_window import find_window_browser, open_in_window, window_command
from public_view import public_window_url


def _which(available: dict[str, str]):
    return lambda name: available.get(name)


def test_chromium_browsers_are_preferred_to_firefox(monkeypatch):
    monkeypatch.setattr(browser_window.sys, "platform", "linux")
    monkeypatch.setattr(browser_window.shutil, "which",
                        _which({"firefox": "/usr/bin/firefox", "google-chrome": "/usr/bin/google-chrome"}))
    assert find_window_browser() == ("/usr/bin/google-chrome", "app")

    monkeypatch.setattr(browser_window.shutil, "which", _which({"firefox": "/usr/bin/firefox"}))
    assert find_window_browser() == ("/usr/bin/firefox", "firefox")

    monkeypatch.setattr(browser_window.shutil, "which", _which({}))
    assert find_window_browser() is None


def test_edge_is_found_in_program_files_on_windows(monkeypatch, tmp_path):
    edge = tmp_path / "Microsoft" / "Edge" / "Application" / "msedge.exe"
    edge.parent.mkdir(parents=True)
    edge.write_bytes(b"")
    monkeypatch.setattr(browser_window.sys, "platform", "win32")
    monkeypatch.setattr(browser_window.shutil, "which", _which({}))
    monkeypatch.setenv("PROGRAMFILES(X86)", str(tmp_path))
    found = find_window_browser()
    assert found is not None and found[1] == "app" and found[0].endswith("msedge.exe")


def test_window_commands():
    url = "http://127.0.0.1:8501/?vue=public"
    assert window_command(("chrome", "app"), url) == ["chrome", f"--app={url}"]
    assert window_command(("firefox", "firefox"), url) == ["firefox", "--new-window", url]


def test_open_in_window_reports_failure(monkeypatch):
    monkeypatch.setattr(browser_window, "find_window_browser", lambda: None)
    assert open_in_window("http://127.0.0.1:8501/?vue=public") is False

    calls = []
    monkeypatch.setattr(browser_window, "find_window_browser", lambda: ("chrome", "app"))
    monkeypatch.setattr(browser_window.subprocess, "Popen", lambda command, **_: calls.append(command))
    assert open_in_window("http://127.0.0.1:8501/?vue=public") is True
    assert calls == [["chrome", "--app=http://127.0.0.1:8501/?vue=public"]]


def test_public_window_url_only_on_this_pc():
    assert public_window_url("http://127.0.0.1:8501/?x=1") == "http://127.0.0.1:8501/?vue=public"
    assert public_window_url("http://localhost:8501") == "http://localhost:8501/?vue=public"
    assert public_window_url("http://192.168.1.20:8501/") is None
    assert public_window_url(None) is None
