"""
Écran public en lecture seule (vidéoprojecteur, télévision, téléphone des joueurs).

Il s'ouvre avec ``?vue=public`` et affiche la dernière sauvegarde automatique :
matchs en cours, prochains appelés et classement, rafraîchis toutes les
quelques secondes. Rien n'y est modifiable.
"""

from __future__ import annotations

import json
from pathlib import Path

from table_rendering import render_ranking_table

PUBLIC_QUERY_KEY = "vue"
PUBLIC_QUERY_VALUE = "public"
REFRESH_SECONDS = 10
MAX_CARDS_PER_ROW = 6


def render_public_link(st) -> None:
    """Lien vers l'écran public, dans l'écran du tournoi en cours."""
    st.link_button(
        "Écran public ↗",
        f"?{PUBLIC_QUERY_KEY}={PUBLIC_QUERY_VALUE}",
        help="Ouvre dans un nouvel onglet les matchs en cours, les prochains appelés et le "
        "classement, en lecture seule et mis à jour automatiquement (vidéoprojecteur, "
        "second écran).",
    )


def is_public_view(st) -> bool:
    return st.query_params.get(PUBLIC_QUERY_KEY) == PUBLIC_QUERY_VALUE


def public_title(name: str | None, date: str | None) -> str:
    """« Tournoi interne · 13/12/2026 » : le nom du tournoi et sa date, sans le nom de l'application."""
    title = (name or "Tournoi").strip()
    title = title[:1].upper() + title[1:]
    if date:
        parts = date.split("-")
        if len(parts) == 3:
            date = "/".join(reversed(parts))
        title += f" · {date}"
    return title


def latest_state_file(directory: Path) -> Path | None:
    files = sorted(Path(directory).glob("*.json"), key=lambda path: path.stat().st_mtime, reverse=True)
    return files[0] if files else None


def render_public_view(st) -> None:
    @st.fragment(run_every=REFRESH_SECONDS)
    def refresh() -> None:
        from state_persistence import STATE_DIRECTORY

        path = latest_state_file(STATE_DIRECTORY)
        if path is None:
            st.info("Aucun tournoi en cours pour l'instant.")
            return
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st.info("Mise à jour en cours…")
            return
        from team_formats import is_team_tournament_data

        if is_team_tournament_data(data):
            _render_team_tournament(st, data)
        elif "schema_version" in data:
            _render_round_tournament(st, data)
        else:
            st.info("Ce type de tournoi n'a pas encore d'écran public.")
        st.caption(f"Mise à jour automatique toutes les {REFRESH_SECONDS} secondes.")

    refresh()


def _cards(st, items: list[tuple[str, str, str]]) -> None:
    """Cartes en lecture seule : (titre, équipe A, équipe B)."""
    if not items:
        return
    per_row = min(MAX_CARDS_PER_ROW, len(items))
    for start in range(0, len(items), per_row):
        for column, (title, first, second) in zip(st.columns(per_row), items[start:start + per_row]):
            with column.container(border=True):
                st.markdown(f"**{title}**  \n{first}  \n*contre*  \n{second}")


def _render_team_tournament(st, data: dict) -> None:
    from team_formats import (
        FORMAT_LABELS,
        games_on_court,
        games_waiting,
        is_finished,
        round_label,
        standings_rows,
        tournament_from_dict,
    )

    tournament = tournament_from_dict(data)
    st.title(public_title(tournament.name or FORMAT_LABELS[tournament.format], tournament.date))
    if is_finished(tournament):
        st.success("Tournoi terminé.")
    _cards(st, [
        (
            f"Terrain {game.court} · {round_label(tournament, game.bracket, game.round)}",
            tournament.label(game.team1),
            tournament.label(game.team2),
        )
        for game in games_on_court(tournament)
    ])
    waiting = games_waiting(tournament)
    if waiting:
        st.markdown(
            "**Prochains matchs :** "
            + " · ".join(f"{tournament.label(g.team1)} – {tournament.label(g.team2)}" for g in waiting[:8])
        )
    st.subheader("Classement")
    render_ranking_table(st, [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in standings_rows(tournament)
    ])


def _render_round_tournament(st, data: dict) -> None:
    from badminton_continuous import court_game, is_continuous, ongoing_matches, waiting_players
    from state_persistence import streamlit_state_from_dict

    state = streamlit_state_from_dict(data)
    tournament = state["tournament"]
    st.title(public_title(tournament.name, tournament.date))
    if is_continuous(tournament):
        workshops = tournament.mode == "jeux_insolites"
        _cards(st, [
            (
                f"{court_game(tournament, court)} (atelier {court})" if workshops else f"Terrain {court}",
                str(rnd.matches[0].team1),
                str(rnd.matches[0].team2),
            )
            for court, rnd in sorted(ongoing_matches(tournament).items())
        ])
        queue = waiting_players(tournament)
        if queue:
            st.markdown("**Prochains appelés :** " + ", ".join(player.name for player in queue[:8]))
    else:
        played = len(state["played_rounds"])
        if played < len(tournament.rounds):
            current = tournament.rounds[played]
            st.subheader(f"Manche {current.number}")
            _cards(st, [
                (match.game or f"Terrain {match.court or index}", str(match.team1), str(match.team2))
                for index, match in enumerate(current.matches, start=1)
            ])
            resting = [player.name for player in current.resting_players]
            if resting:
                st.caption("Au repos : " + ", ".join(resting))
        else:
            st.success("Toutes les manches sont jouées.")
    st.subheader("Classement")
    render_ranking_table(st, state["ranking"])
