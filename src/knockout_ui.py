"""Interface Streamlit du tableau à élimination directe."""
from __future__ import annotations

from pool_models import ScoreConfig

from knockout_workflow import (
    create_bracket,
    final_result,
    reset_match_score,
    submit_match_score,
)
from state_persistence import save_knockout_bracket


def render_knockout_configuration_form(st) -> None:
    """Formulaire de création d'un tableau éliminatoire."""
    st.divider()
    st.subheader("Informations générales")
    col1, col2 = st.columns(2)
    with col1:
        name = st.text_input("Nom du tournoi", key="ko_config_name")
        tournament_date = st.date_input("Date", key="ko_config_date", format="DD/MM/YYYY")
    with col2:
        courts = st.number_input("Nombre de terrains", min_value=1, step=1, value=2, key="ko_config_courts")
        with_third = st.checkbox("Match pour la 3e place", value=True, key="ko_config_third_place")

    st.divider()
    st.subheader("Équipes")
    st.caption("Saisissez les équipes dans l'ordre de tête de série (1re = favorite).")
    team_count = st.number_input("Nombre d'équipes", min_value=2, step=1, value=4, key="ko_config_team_count")

    teams_input: list[dict] = []
    valid = True
    for i in range(int(team_count)):
        c1, c2, c3 = st.columns([2, 2, 2])
        with c1:
            p1 = st.text_input(f"Joueur 1 — Éq. {i + 1}", key=f"ko_p1_{i}")
        with c2:
            p2 = st.text_input(f"Joueur 2 — Éq. {i + 1}", key=f"ko_p2_{i}")
        with c3:
            tname = st.text_input("Nom d'équipe (optionnel)", key=f"ko_tname_{i}", label_visibility="visible")
        if not p1.strip() or not p2.strip():
            valid = False
        label = tname.strip() or f"{p1.strip()} / {p2.strip()}"
        teams_input.append({"label": label})

    st.divider()
    st.subheader("Règles du score")
    sc1, sc2, sc3 = st.columns(3)
    with sc1:
        target = st.number_input("Score cible", min_value=1, value=15, key="ko_score_target")
    with sc2:
        min_lead = st.number_input("Écart minimum", min_value=1, value=2, key="ko_score_lead")
    with sc3:
        max_score = st.number_input("Score maximum", min_value=int(target), value=21, key="ko_score_max")

    st.divider()
    if not valid:
        st.warning("Veuillez remplir tous les joueurs des équipes.")
    elif st.button("Lancer le tableau éliminatoire", type="primary", use_container_width=True, key="ko_launch"):
        try:
            bracket = create_bracket(
                teams_input=teams_input,
                courts=int(courts),
                score_config=ScoreConfig(
                    target=int(target),
                    min_lead=int(min_lead),
                    max_score=int(max_score),
                ),
                name=name or None,
                date=tournament_date.isoformat(),
                with_third_place=bool(with_third),
            )
            st.session_state.knockout_bracket = bracket
            st.rerun()
        except Exception as e:
            st.error(str(e))


