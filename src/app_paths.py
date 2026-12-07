"""Resource and persistent-data paths for source and frozen distributions."""

from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import sys


APP_NAME = "GestionTournois"
LINUX_DATA_NAME = "gestion-tournois"
# Anciens noms du dossier de données, repris automatiquement au premier lancement.
LEGACY_APP_NAME = "TournoiJeuxInsolites"
LEGACY_LINUX_DATA_NAME = "tournoi-jeux-insolites"
EXAMPLE_PATTERN = "config_*_example.yaml"
# Exemple qui sert de configuration par défaut (le mode par défaut est jeux insolites),
# puis l'ancien nom de l'exemple unique.
DEFAULT_EXAMPLES = ("config_jeux_insolites_example.yaml", "config_tournoi.example.yaml")
DATA_DIR_ENV = "TOURNOI_DATA_DIR"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"))


def resource_root() -> Path:
    if is_frozen():
        return Path(sys._MEIPASS).resolve()
    return Path(__file__).resolve().parent


def _platform_data_dir(windows_name: str, linux_name: str) -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / windows_name
    return Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / linux_name


def default_user_data_dir() -> Path:
    override = os.environ.get(DATA_DIR_ENV)
    if override:
        return Path(override).expanduser().resolve()
    return _platform_data_dir(APP_NAME, LINUX_DATA_NAME)


def legacy_user_data_dir() -> Path:
    return _platform_data_dir(LEGACY_APP_NAME, LEGACY_LINUX_DATA_NAME)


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
    legacy = legacy_user_data_dir()
    if (
        not paths.data.exists()
        and legacy.is_dir()
        and not os.environ.get(DATA_DIR_ENV)
        and paths.data == default_user_data_dir()
    ):
        paths.data.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(legacy), str(paths.data))
    for directory in (paths.data, paths.states, paths.exports, paths.logs):
        directory.mkdir(parents=True, exist_ok=True)
    # Les exemples fournis apparaissent dans « Fichier de configuration ».
    for example in sorted(paths.resources.glob(EXAMPLE_PATTERN)):
        target = paths.data / example.name
        if not target.exists():
            shutil.copyfile(example, target)
    if not paths.config.exists():
        for name in DEFAULT_EXAMPLES:
            example = paths.resources / name
            if example.exists():
                shutil.copyfile(example, paths.config)
                break
    return paths

