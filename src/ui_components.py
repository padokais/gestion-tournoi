"""Éléments d'interface partagés entre les modes (cartes de match)."""

# Au-delà, les cartes passent à la ligne suivante.
MAX_CARDS_PER_ROW = 6


def match_grid(st, count: int) -> list:
    """Colonnes pour afficher ``count`` cartes de match côte à côte (6 par ligne au plus)."""
    per_row = min(MAX_CARDS_PER_ROW, max(count, 1))
    columns = []
    for start in range(0, count, per_row):
        columns += st.columns(per_row)[: min(per_row, count - start)]
    return columns


def render_match_card(
    st,
    title: str,
    team1,
    team2,
    *,
    result_key: str | None = None,
    winner_label: str | None = None,
    compact: bool = False,
):
    with st.container(border=True):
        st.markdown(f"**{title}**")
        if compact:
            st.markdown(f"**Éq. A** · {team1}  \n**Éq. B** · {team2}")
        else:
            first_column, second_column = st.columns(2)
            first_column.markdown(f"**Équipe A**  \n{team1}")
            second_column.markdown(f"**Équipe B**  \n{team2}")
        if winner_label:
            st.success(winner_label)
            return None
        return st.radio(
            "Gagnant" if compact else "Résultat",
            options=[1, 2],
            format_func=lambda value: (
                ("Éq. A gagne" if value == 1 else "Éq. B gagne")
                if compact
                else ("Équipe A gagne" if value == 1 else "Équipe B gagne")
            ),
            index=None,
            horizontal=True,
            key=result_key,
            label_visibility="collapsed" if compact else "visible",
        )
