"""
Écran public en lecture seule (vidéoprojecteur, télévision).

Il s'ouvre avec ``?vue=public`` et affiche la dernière sauvegarde automatique :
matchs en cours, prochains appelés et classement, rafraîchis toutes les
quelques secondes. Rien n'y est modifiable.
"""

from __future__ import annotations

from html import escape
import json
from urllib.parse import urlsplit, urlunsplit

from celebration import render_celebration
from table_rendering import ranking_table_height, render_ranking_table

PUBLIC_QUERY_KEY = "vue"
PUBLIC_QUERY_VALUE = "public"
REFRESH_SECONDS = 10
MAX_CARDS_PER_ROW = 6
_NEW_MATCH_WINDOW = 60  # secondes pendant lesquelles un match clignote
_PODIUM_LINE_PX = 52  # hauteur d'une ligne « 🥇 Équipe » du podium


def public_window_url(page_url: str | None) -> str | None:
    """Adresse complète de l'écran public, seulement si l'app tourne sur ce PC."""
    if not page_url:
        return None
    parts = urlsplit(page_url)
    if parts.hostname not in ("127.0.0.1", "localhost", "::1"):
        return None  # jamais de navigateur lancé à la demande d'un autre poste
    return urlunsplit((parts.scheme, parts.netloc, parts.path or "/", f"{PUBLIC_QUERY_KEY}={PUBLIC_QUERY_VALUE}", ""))


