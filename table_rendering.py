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


def ranking_table_html(rows: Sequence[Mapping[str, object]]) -> str:
    """Build an escaped, responsive ranking table from Python data only."""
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
        elif rank == len(rows):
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
.ranking-scroll {{ overflow-x: auto; width: 100%; margin: .5rem 0 1rem; }}
.ranking-table {{ border-collapse: collapse; min-width: 100%; color: inherit; }}
.ranking-table th, .ranking-table td {{
  border: 1px solid color-mix(in srgb, currentColor 22%, transparent);
  padding: .5rem .75rem; text-align: left; white-space: nowrap;
}}
.ranking-table th {{ background: color-mix(in srgb, currentColor 8%, transparent); }}
.ranking-gold {{ background: #FFD966; color: #1F1F1F; }}
.ranking-silver {{ background: #D9E1F2; color: #1F1F1F; }}
.ranking-bronze {{ background: #F4B183; color: #1F1F1F; }}
.ranking-last {{ background: #F4CCCC; color: #1F1F1F; }}
</style>
<div class="ranking-scroll">{table}</div>
""".strip()


def render_ranking_table(st, rows: Sequence[Mapping[str, object]]) -> str:
    """Render a ranking and return the selected backend for diagnostics/tests."""
    backend = table_backend()
    if backend == "dataframe":
        # pandas and Streamlit's Arrow serialization stay outside the legacy path.
        from streamlit_app import _styled_ranking_dataframe

        st.dataframe(
            _styled_ranking_dataframe(rows),
            hide_index=True,
            use_container_width=True,
        )
    else:
        st.markdown(ranking_table_html(rows), unsafe_allow_html=True)
    return backend
