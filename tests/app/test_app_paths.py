from pathlib import Path

import app_paths


def test_source_resources_are_project_directory():
    assert app_paths.resource_root() == Path(app_paths.__file__).resolve().parent


def test_frozen_resources_use_meipass_without_writing_there(monkeypatch, tmp_path):
    resources = tmp_path / "bundle"
    resources.mkdir()
    (resources / "config_jeux_insolites_example.yaml").write_text("tournoi: {}\n", encoding="utf-8")
    (resources / "config_badminton_example.yaml").write_text("tournoi: {mode: badminton}\n", encoding="utf-8")
    data = tmp_path / "persistent"
    monkeypatch.setattr(app_paths.sys, "frozen", True, raising=False)
    monkeypatch.setattr(app_paths.sys, "_MEIPASS", str(resources), raising=False)
    monkeypatch.setenv(app_paths.DATA_DIR_ENV, str(data))

    paths = app_paths.ensure_user_directories()

    assert paths.resources == resources
    assert paths.config.parent == data
    assert paths.config.read_text(encoding="utf-8") == "tournoi: {}\n"
    assert sorted(path.name for path in resources.iterdir()) == [
        "config_badminton_example.yaml",
        "config_jeux_insolites_example.yaml",
    ]
    assert (data / "config_badminton_example.yaml").read_text(encoding="utf-8") == "tournoi: {mode: badminton}\n"


def test_user_directories_and_files_survive_reinitialization(monkeypatch, tmp_path):
    monkeypatch.setenv(app_paths.DATA_DIR_ENV, str(tmp_path / "user-data"))
    first = app_paths.ensure_user_directories()
    state = first.states / "tournoi.json"
    export = first.exports / "tournoi.xlsx"
    state.write_text("{}", encoding="utf-8")
    export.write_bytes(b"xlsx")

    second = app_paths.ensure_user_directories()

    assert state.read_text(encoding="utf-8") == "{}"
    assert export.read_bytes() == b"xlsx"
    assert first == second


def test_windows_data_directory(monkeypatch, tmp_path):
    monkeypatch.delenv(app_paths.DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(app_paths.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert app_paths.default_user_data_dir() == tmp_path / app_paths.APP_NAME



def test_legacy_data_directory_is_moved_to_the_new_name(monkeypatch, tmp_path):
    monkeypatch.delenv(app_paths.DATA_DIR_ENV, raising=False)
    monkeypatch.setattr(app_paths.sys, "platform", "linux")
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    legacy_state = tmp_path / app_paths.LEGACY_LINUX_DATA_NAME / "state" / "tournoi.json"
    legacy_state.parent.mkdir(parents=True)
    legacy_state.write_text("{}", encoding="utf-8")

    paths = app_paths.ensure_user_directories(app_paths.application_paths())

    assert paths.data == tmp_path / app_paths.LINUX_DATA_NAME
    assert (paths.states / "tournoi.json").read_text(encoding="utf-8") == "{}"
    assert not legacy_state.parent.parent.exists()
