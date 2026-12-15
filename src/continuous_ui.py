"""Écran de la rotation continue (badminton, et jeux insolites par ateliers)."""

from __future__ import annotations

from collections import Counter

from badminton_continuous import (
    active_players,
    average_match_minutes,
    estimated_minutes,
    cancel_match,
    court_game,
    estimated_level_text,
    estimated_levels,
    extra_match_player_count,
    final_phase_options,
    final_phase_progress,
    final_round_plan,
    in_final_phase,
    leave_final_phase,
    start_final_phase,
    start_final_round,
    finished_match_counts,
    finished_rounds,
    finished_tournament,
    free_courts,
    launch_wait_reason,
    ongoing_matches,
    propose_match,
    record_result,
    remaining_matches_to_target,
    set_target,
    start_match,
    started_match_counts,
    target_options,
    target_reached,
    waiting_players,
)
from badminton_workflow import continuous_ranking_rows, export_continuous_tournament
from dynamic_tournament import TournamentState
from models import Match, Player, Team
from table_rendering import render_ranking_table
from two_vs_one import continuous_two_vs_one_players, suggested_solo, two_vs_one_match
from ui_components import MAX_CARDS_PER_ROW, render_match_card


def _auto_save(st) -> None:
    # Import différé : streamlit_app importe ce module.
    from streamlit_app import _auto_save_streamlit_state

    _auto_save_streamlit_state(st)


def _render_badminton_tiebreakers(st) -> None:
    from streamlit_app import _render_badminton_tiebreakers as render

    render(st)


def _render_badminton_export(st, configuration, **kwargs) -> None:
    from streamlit_app import _render_badminton_export as render

    render(st, configuration, **kwargs)


