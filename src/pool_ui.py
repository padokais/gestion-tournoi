"""Interface Streamlit du mode tournoi par poules."""

from __future__ import annotations

from pool_models import ScoreConfig
from pool_ranking import final_rankings, rank_pool
from pool_workflow import (
    advance_to_next_phase,
    can_advance,
    create_pool_tournament,
    reset_match_score,
    submit_match_score,
)
from state_persistence import save_pool_tournament


def render_pool_configuration_form(st) -> None:
    """Formulaire de création d'un tournoi par poules."""
    st.divider()
    st.subheader("Informations générales")
    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Nom du tournoi", key="pool_config_name")
        tournament_date = st.date_input("Date", key="pool_config_date", format="DD/MM/YYYY")
    with col2:
        courts = st.number_input("Nombre de terrains", min_value=1, step=1, key="pool_config_courts")
        pool_count = st.number_input(
            "Nombre de poules (phase 1)",
            min_value=1,
            max_value=int(courts),
            step=1,
            key="pool_config_pool_count",
        )

    st.divider()
    st.subheader("Équipes")
    st.caption("Saisissez les équipes : un nom optionnel, puis les deux joueurs.")

    team_count = st.number_input("Nombre d'équipes", min_value=2, step=1, key="pool_config_team_count", value=4)
    teams_input: list[dict] = []
    valid = True
    for i in range(int(team_count)):
        c1, c2, c3 = st.columns([2, 2, 2])
        with c1:
            p1 = st.text_input(f"Joueur 1 — Éq. {i + 1}", key=f"pool_p1_{i}")
        with c2:
            p2 = st.text_input(f"Joueur 2 — Éq. {i + 1}", key=f"pool_p2_{i}")
        with c3:
            tname = st.text_input("Nom d'équipe (optionnel)", key=f"pool_tname_{i}", label_visibility="visible")
        if not p1.strip() or not p2.strip():
            valid = False
        teams_input.append({"player1": p1.strip(), "player2": p2.strip(), "name": tname.strip() or None})

    st.divider()
    st.subheader("Règles du score")
    score_col1, score_col2, score_col3 = st.columns(3)
    with score_col1:
        target = st.number_input("Score cible", min_value=1, value=15, key="pool_score_target")
    with score_col2:
        min_lead = st.number_input("Écart minimum", min_value=1, value=2, key="pool_score_lead")
    with score_col3:
        max_score = st.number_input("Score maximum", min_value=int(target), value=21, key="pool_score_max")

    st.divider()
    st.subheader("Phase 2")
    teams_advancing = st.number_input(
        "Équipes qualifiées par poule",
        min_value=1,
        max_value=max(1, int(team_count) // int(pool_count)),
        value=min(2, max(1, int(team_count) // int(pool_count))),
        step=1,
        key="pool_config_advancing",
    )
    from pool_generator import phase2_options as _p2_options
    options = _p2_options(int(team_count), int(pool_count), int(teams_advancing))
    if options:
        p2_labels = [o["label"] for o in options]
        p2_choice = st.radio("Organisation de la phase 2", options=p2_labels, key="pool_config_phase2")
        p2_pool_count = options[p2_labels.index(p2_choice)]["pool_count"]
    else:
        st.info("Pas assez d'équipes qualifiées pour organiser une phase 2.")
        p2_pool_count = 1

    st.divider()
    # Téléchargement de la configuration en YAML
    if valid:
        import yaml as _yaml
        yaml_teams = [
            ({"joueur1": t["player1"], "joueur2": t["player2"], "nom": t["name"]}
             if t["name"] else {"joueur1": t["player1"], "joueur2": t["player2"]})
            for t in teams_input
        ]
        yaml_data = {
            "tournoi": {
                "mode": "poules",
                "nom": name or "",
                "date": tournament_date.isoformat(),
                "terrains": int(courts),
                "poules": int(pool_count),
                "equipes_qualifiees": int(teams_advancing),
                "score_cible": int(target),
                "ecart_min": int(min_lead),
                "score_max": int(max_score),
            },
            "equipes": yaml_teams,
        }
        yaml_str = _yaml.dump(yaml_data, allow_unicode=True, default_flow_style=False, sort_keys=False)
        fname = f"{(name or 'tournoi_poules').replace(' ', '_')}.yaml"
        st.download_button(
            "💾 Télécharger la configuration (YAML)",
            data=yaml_str.encode("utf-8"),
            file_name=fname,
            mime="text/yaml",
            key="pool_download_yaml",
        )

    if not valid:
        st.warning("Veuillez remplir tous les joueurs des équipes.")
    elif st.button("Lancer le tournoi par poules", type="primary", use_container_width=True, key="pool_launch"):
        try:
            tournament = create_pool_tournament(
                teams_input=teams_input,
                courts=int(courts),
                pool_count=int(pool_count),
                teams_advancing_per_pool=int(teams_advancing),
                phase2_pool_count=p2_pool_count,
                score_config=ScoreConfig(
                    target=int(target),
                    min_lead=int(min_lead),
                    max_score=int(max_score),
                ),
                name=name or None,
                date=tournament_date.isoformat(),
            )
            st.session_state.pool_tournament = tournament
            st.rerun()
        except Exception as e:
            st.error(str(e))


def render_pool_app(st, tournament) -> None:
    """Interface principale pour un tournoi par poules en cours."""
    name = tournament.name or "Tournoi par poules"
    st.header(name)

    btn_col1, btn_col2, btn_col3, btn_col4, btn_col5 = st.columns([2, 2, 2, 2, 2])
    with btn_col1:
        if st.button("← Nouveau tournoi", key="pool_new_tournament"):
            st.session_state.pop("pool_tournament", None)
            st.rerun()
    with btn_col2:
        if st.button("💾 Sauvegarder", key="pool_save"):
            try:
                path = save_pool_tournament(tournament)
                st.success(f"Sauvegardé : {path.name}")
            except Exception as e:
                st.error(str(e))
    with btn_col3:
        try:
            from pool_excel_export import export_pool_tournament_to_bytes
            xlsx_bytes = export_pool_tournament_to_bytes(tournament)
            fname = f"{(tournament.name or 'tournoi_poules').replace(' ', '_')}.xlsx"
            st.download_button(
                "📥 Exporter Excel",
                data=xlsx_bytes,
                file_name=fname,
                mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                key="pool_export_excel",
            )
        except Exception as e:
            st.caption(f"Export indisponible : {e}")
    with btn_col4:
        try:
            from html_export import export_pool_tournament_to_html
            html_str = export_pool_tournament_to_html(tournament)
            fname_html = f"{(tournament.name or 'tournoi_poules').replace(' ', '_')}.html"
            st.download_button(
                "🖨️ Exporter HTML",
                data=html_str.encode("utf-8"),
                file_name=fname_html,
                mime="text/html",
                key="pool_export_html",
            )
        except Exception as e:
            st.caption(f"Export HTML indisponible : {e}")
    with btn_col5:
        pause_label = "▶️ Reprendre" if tournament.paused else "⏸️ Pause"
        if st.button(pause_label, key="pool_pause"):
            tournament.paused = not tournament.paused
            _autosave(tournament)
            st.rerun()

    if tournament.paused:
        st.warning("⏸️ Tournoi en pause — les matchs sont suspendus.")
        return

    phase = tournament.current_phase
    phase_number = phase.number if phase else len(tournament.phases)

    # Bandeau de progression
    active_phase = tournament.current_phase or tournament.phases[phase_number - 1]
    total_matches = sum(len(pool.matches) for pool in active_phase.pools)
    played_matches = sum(1 for pool in active_phase.pools for m in pool.matches if m.is_played)
    pct = int(played_matches / total_matches * 100) if total_matches else 0
    st.success(
        f"Phase {phase_number} · "
        f"{len(tournament.teams)} équipes · "
        f"{tournament.courts} terrain(s) · "
        f"{played_matches}/{total_matches} matchs ({pct} %)"
    )

    # Tournoi clos : classement final uniquement
    if tournament.is_complete:
        tabs = st.tabs(["Classement final", "Classements par poule"])
        with tabs[0]:
            _render_final_standings(st, tournament)
        with tabs[1]:
            _render_pool_standings_all(st, phase_number, tournament)
        _render_pool_report(st, tournament)
        return

    # Vue organisateur : prochains matchs par terrain
    _render_organizer_view(st, tournament)

    phase = tournament.current_phase or tournament.phases[phase_number - 1]
    if len(phase.pools) <= 4:
        cols = st.columns(len(phase.pools))
        for col, pool in zip(cols, phase.pools):
            with col:
                st.subheader(pool.name)
                _render_pool_tab(st, tournament, pool)
    else:
        tabs = st.tabs([pool.name for pool in phase.pools])
        for tab, pool in zip(tabs, phase.pools):
            with tab:
                _render_pool_tab(st, tournament, pool)

    # Boutons de fin de phase
    if can_advance(tournament):
        st.divider()
        st.success("Tous les matchs de cette phase sont terminés !")
        from pool_generator import phase2_options as _p2_opts
        last_phase = tournament.phases[-1]
        options = _p2_opts(
            len(tournament.teams),
            len(last_phase.pools),
            last_phase.teams_advancing_per_pool,
        )
        col_next, col_end = st.columns(2)
        with col_end:
            if st.button("Terminer le tournoi ici", key="pool_finish"):
                tournament.finished = True
                st.rerun()
        if options:
            p2_labels = [o["label"] for o in options]
            p2_choice = st.radio("Organisation de la phase suivante", options=p2_labels, key="pool_phase2_choice")
            p2_pool_count = options[p2_labels.index(p2_choice)]["pool_count"]
            with col_next:
                if st.button("Passer à la phase suivante", type="primary", key="pool_advance"):
                    advance_to_next_phase(tournament, phase2_pool_count=p2_pool_count)
                    st.rerun()

    # Résultats des phases précédentes
    if len(tournament.phases) > 1:
        for prev_phase in tournament.phases[:-1]:
            with st.expander(f"Résultats Phase {prev_phase.number}", expanded=False):
                _render_pool_standings_all(st, prev_phase.number, tournament)
    _render_pool_report(st, tournament)


def _render_pool_report(st, tournament) -> None:
    from report_ui import render_report_section
    from tournament_report import report_from_pools

    render_report_section(st, lambda: report_from_pools(tournament), key="pool_report")


def _render_organizer_view(st, tournament) -> None:
    """Bandeau compact : terrains en cours et prochains matchs à appeler."""
    phase = tournament.current_phase
    if phase is None:
        return

    all_matches = [m for pool in phase.pools for m in pool.matches]
    pending = [m for m in all_matches if not m.is_played]
    if not pending:
        return

    # Round actif = round_number le plus bas parmi les matchs non joués
    min_round = min((m.round_number or 0) for m in pending)
    current_round = [m for m in pending if (m.round_number or 0) == min_round]
    next_round_num = min_round + 1
    next_round = [m for m in pending if (m.round_number or 0) == next_round_num]

    with st.expander(f"🎯 Organisateur — Tour {min_round} en cours ({len(current_round)} match(s))", expanded=True):
        # Matchs en cours, triés par terrain
        cols = st.columns(min(len(current_round), 4))
        for col, match in zip(cols, sorted(current_round, key=lambda m: m.court or 0)):
            with col:
                pool_name = next(
                    (pool.name for pool in phase.pools if match in pool.matches), ""
                )
                st.markdown(
                    f"**T{match.court}** · *{pool_name}*  \n"
                    f"{match.team1.label()}  \n"
                    f"vs  \n"
                    f"{match.team2.label()}"
                )
        if next_round:
            st.caption(
                f"Prochains (tour {next_round_num}) : "
                + " · ".join(
                    f"T{m.court} {m.team1.label()} / {m.team2.label()}"
                    for m in sorted(next_round, key=lambda m: m.court or 0)
                )
            )


def _render_pool_tab(st, tournament, pool) -> None:
    """Colonne d'une poule : matchs groupés par tour + classement."""
    st.caption(tournament.score_config.validation_hint())

    # Groupe les matchs par numéro de tour
    from collections import defaultdict
    rounds: dict[int, list] = defaultdict(list)
    for match in pool.matches:
        key = match.round_number if match.round_number is not None else 0
        rounds[key].append(match)

    for round_num in sorted(rounds):
        round_matches = rounds[round_num]
        all_played = all(m.is_played for m in round_matches)
        label = f"Tour {round_num}" if round_num > 0 else "Matchs"
        courts_str = ", ".join(f"T{m.court}" for m in round_matches)
        icon = "✅" if all_played else ("🔜" if any(m.is_played for m in round_matches) else "⏳")
        with st.expander(f"{icon} {label} — {courts_str}", expanded=not all_played):
            for match in round_matches:
                _render_single_match(st, tournament, match)

    st.divider()
    # Classement de la poule en bas de l'onglet
    st.markdown("**Classement**")
    standings = rank_pool(pool)
    _render_standings_table(st, standings)


def _render_single_match(st, tournament, match) -> None:
    """Affiche un match unique avec saisie ou résultat."""
    if match.is_played:
        col1, col2 = st.columns([6, 1])
        with col1:
            st.write(
                f"✅ **{match.team1.label()}** {match.score1} — "
                f"{match.score2} **{match.team2.label()}**"
                f" &nbsp; _(Terrain {match.court})_"
            )
        with col2:
            if st.button("✏️", key=f"pool_edit_{match.id}", help="Modifier le score"):
                reset_match_score(tournament, match.id)
                _autosave(tournament)
                st.rerun()
    else:
        st.markdown(
            f"🏸 **{match.team1.label()}** vs **{match.team2.label()}**"
            f" &nbsp; — &nbsp; Terrain {match.court}"
        )
        col1, col2, col3 = st.columns([3, 3, 2])
        with col1:
            s1 = st.number_input(
                match.team1.label(), min_value=0, step=1,
                key=f"pool_s1_{match.id}",
            )
        with col2:
            s2 = st.number_input(
                match.team2.label(), min_value=0, step=1,
                key=f"pool_s2_{match.id}",
            )
        with col3:
            st.write("")
            if st.button("Valider", key=f"pool_submit_{match.id}", type="primary"):
                error = submit_match_score(tournament, match.id, int(s1), int(s2))
                if error:
                    st.error(error)
                else:
                    _autosave(tournament)
                    st.rerun()


def _render_standings_table(st, standings) -> None:
    """Affiche un classement sous forme de tableau HTML simple (sans pyarrow)."""
    headers = ["Rang", "Équipe", "V", "D", "+/-", "Pts +", "Pts -"]
    rows = [
        [i + 1, s.team.label(), s.wins, s.losses, s.point_diff, s.points_for, s.points_against]
        for i, s in enumerate(standings)
    ]
    html = "<table style='width:100%;border-collapse:collapse'>"
    html += "<tr>" + "".join(f"<th style='border:1px solid #ddd;padding:6px;background:#f0f2f6'>{h}</th>" for h in headers) + "</tr>"
    for row in rows:
        html += "<tr>" + "".join(f"<td style='border:1px solid #ddd;padding:6px;text-align:center'>{v}</td>" for v in row) + "</tr>"
    html += "</table>"
    st.html(html)


def _render_pool_standings_all(st, phase_number: int, tournament) -> None:
    """Affiche le classement de toutes les poules d'une phase."""
    phase = None
    for p in tournament.phases:
        if p.number == phase_number:
            phase = p
            break
    if phase is None:
        return

    for pool in phase.pools:
        st.subheader(pool.name)
        _render_standings_table(st, rank_pool(pool))


def _render_final_standings(st, tournament) -> None:
    """Affiche le classement final du tournoi."""
    st.subheader("Classement final")
    standings = final_rankings(tournament)
    headers = ["Rang", "Équipe", "Poule finale", "V", "D", "+/-"]
    rows = [
        [s.rank, s.team.label(), s.pool_name, s.wins, s.losses, s.point_diff]
        for s in standings
    ]
    html = "<table style='width:100%;border-collapse:collapse'>"
    html += "<tr>" + "".join(f"<th style='border:1px solid #ddd;padding:6px;background:#f0f2f6'>{h}</th>" for h in headers) + "</tr>"
    for row in rows:
        html += "<tr>" + "".join(f"<td style='border:1px solid #ddd;padding:6px;text-align:center'>{v}</td>" for v in row) + "</tr>"
    html += "</table>"
    st.html(html)


def _autosave(tournament) -> None:
    """Sauvegarde silencieuse pour mettre à jour l'écran public."""
    try:
        save_pool_tournament(tournament)
    except Exception:
        pass
