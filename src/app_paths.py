"""Resource and persistent-data paths for source and frozen distributions."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import sys


APP_NAME = "TournoiJeuxInsolites"
DATA_DIR_ENV = "TOURNOI_DATA_DIR"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def resource_root() -> Path:
    if is_frozen():
        return Path(sys._MEIPASS).resolve()
    return Path(__file__).resolve().parent


def default_user_data_dir() -> Path:
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override).expanduser().resolve()
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / APP_NAME
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / "tournoi-jeux-insolites"


@dataclass(frozen=True)
class ApplicationPaths:
    resources: Path
    data: Path
    states: Path
    exports: Path
    logs: Path
    config: Path


def application_paths(data_dir: str | Path | None = None) -> ApplicationPaths:
    data = Path(data_dir).expanduser().resolve() if data_dir else default_user_data_dir()
    return ApplicationPaths(
        resources=resource_root(),
        data=data,
        states=data / "state",
        exports=data / "output",
        logs=data / "logs",
        config=data / "config_tournoi.yaml",
    )


def ensure_user_directories(paths: ApplicationPaths | None = None) -> ApplicationPaths:
    paths = paths or application_paths()
    for directory in (paths.data, paths.states, paths.exports, paths.logs):
        directory.mkdir(parents=True, exist_ok=True)
    if not paths.config.exists():
        example = paths.resources / "config_tournoi.example.yaml"
        if example.exists():
            shutil.copyfile(example, paths.config)
    return paths

