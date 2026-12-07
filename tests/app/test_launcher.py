import json
from pathlib import Path
import subprocess

import launcher


def test_free_port_is_selected_from_operating_system(monkeypatch):
    calls = []

    class Socket:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def bind(self, address):
            calls.append(address)

        def getsockname(self):
            return (launcher.LISTEN_HOST, 43210)

    monkeypatch.setattr(launcher.socket, "socket", lambda *args: Socket())
    port = launcher.find_free_port()
    assert port == 43210
    assert calls == [(launcher.LISTEN_HOST, 0)]


def test_streamlit_arguments_are_internal_and_headless(tmp_path):
    args = launcher.streamlit_arguments(tmp_path / "streamlit_app.py", 8765)
    assert args[:3] == ["streamlit", "run", str(tmp_path / "streamlit_app.py")]
    assert ["--server.port", "8765"] == args[5:7]
    assert "--server.headless" in args
    assert args[args.index("--global.developmentMode") + 1] == "false"


def test_source_child_command_reuses_python(monkeypatch):
    monkeypatch.setattr(launcher, "is_frozen", lambda: False)
    command = launcher.child_command(9999)
    assert command[0] == launcher.sys.executable
    assert command[-2:] == [launcher.CHILD_ARGUMENT, "9999"]


def test_instance_lock_prevents_duplicate_and_removes_stale_lock(monkeypatch, tmp_path):
    path = tmp_path / "application.lock"
    first = launcher.InstanceLock(path)
    assert first.acquire(8123) == (True, None)
    second = launcher.InstanceLock(path)
    monkeypatch.setattr(launcher, "_pid_is_running", lambda pid: True)
    assert second.acquire(9999) == (False, 8123)
    first.release()
    assert not path.exists()

    path.write_text(json.dumps({"pid": 999999, "port": 8123}), encoding="utf-8")
    monkeypatch.setattr(launcher, "_pid_is_running", lambda pid: False)
    assert second.acquire(9999) == (True, None)
    second.release()


def test_stop_process_terminates_and_waits():
    class Process:
        returncode = None
        terminated = False

        def poll(self):
            return self.returncode

        def terminate(self):
            self.terminated = True

        def wait(self, timeout):
            self.returncode = 0

    process = Process()
    launcher._stop_process(process)
    assert process.terminated
    assert process.returncode == 0


def test_stop_process_kills_after_timeout():
    class Process:
        returncode = None
        killed = False

        def poll(self):
            return self.returncode

        def terminate(self):
            pass

        def wait(self, timeout):
            if not self.killed:
                raise subprocess.TimeoutExpired("app", timeout)
            self.returncode = -9

        def kill(self):
            self.killed = True

    process = Process()
    launcher._stop_process(process)
    assert process.killed