def render_public_link(st) -> None:
    """Boutons vers l'écran public (vidéoprojecteur, second écran)."""
    help_text = ("Matchs en cours, prochains appelés et classement — lecture seule, "
                 "mis à jour automatiquement. À ouvrir en plein écran sur le projecteur.")
    with st.popover("📺 Écran public"):
        url = public_window_url(st.context.url)
        if url is not None:
            if st.button("Ouvrir dans une fenêtre ↗", key="open_public_window", help=help_text, type="primary"):
                from browser_window import open_in_window

                if open_in_window(url):
                    st.caption("Fenêtre ouverte : glissez-la sur le projecteur, puis F11 pour le plein écran.")
                else:
                    st.warning("Aucun navigateur trouvé pour ouvrir une fenêtre : utilisez l'onglet ci-dessous.")
        st.link_button(
            "Ouvrir dans un onglet ↗",
            f"?{PUBLIC_QUERY_KEY}={PUBLIC_QUERY_VALUE}",
            help=help_text,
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


def render_public_view(st) -> None:
    @st.fragment(run_every=REFRESH_SECONDS)
    def refresh() -> None:
        from state_persistence import available_state_files

        state_files = available_state_files()
        if not state_files:
            st.info("Aucun tournoi en cours pour l'instant.")
            return
        try:
            data = json.loads(state_files[0].read_text(encoding="utf-8"))
        except (OSError, ValueError):
            st.info("Mise à jour en cours…")
            return
        from team_formats import is_team_tournament_data

        if is_team_tournament_data(data):
            _render_team_tournament(st, data)
        elif "pool_schema_version" in data:
            _render_pool_tournament(st, data)
        elif "knockout_version" in data:
            _render_knockout_bracket(st, data)
        elif "schema_version" in data:
            _render_round_tournament(st, data)
        else:
            st.info("Ce type de tournoi n'a pas encore d'écran public.")
        st.caption(f"Mise à jour automatique toutes les {REFRESH_SECONDS} secondes.")

    refresh()



def _is_new(started_at: float | None) -> bool:
    """Vrai si le match a démarré il y a moins de `_NEW_MATCH_WINDOW` secondes."""
    import time
    return started_at is not None and (time.time() - started_at) < _NEW_MATCH_WINDOW


_CARDS_CSS = """
<style>
@keyframes pulse-red {
  0%,100% { border-color:#e74c3c; box-shadow:0 0 8px rgba(231,76,60,.5); }
  50%      { border-color:#ff0000; box-shadow:0 0 22px rgba(255,0,0,.9); }
}
.pub-card {
  border: 2px solid #ddd;
  border-radius: 8px;
  padding: 14px 18px;
  background: #fff;
  flex: 1;
  min-width: 160px;
}
.pub-card.blink {
  border: 3px solid #e74c3c;
  background: #fff8f8;
  animation: pulse-red 1.0s ease-in-out infinite;
}
.pub-card .court { font-size:.85rem; color:#555; font-weight:bold;
                   text-transform:uppercase; letter-spacing:1px; margin-bottom:6px; }
.pub-card.blink .court { color:#e74c3c; }
.pub-card .team  { font-size:1.15rem; font-weight:bold; line-height:1.5; }
.pub-card .vs    { color:#888; font-size:.85rem; }
.pub-wrap        { display:flex; gap:16px; flex-wrap:wrap; margin-top:4px; }
</style>"""


def _cards_html(items: list[tuple[str, str, str, bool]]) -> str:
    """Cartes HTML. items = (titre, équipe1, équipe2, blink).
    blink=True → bordure rouge clignotante (match venant de démarrer).
    """
    cards = ""
    for title, t1, t2, blink in items:
        cls = "pub-card blink" if blink else "pub-card"
        cards += (
            f'<div class="{cls}">'
            f'<div class="court">{escape(title)}</div>'
            f'<div class="team">{escape(t1)}</div>'
            f'<div class="vs">contre</div>'
            f'<div class="team">{escape(t2)}</div>'
            f"</div>"
        )
    return _CARDS_CSS + f'<div class="pub-wrap">{cards}</div>'


def _render_cards(st, items: list[tuple[str, str, str, bool]]) -> None:
    """Affiche les cartes de matchs, sauf s'il n'y en a aucune (st.html refuse un contenu vide)."""
    if items:
        st.html(_cards_html(items))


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
        st.subheader("Classement final")
        rows = [
            {key: value for key, value in row.items() if not key.startswith("_")}
            for row in standings_rows(tournament)
        ]
        render_ranking_table(st, rows)
        render_celebration(st, badminton=tournament.rules.sport == "badminton",
                           space_above=ranking_table_height(len(rows)))
        return
    _render_cards(st, [
        (
            f"Terrain {game.court} · {round_label(tournament, game.bracket, game.round)}",
            tournament.label(game.team1),
            tournament.label(game.team2),
            _is_new(game.started_at),
        )
        for game in games_on_court(tournament)
    ])
    st.subheader("Classement")
    render_ranking_table(st, [
        {key: value for key, value in row.items() if not key.startswith("_")}
        for row in standings_rows(tournament)
    ])
    waiting = games_waiting(tournament)
    if waiting:
        st.subheader("⬇️ Prochains appelés")
        _render_cards(st, [
            (f"Terrain {g.court}", tournament.label(g.team1), tournament.label(g.team2), False)
            for g in waiting[:2]
        ])


def _render_pool_tournament(st, data: dict) -> None:
    from state_persistence import load_pool_tournament_bytes
    import json

    try:
        tournament = load_pool_tournament_bytes(json.dumps(data).encode())
    except Exception:
        st.info("Impossible de lire l'état du tournoi par poules.")
        return

    from pool_ranking import rank_pool

    phase = tournament.current_phase or (tournament.phases[-1] if tournament.phases else None)
    st.title(public_title(tournament.name or "Tournoi par poules", tournament.date))

    if tournament.paused:
        st.warning("⏸️ Tournoi en pause")
        return

    if tournament.is_complete:
        from pool_ranking import final_rankings

        st.subheader("Classement final")
        podium = final_rankings(tournament)[:8]
        for standing in podium:
            medal = {1: "🥇", 2: "🥈", 3: "🥉"}.get(standing.rank, f"{standing.rank}.")
            st.markdown(f"### {medal} {standing.team.label()}")
        render_celebration(st, badminton=tournament.score_config.sport == "badminton",
                           space_above=_PODIUM_LINE_PX * len(podium))
        return

    if phase is None:
        return

    pending = [(pool, m) for pool in phase.pools for m in pool.matches if not m.is_played]
    min_round = min((m.round_number or 0) for _, m in pending) if pending else 0
    current = [(pool, m) for pool, m in pending if (m.round_number or 0) == min_round]
    next_up = [(pool, m) for pool, m in pending if (m.round_number or 0) == min_round + 1][:2]

    if current:
        st.subheader("Matchs en cours")
        _render_cards(st, [
            (f"Terrain {m.court} · {pool.name}", m.team1.label(), m.team2.label(), False)
            for pool, m in sorted(current, key=lambda x: x[1].court or 0)
        ])

    st.subheader("Classements")
    for pool in phase.pools:
        st.markdown(f"**{pool.name}**")
        standings = rank_pool(pool)
        render_ranking_table(st, [
            {"#": i + 1, "Équipe": s.team.label(), "V": s.wins, "D": s.losses, "+/-": s.point_diff}
            for i, s in enumerate(standings)
        ])

    if next_up:
        st.subheader("⬇️ Prochains appelés")
        _render_cards(st, [
            (f"Terrain {m.court} · {pool.name}", m.team1.label(), m.team2.label(), False)
            for pool, m in sorted(next_up, key=lambda x: x[1].court or 0)
        ])


def _render_knockout_bracket(st, data: dict) -> None:
    try:
        from knockout_workflow import final_result
        from state_persistence import knockout_bracket_from_dict
        bracket = knockout_bracket_from_dict(data)
    except Exception:
        st.info("Impossible de lire l'état du tableau éliminatoire.")
        return

    st.title(public_title(bracket.name or "Tableau éliminatoire", bracket.date))

    if bracket.paused:
        st.warning("⏸️ Tournoi en pause")
        return

    if bracket.is_complete:
        st.subheader("Podium")
        result = final_result(bracket)
        for medal, key in [("🥇", "winner"), ("🥈", "runner_up"), ("🥉", "third")]:
            team = result.get(key)
            if team:
                st.markdown(f"### {medal} {team.label}")
        render_celebration(st, space_above=_PODIUM_LINE_PX * 3)
        return

    from knockout_workflow import next_pending_matches
    pending = next_pending_matches(bracket)
    rnd_name = bracket.current_round.name if bracket.current_round else ""
    if pending:
        st.subheader(rnd_name)
        _render_cards(st, [
            (
                f"Match {m.position}",
                m.team1.label if m.team1 else "?",
                m.team2.label if m.team2 else "?",
                False,
            )
            for m in pending
        ])


def _render_round_tournament(st, data: dict) -> None:
    from state_persistence import streamlit_state_from_dict

    state = streamlit_state_from_dict(data)
    tournament = state["tournament"]
    st.title(public_title(tournament.name, tournament.date))
    if _round_tournament_finished(tournament, state):
        st.subheader("Classement final")
        _render_round_ranking(st, tournament, state["ranking"])
        render_celebration(st, badminton=tournament.mode == "badminton",
                           space_above=ranking_table_height(len(state["ranking"])))
        return

    from badminton_continuous import is_continuous

    if is_continuous(tournament):
        _render_continuous_courts(st, tournament)
    else:
        current = tournament.rounds[len(state["played_rounds"])]
        st.subheader(f"Manche {current.number}")
        _render_cards(st, [
            (match.game or f"Terrain {match.court or index}", str(match.team1), str(match.team2), False)
            for index, match in enumerate(current.matches, start=1)
        ])
        resting = [player.name for player in current.resting_players]
        if resting:
            st.caption("Au repos : " + ", ".join(resting))
    st.subheader("Classement")
    _render_round_ranking(st, tournament, state["ranking"])


def _round_tournament_finished(tournament, state: dict) -> bool:
    """Badminton ou jeux insolites : plus aucun match à jouer.

    Rotation continue : une égalité de matchs atteinte n'est pas forcément la fin
    (phase finale, ou nouvelle égalité) ; l'organisateur choisit « Terminer le tournoi ».
    """
    from badminton_continuous import is_continuous, ongoing_matches, propose_match, target_reached

    if not is_continuous(tournament):
        return len(state["played_rounds"]) >= len(tournament.rounds)
    if ongoing_matches(tournament):
        return False
    if tournament.closed:
        return True
    return not target_reached(tournament) and propose_match(tournament, 1) is None


def _render_continuous_courts(st, tournament) -> None:
    """Rotation continue : terrains occupés puis les deux prochains matchs appelés."""
    from badminton_continuous import (
        court_game,
        final_phase_progress,
        final_round_plan,
        in_final_phase,
        ongoing_matches,
        propose_match,
    )

    workshops = tournament.mode == "jeux_insolites"
    ongoing = sorted(ongoing_matches(tournament).items())
    st.subheader("Ateliers en cours" if workshops else "Matchs en cours")
    _render_cards(st, [
        (
            f"{court_game(tournament, court)} (atelier {court})" if workshops else f"Terrain {court}",
            str(rnd.matches[0].team1),
            str(rnd.matches[0].team2),
            _is_new(rnd.started_at),
        )
        for court, rnd in ongoing
    ])
    if in_final_phase(tournament):
        current, total = final_phase_progress(tournament)
        st.caption(f"🏆 Phase finale · manche {current}/{total} : groupes de voisins au classement")
        plan = final_round_plan(tournament)
        if plan:
            st.subheader("⬇️ Manche suivante")
            _render_cards(st, [(f"Terrain {match.court}", str(match.team1), str(match.team2), False) for match in plan])
        return
    next_matches: list[tuple[str, str, str, bool]] = []
    excluded: set[int] = set()
    for label in ("Prochain match", "Match suivant"):
        proposal = propose_match(tournament, 1, excluded_ids=excluded)
        if proposal is None:
            break
        next_matches.append((label, str(proposal.team1), str(proposal.team2), False))
        excluded |= set(proposal.team1.ids()) | set(proposal.team2.ids())
    if next_matches:
        st.subheader("⬇️ Prochains appelés")
        _render_cards(st, next_matches)


def _render_round_ranking(st, tournament, ranking: list[dict]) -> None:
    render_ranking_table(st, ranking)
    if tournament.mode != "jeux_insolites":
        st.caption(
            "Départage : 1. Victoires · 2. Difficulté du parcours (% de victoires des adversaires) · "
            "3. Force des partenaires (% de victoires des partenaires) · 4. Défaites · 5. Alphabétique"
        )
