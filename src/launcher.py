"""Desktop launcher for the bundled Streamlit application."""

from contextlib import suppress
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen
import webbrowser

from app_paths import DATA_DIR_ENV, application_paths, ensure_user_directories, is_frozen


CHILD_ARGUMENT = "--streamlit-child"
HOST = "127.0.0.1"
# Écoute sur tout le réseau local pour que les téléphones ouvrent l'écran public (QR code).
LISTEN_HOST = "0.0.0.0"
STARTUP_TIMEOUT = 60


def find_free_port(host: str = LISTEN_HOST) -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind((host, 0))
        return int(sock.getsockname()[1])


def streamlit_arguments(app_path: Path, port: int) -> list[str]:
    return [
        "streamlit", "run", str(app_path),
        "--server.address", LISTEN_HOST,
        "--server.port", str(port),
        "--server.headless", "true",
        "--global.developmentMode", "false",
        "--browser.gatherUsageStats", "false",
    ]


def child_command(port: int) -> list[str]:
    if is_frozen():
        return [sys.executable, CHILD_ARGUMENT, str(port)]
    return [sys.executable, str(Path(__file__).resolve()), CHILD_ARGUMENT, str(port)]


def _pid_is_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except (OSError, ValueError):
        return False
    return True


class InstanceLock:
    def __init__(self, path: Path):
        self.path = path
        self.acquired = False

    def acquire(self, port: int) -> tuple[bool, int | None]:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            descriptor = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            with suppress(Exception):
                existing = json.loads(self.path.read_text(encoding="utf-8"))
                if _pid_is_running(int(existing["pid"])):
                    return False, int(existing["port"])
            with suppress(OSError):
                self.path.unlink()
            return self.acquire(port)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump({"pid": os.getpid(), "port": port}, handle)
        self.acquired = True
        return True, None

    def release(self) -> None:
        if self.acquired:
            with suppress(OSError):
                self.path.unlink()
            self.acquired = False


def _wait_for_server(url: str, process: subprocess.Popen, timeout: float) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            return False
        try:
            with urlopen(url, timeout=1) as response:
                if response.status < 500:
                    return True
        except OSError:
            time.sleep(0.2)
    return False


def _stop_process(process: subprocess.Popen) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=8)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=3)


def run_streamlit_child(port: int) -> int:
    paths = ensure_user_directories()
    os.chdir(paths.data)
    sys.argv = streamlit_arguments(paths.resources / "streamlit_app.py", port)
    from streamlit.web.cli import main

    return int(main() or 0)


def launch(*, open_browser: bool = True, startup_timeout: float = STARTUP_TIMEOUT) -> int:
    paths = ensure_user_directories()
    os.environ[DATA_DIR_ENV] = str(paths.data)
    os.environ.setdefault("TOURNOI_TABLE_BACKEND", "html" if is_frozen() else "auto")
    shutdown_file = paths.data / "shutdown.request"
    with suppress(OSError):
        shutdown_file.unlink()
    os.environ["TOURNOI_SHUTDOWN_FILE"] = str(shutdown_file)

    port = find_free_port()
    lock = InstanceLock(paths.data / "application.lock")
    acquired, existing_port = lock.acquire(port)
    if not acquired:
        if open_browser and existing_port:
            webbrowser.open(f"http://{HOST}:{existing_port}")
        print("L'application est déjà ouverte.")
        return 0

    log_path = paths.logs / "application.log"
    url = f"http://{HOST}:{port}"
    print(f"Démarrage de l'application… Journal : {log_path}")
    process = None
    try:
        with log_path.open("a", encoding="utf-8") as log:
            process = subprocess.Popen(
                child_command(port),
                stdout=log,
                stderr=subprocess.STDOUT,
                env=os.environ.copy(),
            )
            if not _wait_for_server(url, process, startup_timeout):
                print(f"Impossible de démarrer l'application. Consultez {log_path}")
                return 1
            if open_browser:
                webbrowser.open(url)
            print(f"Application disponible sur {url}. Fermez cette fenêtre pour quitter.")
            while process.poll() is None and not shutdown_file.exists():
                time.sleep(0.25)
            return int(process.returncode or 0)
    except KeyboardInterrupt:
        return 0
    except Exception as error:
        with log_path.open("a", encoding="utf-8") as log:
            log.write(f"\nErreur du lanceur : {error!r}\n")
        print(f"Erreur au lancement. Consultez {log_path}")
        return 1
    finally:
        if process is not None:
            _stop_process(process)
        with suppress(OSError):
            shutdown_file.unlink()
        lock.release()


def main() -> int:
    if len(sys.argv) >= 3 and sys.argv[1] == CHILD_ARGUMENT:
        return run_streamlit_child(int(sys.argv[2]))
    return launch()


if __name__ == "__main__":
    raise SystemExit(main())