def render_knockout_app(st, bracket) -> None:
    """Interface principale pour un tableau éliminatoire en cours."""
    name = bracket.name or "Tableau éliminatoire"
    st.header(name)

    btn_col1, btn_col2, btn_col3, btn_col4 = st.columns([2, 2, 2, 2])
    with btn_col1:
        if st.button("← Nouveau tournoi", key="ko_new_tournament"):
            st.session_state.pop("knockout_bracket", None)
            st.rerun()
    with btn_col2:
        try:
            from html_export import export_knockout_bracket_to_html
            html_str = export_knockout_bracket_to_html(bracket)
            fname_html = f"{(bracket.name or 'tableau_eliminatoire').replace(' ', '_')}.html"
            st.download_button(
                "🖨️ Exporter HTML",
                data=html_str.encode("utf-8"),
                file_name=fname_html,
                mime="text/html",
                key="ko_export_html",
            )
        except Exception as e:
            st.caption(f"Export HTML indisponible : {e}")
    with btn_col3:
        pause_label = "▶️ Reprendre" if bracket.paused else "⏸️ Pause"
        if st.button(pause_label, key="ko_pause"):
            bracket.paused = not bracket.paused
            _autosave(bracket)
            st.rerun()
    with btn_col4:
        from public_view import render_public_link
        render_public_link(st)

    if bracket.paused:
        st.warning("⏸️ Tournoi en pause — les matchs sont suspendus.")
        return

    # Progression
    all_matches = [m for r in bracket.rounds for m in r.matches if not m.is_bye and m.position != 0]
    played = sum(1 for m in all_matches if m.is_played)
    total = len(all_matches)
    pct = int(played / total * 100) if total else 0
    st.success(
        f"{len(bracket.teams)} équipes · "
        f"{bracket.courts} terrain(s) · "
        f"{played}/{total} matchs ({pct} %)"
    )

    # Podium si terminé
    if bracket.is_complete:
        res = final_result(bracket)
        st.subheader("Résultats finaux")
        podium = []
        if res["winner"]:
            podium.append(f"🥇 {res['winner'].label}")
        if res["runner_up"]:
            podium.append(f"🥈 {res['runner_up'].label}")
        if res["third"]:
            podium.append(f"🥉 {res['third'].label}")
        if res["fourth"]:
            podium.append(f"4e {res['fourth'].label}")
        for line in podium:
            st.markdown(f"### {line}")
        st.divider()

    # Tours côte à côte
    real_rounds = list(bracket.rounds)
    n_cols = min(len(real_rounds), 4)
    cols = st.columns(n_cols) if n_cols > 1 else [st]
    for col, rnd in zip(cols, real_rounds):
        with col:
            st.subheader(rnd.name)
            for match in rnd.matches:
                _render_knockout_match(st, bracket, match)

    from report_ui import render_report_section
    from tournament_report import report_from_knockout

    render_report_section(st, lambda: report_from_knockout(bracket), key="ko_report")


def _render_knockout_match(st, bracket, match) -> None:
    """Affiche un match éliminatoire (bye, en attente, à saisir, joué)."""
    is_third = match.position == 0

    if match.is_bye:
        t1 = match.team1.label if match.team1 else "?"
        st.markdown(f"⏭️ ~~{t1}~~ (exempt)")
        return

    if match.team1 is None or match.team2 is None:
        t1 = match.team1.label if match.team1 else "?"
        t2 = match.team2.label if match.team2 else "?"
        prefix = "🏅 " if is_third else ""
        st.markdown(f"⏳ {prefix}**{t1}** vs **{t2}**")
        return

    t1 = match.team1.label
    t2 = match.team2.label
    prefix = "🏅 " if is_third else ""

    if match.is_played:
        col1, col2 = st.columns([6, 1])
        with col1:
            st.markdown(f"✅ {prefix}**{t1}** {match.score1} — {match.score2} **{t2}**")
        with col2:
            if st.button("✏️", key=f"ko_edit_{match.id}", help="Modifier"):
                reset_match_score(bracket, match.id)
                _autosave(bracket)
                st.rerun()
    else:
        st.markdown(f"🏸 {prefix}**{t1}** vs **{t2}**")
        c1, c2, c3 = st.columns([3, 3, 2])
        with c1:
            s1 = st.number_input(t1, min_value=0, step=1, key=f"ko_s1_{match.id}")
        with c2:
            s2 = st.number_input(t2, min_value=0, step=1, key=f"ko_s2_{match.id}")
        with c3:
            st.write("")
            if st.button("Valider", key=f"ko_submit_{match.id}", type="primary"):
                error = submit_match_score(bracket, match.id, int(s1), int(s2))
                if error:
                    st.error(error)
                else:
                    _autosave(bracket)
                    st.rerun()


def _autosave(bracket) -> None:
    """Sauvegarde silencieuse pour mettre à jour l'écran public."""
    try:
        save_knockout_bracket(bracket)
    except Exception:
        pass
