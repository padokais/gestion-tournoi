"""Safe selection and rendering of Streamlit ranking tables.

PyArrow is deliberately probed in a child process: importing an incompatible
binary can terminate the interpreter with SIGILL before Python can raise an
exception.
"""

from functools import lru_cache
from html import escape
import os
import subprocess
import sys
from typing import Mapping, Sequence


TABLE_BACKEND_ENV = "TOURNOI_TABLE_BACKEND"
# Au-delà, le classement est coupé en deux tableaux côte à côte pour tenir à l'écran.
SPLIT_RANKING_ABOVE = 12


@lru_cache(maxsize=1)
def pyarrow_is_usable() -> bool:
    """Return whether PyArrow can be imported without risking this process."""
    probe = subprocess.run(
        [sys.executable, "-c", "import pyarrow"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return probe.returncode == 0


def table_backend() -> str:
    """Select ``dataframe`` or the PyArrow-free ``html`` fallback."""
    requested = os.environ.get(TABLE_BACKEND_ENV, "auto").strip().lower()
    if requested in {"html", "dataframe"}:
        return requested
    return "dataframe" if pyarrow_is_usable() else "html"


def ranking_table_html(
    rows: Sequence[Mapping[str, object]],
    total_rows: int | None = None,
) -> str:
    """Build an escaped, responsive ranking table from Python data only."""
    total_rows = total_rows or len(rows)
    columns = list(rows[0]) if rows else []
    body = []
    for row in rows:
        rank = row.get("Rang")
        row_class = ""
        if rank == 1:
            row_class = " ranking-gold"
        elif rank == 2:
            row_class = " ranking-silver"
        elif rank == 3:
            row_class = " ranking-bronze"
        elif rank == total_rows:
            row_class = " ranking-last"
        cells = "".join(
            f"<td>{escape(str(row.get(column, '')))}</td>" for column in columns
        )
        body.append(f'<tr class="{row_class.strip()}">{cells}</tr>')

    headers = "".join(f"<th>{escape(str(column))}</th>" for column in columns)
    empty = '<p class="ranking-empty">Aucun classement disponible.</p>'
    table = (
        f'<table class="ranking-table"><thead><tr>{headers}</tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table>"
        if columns
        else empty
    )
    return f"""
<style>
.ranking-scroll {{ overflow-x: auto; width: 100%; margin: .25rem 0 .5rem; }}
.ranking-table {{
  border-collapse: collapse; min-width: 100%; color: inherit;
  font-size: .85rem; line-height: 1.2;
}}
.ranking-table th, .ranking-table td {{
  border: 1px solid color-mix(in srgb, currentColor 22%, transparent);
  padding: .2rem .45rem; text-align: left; white-space: nowrap;
}}
.ranking-table th {{
  background: color-mix(in srgb, currentColor 8%, transparent);
  white-space: normal; vertical-align: bottom; font-size: .8rem;
}}
.ranking-gold {{ background: #FFD966; color: #1F1F1F; }}
.ranking-silver {{ background: #D9E1F2; color: #1F1F1F; }}
.ranking-bronze {{ background: #F4B183; color: #1F1F1F; }}
.ranking-last {{ background: #F4CCCC; color: #1F1F1F; }}
</style>
<div class="ranking-scroll">{table}</div>
""".strip()


# Hauteur d'une ligne à l'écran, mesurée dans le navigateur, selon le type de tableau.
_ROW_PX = {"dataframe": 31, "html": 21}


def ranking_table_height(row_count: int) -> int:
    """Place prise à l'écran (pixels) par un classement, coupé en deux au-delà de SPLIT_RANKING_ABOVE."""
    shown = -(-row_count // 2) if row_count > SPLIT_RANKING_ABOVE else row_count
    return _ROW_PX[table_backend()] * (shown + 1) + 3  # + 1 : la ligne d'en-tête


def render_ranking_table(st, rows: Sequence[Mapping[str, object]]) -> str:
    """Render a ranking and return the selected backend for diagnostics/tests."""
    backend = table_backend()
    if len(rows) > SPLIT_RANKING_ABOVE and hasattr(st, "columns"):
        half = -(-len(rows) // 2)
        parts = list(zip(st.columns(2), (rows[:half], rows[half:])))
    else:
        parts = [(st, rows)]
    for target, part in parts:
        _render_ranking_part(target, part, backend, len(rows))
    return backend


def _render_ranking_part(st, rows, backend: str, total_rows: int) -> None:
    if backend == "dataframe":
        # pandas and Streamlit's Arrow serialization stay outside the legacy path.
        from streamlit_app import _styled_ranking_dataframe

        st.dataframe(
            _styled_ranking_dataframe(rows, total_rows),
            hide_index=True,
            use_container_width=True,
            height="content",  # ajustée aux lignes : pas de ligne vide sous le classement
        )
    else:
        st.markdown(ranking_table_html(rows, total_rows), unsafe_allow_html=True)