def render_continuous_app(st, tournament, configuration) -> None:
    sport = "jeux insolites" if tournament.mode == "jeux_insolites" else "badminton"
    st.header(f"Tournoi {sport} · rotation continue")
    from public_view import render_public_link

    render_public_link(st)
    ongoing = ongoing_matches(tournament)
    queue = waiting_players(tournament)
    match_counts = started_match_counts(tournament)
    finished_count = len(finished_rounds(tournament))

    average = average_match_minutes(tournament)
    duration = f" · ≈ **{round(average)} min** par match, appel et saisie compris" if average is not None else ""
    st.markdown(
        f"**{finished_count}** matchs terminés · **{len(ongoing)}** en cours · "
        f"**{len(queue)}** joueurs en attente · **{len(tournament.paused_players)}** en pause"
        + duration
    )
    _render_continuous_balance(st, tournament, ongoing)

    st.subheader("Ateliers" if tournament.mode == "jeux_insolites" else "Terrains")
    st.caption(
        "Choisissez l'équipe gagnante puis « Match terminé » : le match suivant "
        "démarre sur ce terrain dès qu'assez de joueurs sont prêts pour bien les brasser."
    )
    courts = list(range(1, (tournament.courts or 0) + 1))
    # Tous les terrains sur une ligne tant que possible, sinon deux lignes égales.
    rows_needed = -(-len(courts) // MAX_CARDS_PER_ROW)
    per_row = max(1, -(-len(courts) // max(rows_needed, 1)))
    proposed_ids: set[int] = set()
    for row_start in range(0, len(courts), per_row):
        columns = st.columns(per_row)
        for column, court in zip(columns, courts[row_start:row_start + per_row]):
            with column:
                if court in ongoing:
                    _render_continuous_ongoing_match(st, tournament, ongoing[court])
                else:
                    proposed_ids |= _render_continuous_free_court(
                        st,
                        tournament,
                        court,
                        queue,
                        proposed_ids,
                        match_counts,
                    )

    notice = st.session_state.pop("continuous_notice", None)
    if notice:
        st.success(notice)

    _col_q, _col_p, _col_h = st.columns(3)
    with _col_q:
        _render_continuous_queue(st, queue, match_counts)
    with _col_p:
        _render_continuous_pauses(st, tournament)
    with _col_h:
        _render_player_history(st, tournament)
    _render_continuous_corrections(st, tournament)
    _render_estimated_levels(st, tournament)

    st.subheader("Classement")
    if tournament.mode == "badminton":
        _render_badminton_tiebreakers(st)
    render_ranking_table(st, st.session_state.ranking)
    _render_badminton_export(
        st,
        configuration,
        disabled=finished_count == 0,
        export=lambda output_path: export_continuous_tournament(tournament, output_path),
    )
    from streamlit_app import _render_round_report

    _render_round_report(st, tournament, key="continuous_report")


def _render_continuous_ongoing_match(st, tournament, rnd) -> None:
    match = rnd.matches[0]
    winner = render_match_card(
        st,
        f"{_court_title(tournament, match.court)} · match n°{rnd.number}",
        match.team1,
        match.team2,
        result_key=f"continuous_winner_{rnd.number}",
        compact=True,
    )
    validate_column, cancel_column = st.columns([3, 2])
    if validate_column.button(
        "Match terminé",
        key=f"continuous_validate_{rnd.number}",
        type="primary",
        disabled=winner is None,
        use_container_width=True,
    ):
        record_result(tournament, rnd.number, winner)
        _start_waiting_courts(st, tournament, match.court)
        refresh_continuous_state(st)
        st.rerun()
    if cancel_column.button(
        "Annuler",
        help="Annuler ce match : les joueurs retournent dans la file d'attente.",
        key=f"continuous_cancel_{rnd.number}",
        use_container_width=True,
    ):
        cancel_match(tournament, rnd.number)
        refresh_continuous_state(st)
        st.rerun()
    _render_game_rule(st, tournament, match.court)


def _render_game_rule(st, tournament, court: int) -> None:
    """Jeux insolites : règle de l'atelier, à rappeler aux joueurs appelés."""
    if tournament.mode != "jeux_insolites":
        return
    from game_catalog import formatted_game_rule

    game = court_game(tournament, court)
    with st.popover("Règle du jeu", use_container_width=True):
        st.markdown(formatted_game_rule(game, tournament.game_rules.get(game)).replace("\n", "  \n"))


def _start_waiting_courts(st, tournament, freed_court: int) -> None:
    """Relance le terrain libéré, puis les terrains en attente, tant que le brassage le permet."""
    reason = launch_wait_reason(tournament)
    if reason is not None:
        st.session_state.continuous_notice = f"{_court_title(tournament, freed_court)} libéré, {reason}."
        return
    if in_final_phase(tournament):
        rounds = start_final_round(tournament)
        if rounds:
            st.session_state.continuous_notice = _final_round_notice(tournament, rounds)
        return
    notices = []
    courts = [freed_court] + [court for court in free_courts(tournament) if court != freed_court]
    for court in courts:
        if launch_wait_reason(tournament) is not None:
            break
        _start_next_continuous_match(st, tournament, court)
        notices.append(st.session_state.pop("continuous_notice", ""))
    st.session_state.continuous_notice = "  \n".join(notice for notice in notices if notice)


def _start_next_continuous_match(st, tournament, court: int) -> None:
    proposal = propose_match(tournament, court)
    if proposal is None:
        st.session_state.continuous_notice = (
            f"{_court_title(tournament, court)} libéré : aucun match à lancer."
        )
        return
    start_match(tournament, proposal)
    st.session_state.continuous_notice = (
        f"{_court_title(tournament, court)} : appelez {proposal.team1} contre {proposal.team2}."
    )


def _render_continuous_free_court(
    st,
    tournament,
    court: int,
    queue: list[Player],
    excluded_ids: set[int],
    match_counts: Counter,
) -> set[int]:
    if in_final_phase(tournament):
        _render_final_free_court(st, tournament, court)
        return set()
    skips = st.session_state.setdefault("continuous_skips", {})
    proposal = propose_match(tournament, court, excluded_ids, skips.get(court, 0))
    wait_reason = launch_wait_reason(tournament)
    with st.container(border=True):
        st.markdown(f"**{_court_title(tournament, court)}** · libre")
        if wait_reason is not None and proposal is not None:
            st.caption(f"⏳ {wait_reason[0].upper()}{wait_reason[1:]}, pour mieux brasser les joueurs.")
        if proposal is None:
            trio = continuous_two_vs_one_players(tournament, excluded_ids)
            if trio is not None:
                return _render_continuous_two_vs_one(st, tournament, court, trio)
            if target_reached(tournament):
                st.info("Égalité atteinte : choisissez la suite au-dessus des terrains.")
            elif tournament.target_matches is not None:
                st.info("Rien à lancer ici : le tournoi se termine sur les autres terrains.")
            else:
                st.info("Pas assez de joueurs disponibles pour lancer un match.")
            return set()

        players_by_id = {player.id: player for player in tournament.players}
        options = [player.id for player in queue]
        proposed_ids = list(proposal.team1.ids() + proposal.team2.ids())
        signature_key = f"continuous_proposal_{court}"
        slot_keys = [f"continuous_slot_{court}_{slot}" for slot in range(4)]
        if st.session_state.get(signature_key) != proposed_ids:
            st.session_state[signature_key] = proposed_ids
            for slot_key, player_id in zip(slot_keys, proposed_ids):
                st.session_state[slot_key] = player_id
        for slot_key, player_id in zip(slot_keys, proposed_ids):
            if st.session_state.get(slot_key) not in options:
                st.session_state[slot_key] = player_id

        selected_ids = [st.session_state[slot_key] for slot_key in slot_keys]
        st.markdown(
            "**Éq. A** · "
            + " + ".join(players_by_id[player_id].name for player_id in selected_ids[:2])
            + "  \n**Éq. B** · "
            + " + ".join(players_by_id[player_id].name for player_id in selected_ids[2:])
        )
        start_column, change_column = st.columns([3, 2])
        start_clicked = start_column.button(
            "Lancer quand même" if wait_reason is not None else "Lancer",
            key=f"continuous_start_{court}",
            type="secondary" if wait_reason is not None else "primary",
            use_container_width=True,
        )
        with change_column.popover("Changer", use_container_width=True):
            selected_ids = _render_continuous_player_choices(
                st, options, slot_keys, players_by_id, match_counts
            )
            if st.button(
                "Autre proposition",
                key=f"continuous_reroll_{court}",
                use_container_width=True,
            ):
                skips[court] = skips.get(court, 0) + 1
                st.rerun()

        if start_clicked:
            chosen = [players_by_id[player_id] for player_id in selected_ids]
            try:
                start_match(
                    tournament,
                    Match(
                        Team(chosen[0], chosen[1]),
                        Team(chosen[2], chosen[3]),
                        game=court_game(tournament, court),
                        court=court,
                    ),
                )
            except ValueError as error:
                st.error(str(error))
            else:
                skips.pop(court, None)
                st.session_state.continuous_notice = (
                    f"{_court_title(tournament, court)} : appelez {chosen[0].name} + {chosen[1].name} "
                    f"contre {chosen[2].name} + {chosen[3].name}."
                )
                refresh_continuous_state(st)
                st.rerun()
    return set(selected_ids)


def _render_final_free_court(st, tournament, court: int) -> None:
    """Phase finale : la manche se lance d'un bloc, groupes faits sur le classement du moment."""
    with st.container(border=True):
        st.markdown(f"**{_court_title(tournament, court)}** · libre")
        if ongoing_matches(tournament):
            st.caption("⏳ La manche finale suivante démarre quand tous les matchs sont terminés.")
            return
        match = next((match for match in final_round_plan(tournament) if match.court == court), None)
        if match is None:
            st.info("Pas de match sur ce terrain pour cette manche.")
            return
        st.markdown(f"**Éq. A** · {match.team1}  \n**Éq. B** · {match.team2}")
        if st.button("Lancer la manche", key=f"continuous_final_round_{court}", type="primary",
                     use_container_width=True):
            rounds = start_final_round(tournament)
            st.session_state.continuous_notice = _final_round_notice(tournament, rounds)
            refresh_continuous_state(st)
            st.rerun()


def _render_continuous_two_vs_one(st, tournament, court: int, trio: list[Player]) -> set[int]:
    """Trois joueurs en attente et ce terrain libre : ils attendent ou jouent un 2 contre 1."""
    names = {player.id: player.name for player in trio}
    st.caption("3 joueurs attendent : " + ", ".join(names.values()) + ". Ils attendent, ou 2 contre 1 ?")
    solo_id = st.selectbox(
        "Joue seul",
        options=list(names),
        index=trio.index(suggested_solo(tournament, trio)),
        format_func=names.get,
        key=f"continuous_solo_{court}",
    )
    if st.button("Lancer le 2 contre 1", key=f"continuous_two_vs_one_{court}", use_container_width=True):
        match = two_vs_one_match(trio, solo_id, game=court_game(tournament, court), court=court)
        start_match(tournament, match)
        st.session_state.continuous_notice = (
            f"{_court_title(tournament, court)} : appelez {match.team1} contre {match.team2}."
        )
        refresh_continuous_state(st)
        st.rerun()
    return set(names)


def _court_title(tournament, court: int) -> str:
    if tournament.mode == "jeux_insolites":
        return f"{court_game(tournament, court)} (atelier {court})"
    return f"Terrain {court}"


def _render_continuous_player_choices(
    st,
    options: list[int],
    slot_keys: list[str],
    players_by_id: dict,
    match_counts: Counter,
) -> list[int]:
    st.caption("Remplacez un joueur absent ou indisponible. (n) = matchs joués.")
    selected_ids = []
    for team_index in range(2):
        team_label = "Équipe A" if team_index == 0 else "Équipe B"
        for slot in range(2):
            selected_ids.append(st.selectbox(
                f"{team_label} · joueur {slot + 1}",
                options=options,
                format_func=lambda player_id: (
                    f"{players_by_id[player_id].name} ({match_counts[player_id]})"
                ),
                key=slot_keys[team_index * 2 + slot],
            ))
    return selected_ids


def _render_continuous_balance(st, tournament, ongoing: dict) -> None:
    players = active_players(tournament)
    if not players:
        return
    finished = finished_match_counts(tournament)
    lowest = min(finished[player.id] for player in players)
    highest = max(finished[player.id] for player in players)
    target = tournament.target_matches

    extra_players = extra_match_player_count(tournament)
    if target is not None and target_reached(tournament):
        extra_text = (
            f" {extra_players} joueur(s) en ont joué {target + 1} pour compléter le dernier match."
            if extra_players
            else ""
        )
        if tournament.closed:
            st.success("Tournoi terminé : le classement final et le bilan PDF sont ci-dessous.")
            if in_final_phase(tournament):
                return  # fin de la phase finale : rien d'autre à proposer
            if st.button("Reprendre le tournoi", key="continuous_reopen"):
                tournament.closed = False
                refresh_continuous_state(st)
                st.rerun()
            return
        st.success(f"Égalité atteinte : tous les joueurs ont joué {target} matchs.{extra_text}")
        _render_after_target_choices(st, tournament)
        return
    if in_final_phase(tournament):
        current, total = final_phase_progress(tournament)
        st.info(
            f"Phase finale : manche {current}/{total}, objectif {target} matchs par joueur. "
            "Groupes de 8 voisins au classement : 1er + 8e contre 2e + 7e, 3e + 6e contre 4e + 5e. "
            "La manche suivante démarre quand tous les matchs sont terminés."
        )
        if st.button("Abandonner la phase finale", key="continuous_final_leave",
                     help="Revenir à la rotation classique, sans objectif de fin."):
            leave_final_phase(tournament)
            refresh_continuous_state(st)
            st.rerun()
        return
    if target is not None:
        extra_text = (
            f" {extra_players} joueur(s) en joueront {target + 1} pour compléter le "
            "dernier match (un match occupe 4 places)."
            if extra_players
            else ""
        )
        st.info(
            f"Fin à égalité en cours : {target} matchs par joueur. "
            f"Encore {remaining_matches_to_target(tournament)} match(s) à lancer.{extra_text}"
        )
    elif lowest == highest and not ongoing:
        st.success(f"Équilibre : tous les joueurs ont joué {lowest} match(s).")
    else:
        behind = [player.name for player in players if finished[player.id] == lowest]
        behind_text = ", ".join(behind) if len(behind) <= 10 else f"{len(behind)} joueurs"
        st.info(
            f"Matchs terminés par joueur : de {lowest} à {highest}. "
            f"À {lowest} match(s) : {behind_text}."
        )

    with st.expander("Terminer la manche à égalité de matchs", expanded=target is not None):
        if target is not None:
            if st.button("Annuler l'objectif", key="continuous_target_clear"):
                set_target(tournament, None)
                refresh_continuous_state(st)
                st.rerun()
            return
        _render_continuous_target_choices(st, tournament)


def _render_after_target_choices(st, tournament) -> None:
    """Égalité atteinte : phase finale, fin du tournoi ou retour à la rotation classique."""
    final_column, finish_column, classic_column = st.columns(3)
    if tournament.mode == "badminton":
        with final_column:
            _render_final_phase_choice(st, tournament)
    with finish_column:
        st.caption("Le classement actuel devient le classement final.")
        if st.button("Terminer le tournoi", key="continuous_finish", use_container_width=True):
            tournament.closed = True
            refresh_continuous_state(st)
            st.rerun()
    with classic_column:
        st.caption("Reprendre la rotation habituelle, puis choisir une nouvelle égalité de matchs.")
        if st.button("Repartir en mode classique", key="continuous_classic", use_container_width=True):
            leave_final_phase(tournament)
            refresh_continuous_state(st)
            st.rerun()


def _render_final_phase_choice(st, tournament) -> None:
    options = {option["matches"]: option for option in final_phase_options(tournament)}
    matches = st.selectbox(
        "Matchs de phase finale",
        options=list(options),
        index=len(options) - 1,
        format_func=lambda count: f"{count} match(s) chacun",
        key="continuous_final_matches",
    )
    option = options[matches]
    detail = f"{option['remaining_matches']} matchs, par groupes de 8 voisins au classement."
    minutes = estimated_minutes(tournament, option["remaining_matches"])
    if minutes is not None:
        detail += f" Fin dans ≈ {_duration_text(minutes)}."
    if option["extra_players"]:
        detail += f" {option['extra_players']} joueur(s) avec un match de plus."
    st.caption(detail)
    if st.button("Passer en phase finale", key="continuous_final_start", type="primary",
                 use_container_width=True):
        rounds = start_final_phase(tournament, matches)
        st.session_state.continuous_notice = _final_round_notice(tournament, rounds)
        refresh_continuous_state(st)
        st.rerun()


def _final_round_notice(tournament, rounds) -> str:
    current, total = final_phase_progress(tournament)
    calls = "  \n".join(
        f"{_court_title(tournament, rnd.matches[0].court)} : {rnd.matches[0].team1} contre {rnd.matches[0].team2}"
        for rnd in rounds
    )
    return f"Phase finale, manche {current}/{total} : appelez  \n{calls}"


def _render_continuous_target_choices(st, tournament) -> None:
    options = target_options(tournament)
    st.caption(
        "Choisissez combien de matchs chaque joueur aura joués à la fin. Seuls les "
        "nombres donnant une égalité parfaite sont proposés. L'application ne lance "
        "plus que les matchs nécessaires, puis laisse les terrains libres."
    )
    if options[0]["extra_players"]:
        st.warning(
            "Égalité parfaite impossible avec les joueurs en pause : quelques joueurs "
            "feront un match de plus pour compléter le dernier match."
        )
    courts = tournament.courts or 1
    columns = st.columns(len(options))
    for index, (column, option) in enumerate(zip(columns, options)):
        if column.button(
            f"Tous à {option['target']} matchs",
            key=f"continuous_target_{option['target']}",
            type="primary" if index == 0 else "secondary",
            use_container_width=True,
        ):
            _set_continuous_target(st, tournament, option["target"])
        remaining = option["remaining_matches"]
        detail = (
            f"Encore {remaining} match(s) à lancer, environ {-(-remaining // courts)} "
            "par terrain."
        )
        minutes = estimated_minutes(tournament, remaining)
        if minutes is not None:
            detail += f" Fin dans ≈ {_duration_text(minutes)}."
        if option["extra_players"]:
            detail += f" {option['extra_players']} joueur(s) avec un match de plus."
        column.caption(detail)

    with st.popover("Autre nombre"):
        first_target = options[0]["target"]
        target_value = st.number_input(
            "Matchs par joueur",
            min_value=1,
            step=1,
            value=first_target,
            key=f"continuous_target_value_{first_target}",
        )
        if st.button("Valider", key="continuous_target_set"):
            _set_continuous_target(st, tournament, int(target_value))


def _duration_text(minutes: int) -> str:
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60:02d}"


def _set_continuous_target(st, tournament, target: int) -> None:
    try:
        set_target(tournament, target)
    except ValueError as error:
        st.error(str(error))
        return
    refresh_continuous_state(st)
    st.rerun()


def _render_continuous_queue(st, queue: list[Player], match_counts: Counter) -> None:
    with st.expander(f"File d'attente ({len(queue)} joueurs)"):
        if not queue:
            st.caption("Tous les joueurs disponibles sont sur un terrain.")
            return
        st.caption(
            "Priorité : le moins de matchs joués, puis l'attente la plus longue. "
            "Entre parenthèses : matchs joués."
        )
        st.markdown(" · ".join(
            f"{position}. {player.name} ({match_counts[player.id]})"
            for position, player in enumerate(queue, start=1)
        ))


def _render_continuous_pauses(st, tournament) -> None:
    players_by_id = {player.id: player for player in tournament.players}
    if "continuous_paused" not in st.session_state:
        st.session_state.continuous_paused = list(tournament.paused_players)

    def update_paused_players() -> None:
        tournament.paused_players = list(st.session_state.continuous_paused)
        refresh_continuous_state(st)

    with st.expander("Absences, blessures, retards : mettre des joueurs en pause"):
        st.caption(
            "Un joueur en pause n'est plus proposé. S'il est sur un terrain, "
            "il termine d'abord son match. Retirez-le de la liste quand il revient."
        )
        st.multiselect(
            "Joueurs en pause",
            options=list(players_by_id),
            format_func=lambda player_id: players_by_id[player_id].name,
            key="continuous_paused",
            on_change=update_paused_players,
        )


def _render_continuous_corrections(st, tournament) -> None:
    done = finished_rounds(tournament)
    if not done:
        return
    rounds_by_number = {rnd.number: rnd for rnd in done}
    with st.expander("Corriger un résultat"):
        number = st.selectbox(
            "Match",
            options=[rnd.number for rnd in reversed(done)],
            format_func=lambda value: (
                f"n°{value} · Terrain {rounds_by_number[value].matches[0].court} · "
                f"{rounds_by_number[value].matches[0]}"
            ),
            key="continuous_fix_match",
        )
        match = rounds_by_number[number].matches[0]
        winner = st.radio(
            "Gagnant",
            options=[1, 2],
            format_func=lambda value: (
                f"Équipe A ({match.team1})" if value == 1 else f"Équipe B ({match.team2})"
            ),
            index=match.winner - 1,
            key=f"continuous_fix_winner_{number}",
        )
        if st.button("Enregistrer la correction", key="continuous_fix_save"):
            record_result(tournament, number, winner)
            refresh_continuous_state(st)
            st.rerun()


def _render_estimated_levels(st, tournament) -> None:
    estimates = estimated_levels(tournament)
    if not estimates:
        return
    with st.expander(f"Niveaux estimés ({len(estimates)} joueurs sans niveau saisi)"):
        st.caption(
            "Partis intermédiaires, ils montent ou descendent selon leurs résultats, en tenant compte "
            "du niveau de leurs partenaires et adversaires. Les matchs suivants en tiennent compte. "
            "Les joueurs dont le niveau a été saisi ne bougent jamais."
        )
        st.markdown(" · ".join(f"{player.name} : {estimated_level_text(level)}" for player, level in estimates))


def player_history_rows(tournament, player_id: int) -> list[dict]:
    """Matchs d'un joueur, du plus récent au plus ancien."""
    rows = []
    for rnd in sorted(tournament.rounds, key=lambda r: r.number, reverse=True):
        match = rnd.matches[0]
        for side, team, other in ((1, match.team1, match.team2), (2, match.team2, match.team1)):
            if player_id not in team.ids():
                continue
            partner = next(p for p in team.players() if p.id != player_id)
            result = "En cours" if match.winner is None else ("Gagné" if match.winner == side else "Perdu")
            rows.append({
                "Match": rnd.number,
                "Lieu": _court_title(tournament, match.court),
                "Partenaire": partner.name,
                "Adversaires": str(other),
                "Résultat": result,
            })
    return rows


def _render_player_history(st, tournament) -> None:
    with st.expander("Historique d'un joueur"):
        players = {player.id: player.name for player in sorted(tournament.players, key=lambda p: p.name.lower())}
        player_id = st.selectbox(
            "Joueur",
            options=list(players),
            format_func=players.get,
            index=None,
            placeholder="Choisir un joueur",
            key="continuous_history_player",
        )
        if player_id is None:
            return
        rows = player_history_rows(tournament, player_id)
        if not rows:
            st.caption("Pas encore de match.")
            return
        wins = sum(row["Résultat"] == "Gagné" for row in rows)
        losses = sum(row["Résultat"] == "Perdu" for row in rows)
        st.caption(f"{len(rows)} match(s) : {wins} gagné(s), {losses} perdu(s).")
        render_ranking_table(st, rows)


def refresh_continuous_state(st) -> None:
    tournament = st.session_state.tournament
    state = TournamentState.from_tournament(finished_tournament(tournament))
    st.session_state.tournament_state = state
    st.session_state.results = dict(state.known_results)
    st.session_state.ranking = continuous_ranking_rows(tournament)
    _auto_save(st)


def clear_continuous_widgets(session_state) -> None:
    for key in list(session_state.keys()):
        if str(key).startswith("continuous_"):
            del session_state[key]
