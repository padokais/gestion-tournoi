import re
import sys
from pathlib import Path

import pytest

import table_rendering


def setup_function():
    table_rendering.pyarrow_is_usable.cache_clear()


def test_backend_uses_html_when_isolated_import_fails(monkeypatch):
    calls = []

    class Result:
        returncode = -4

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return Result()

    monkeypatch.delenv(table_rendering.TABLE_BACKEND_ENV, raising=False)
    monkeypatch.setattr(table_rendering.subprocess, "run", fake_run)

    assert table_rendering.table_backend() == "html"
    assert calls[0][0] == [sys.executable, "-c", "import pyarrow"]
    assert "pyarrow" not in sys.modules


def test_backend_uses_dataframe_when_isolated_import_succeeds(monkeypatch):
    monkeypatch.delenv(table_rendering.TABLE_BACKEND_ENV, raising=False)
    monkeypatch.setattr(
        table_rendering.subprocess,
        "run",
        lambda *args, **kwargs: type("Result", (), {"returncode": 0})(),
    )
    assert table_rendering.table_backend() == "dataframe"


def test_forced_html_backend_does_not_probe_pyarrow(monkeypatch):
    monkeypatch.setenv(table_rendering.TABLE_BACKEND_ENV, "html")
    monkeypatch.setattr(
        table_rendering.subprocess,
        "run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("probe")),
    )
    assert table_rendering.table_backend() == "html"


def test_html_preserves_data_escapes_values_and_colors_rows():
    rows = [
        {"Rang": 1, "Joueur": "<Alice>", "Points": 9},
        {"Rang": 2, "Joueur": "Bob", "Points": 6},
        {"Rang": 3, "Joueur": "Claire", "Points": 3},
        {"Rang": 4, "Joueur": "David", "Points": 0},
    ]
    rendered = table_rendering.ranking_table_html(rows)

    assert "&lt;Alice&gt;" in rendered
    assert "<Alice>" not in rendered
    assert all(
        table_rendering.escape(str(value)) in rendered
        for row in rows
        for value in row.values()
    )
    for css_class in ("ranking-gold", "ranking-silver", "ranking-bronze", "ranking-last"):
        assert f'class="{css_class}"' in rendered
    assert "overflow-x: auto" in rendered


def test_html_renderer_never_calls_dataframe(monkeypatch):
    monkeypatch.setenv(table_rendering.TABLE_BACKEND_ENV, "html")

    class FakeStreamlit:
        def __init__(self):
            self.markdown_call = None

        def markdown(self, content, **kwargs):
            self.markdown_call = (content, kwargs)

        def dataframe(self, *args, **kwargs):
            raise AssertionError("dataframe must not be used")

    st = FakeStreamlit()
    assert table_rendering.render_ranking_table(st, [{"Rang": 1}]) == "html"
    assert st.markdown_call[1] == {"unsafe_allow_html": True}


def test_requirements_keep_legacy_numpy_bound_and_streamlit_sortables():
    requirements = {
        line.strip().lower()
        for line in Path("requirements.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    names = {re.split(r"[<>=!~ ]", line, maxsplit=1)[0] for line in requirements}
    assert "numpy<2.4" in requirements
    assert {"streamlit", "streamlit-sortables"} <= names


def test_long_ranking_is_split_in_two_tables_keeping_last_place_color(monkeypatch):
    monkeypatch.setenv(table_rendering.TABLE_BACKEND_ENV, "html")
    rows = [{"Rang": rank, "Joueur": f"J{rank}"} for rank in range(1, 31)]
    rendered = []

    class Column:
        def markdown(self, content, **kwargs):
            rendered.append(content)

    class FakeStreamlit:
        def columns(self, count):
            return [Column() for _ in range(count)]

    table_rendering.render_ranking_table(FakeStreamlit(), rows)

    assert len(rendered) == 2
    assert "J15<" in rendered[0] and "J16<" in rendered[1]
    assert 'class="ranking-last"' in rendered[1]
    assert 'class="ranking-last"' not in rendered[0]


def test_dataframe_ranking_shows_percentages_with_one_decimal():
    pytest.importorskip("pandas")
    from streamlit_app import _styled_ranking_dataframe

    html = _styled_ranking_dataframe([
        {"Rang": 1, "Joueur": "Alice", "Difficulté du parcours": 48.5},
        {"Rang": 2, "Joueur": "Bob", "Difficulté du parcours": 48.0},
    ]).to_html()
    assert ">48.5<" in html and ">48<" in html and "000" not in html
