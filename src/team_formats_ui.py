"""Interface Streamlit des tournois à équipes fixes (suisse, championnat, élimination)."""

from __future__ import annotations

from datetime import date
import math
import random

from table_rendering import render_ranking_table
from team_formats import (
    BRACKET_LABELS,
    CONSOLATION_BRACKET,
    FORMAT_KNOCKOUT,
    FORMAT_LABELS,
    FORMAT_MELEE,
    FORMAT_POOLS,
    FORMAT_ROUND_ROBIN,
    FORMAT_SWISS,
    MAIN_BRACKET,
    SPORT_PRESETS,
    TEAM_SIZE_LABELS,
    TEAM_SIZE_PLURALS,
    ScoreRules,
    brackets,
    can_start_next_round,
    can_undo_last_round,
    clear_score,
    create_team_tournament,
    declare_forfeit,
    draw_random_teams,
    export_to_bytes,
    games_on_court,
    games_waiting,
    is_finished,
    knockout_rows,
    melee_layout,
    melee_resting,
    pool_brackets,
    pool_name,
    pool_rows,
    suggested_pool_count,
    parse_teams_text,
    record_score,
    round_label,
    rounds,
    save_tournament,
    set_melee_paused,
    settings_to_yaml_data,
    standings_rows,
    start_next_round,
    suggested_swiss_rounds,
    tournament_to_dict,
    undo_last_round,
)

SESSION_KEY = "team_tournament"
MAX_CARDS_PER_ROW = 6
SOURCE_TEAMS = "equipes"
SOURCE_DRAW = "tirage"

FORMAT_HELP = {
    FORMAT_POOLS: (
        "Les équipes jouent d'abord en poules (tous contre tous), puis les premières "
        "de chaque poule disputent un tableau final à élimination directe. Les "
        "non-qualifiées peuvent jouer une consolante. Le format classique des "
        "concours de pétanque et de palet."
    ),
    FORMAT_MELEE: (
        "Chacun s'inscrit seul. À chaque partie, de nouvelles équipes sont tirées au "
        "sort en évitant de rejouer avec les mêmes partenaires ou contre les mêmes "
        "adversaires. Classement individuel ; les repos sont répartis équitablement."
    ),
    FORMAT_SWISS: (
        "Chaque équipe joue le même nombre de parties. À chaque tour, les équipes "
        "au même nombre de victoires se rencontrent, sans revanche. Idéal pour un "
        "concours en 4 ou 5 parties."
    ),
    FORMAT_ROUND_ROBIN: (
        "Toutes les équipes se rencontrent une fois. Le plus juste, mais le nombre "
        "de matchs grandit vite : à réserver aux petits effectifs."
    ),
    FORMAT_KNOCKOUT: (
        "Le perdant est éliminé. Les meilleures équipes sont exemptées si le nombre "
        "n'est pas une puissance de 2. Les perdants du premier tour peuvent jouer la "
        "consolante pour continuer à s'amuser."
    ),
}


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

def _apply_sport_preset(session_state) -> None:
    preset = SPORT_PRESETS[session_state.tf_sport]
    rules: ScoreRules = preset["rules"]
    session_state.tf_team_size = preset["team_size"]
    session_state.tf_target = rules.target or 0
    session_state.tf_lead = rules.min_lead
    session_state.tf_max = rules.max_score or 0


def _initialize_form(session_state) -> None:
    if "tf_sport" not in session_state:
        session_state.tf_sport = "petanque"
        _apply_sport_preset(session_state)
    defaults = {
        "tf_name": "",
        "tf_date": date.today(),
        "tf_courts": 4,
        "tf_team_source": SOURCE_TEAMS,
        "tf_teams_text": "",
        "tf_players_text": "",
        "tf_consolation": True,
        "tf_draw_seed": random.randrange(1_000_000),
    }
    for key, value in defaults.items():
        session_state.setdefault(key, value)


def prefill_form_from_yaml(session_state, cfg: dict) -> None:
    """Pré-remplit le formulaire avec un YAML (sans écraser une saisie en cours)."""
    settings = cfg.get("team_format") or {}
    if not settings or "tf_sport" in session_state:
        return
    session_state.tf_sport = settings["sport"]
    _apply_sport_preset(session_state)
    session_state.tf_team_size = min(4, max(1, settings["team_size"]))
    if not SPORT_PRESETS[settings["sport"]]["rules"].winner_only:
        session_state.tf_target = int(settings["target"] or 0)
        session_state.tf_lead = max(1, int(settings["min_lead"] or 1))
        session_state.tf_max = int(settings["max_score"] or 0)
    session_state.tf_name = cfg.get("tournament_name") or ""
    try:
        session_state.tf_date = date.fromisoformat(str(cfg.get("tournament_date")))
    except ValueError:
        pass
    session_state.tf_courts = int(cfg.get("tournament_courts") or 4)
    session_state.tf_consolation = settings["consolation"]
    if settings.get("pool_count"):
        session_state.tf_pool_count = int(settings["pool_count"])
        session_state.tf_pools_for = len(settings["teams"])
    session_state.tf_qualifiers = int(settings.get("qualifiers") or 2)
    if settings["rounds"]:
        session_state.tf_melee_rounds = int(settings["rounds"])
        session_state.tf_rounds = int(settings["rounds"])
        session_state.tf_rounds_for = len(settings["teams"])
    if settings["teams"]:
        session_state.tf_team_source = SOURCE_TEAMS
        session_state.tf_teams_text = "\n".join(
            (f"{team['name']} : " if team.get("name") else "") + ", ".join(team["players"])
            for team in settings["teams"]
        )
    elif settings["players"]:
        session_state.tf_team_source = SOURCE_DRAW
        session_state.tf_players_text = "\n".join(settings["players"])


def form_rules(session_state) -> ScoreRules:
    preset: ScoreRules = SPORT_PRESETS[session_state.tf_sport]["rules"]
    if preset.winner_only:
        return preset
    target = int(session_state.get("tf_target") or 0) or None
    maximum = int(session_state.get("tf_max") or 0) or None
    if target is not None and maximum is not None and maximum < target:
        maximum = target
    return ScoreRules(
        sport=preset.sport,
        target=target,
        min_lead=max(1, int(session_state.get("tf_lead") or 1)),
        max_score=maximum,
    )


def render_team_format_form(st, tournament_format: str) -> None:
    session_state = st.session_state
    _initialize_form(session_state)
    st.info(FORMAT_HELP[tournament_format])

    st.subheader("Informations générales")
    first, second, third = st.columns(3)
    first.text_input("Nom du tournoi", key="tf_name")
    second.date_input("Date", key="tf_date", format="DD/MM/YYYY")
    third.number_input("Nombre de terrains", min_value=1, step=1, key="tf_courts")

    st.subheader("Jeu et équipes")
    first, second = st.columns(2)
    first.selectbox(
        "Jeu",
        options=list(SPORT_PRESETS),
        format_func=lambda sport: SPORT_PRESETS[sport]["label"],
        key="tf_sport",
        on_change=_apply_sport_preset,
        args=(session_state,),
    )
    second.radio(
        "Joueurs par équipe",
        options=list(TEAM_SIZE_LABELS),
        format_func=TEAM_SIZE_LABELS.get,
        horizontal=True,
        key="tf_team_size",
    )
    if not SPORT_PRESETS[session_state.tf_sport]["rules"].winner_only:
        with st.expander(f"Règles du score : {form_rules(session_state).hint()}"):
            columns = st.columns(3)
            columns[0].number_input("Score pour gagner (0 = libre)", min_value=0, step=1, key="tf_target")
            columns[1].number_input("Écart minimum", min_value=1, step=1, key="tf_lead")
            columns[2].number_input("Score maximum (0 = aucun)", min_value=0, step=1, key="tf_max")

    team_size = int(session_state.tf_team_size)
    if tournament_format == FORMAT_MELEE:
        teams, error = _render_melee_players(st, team_size)
    else:
        teams, error = _render_team_entry(st, team_size)

    st.subheader("Déroulement")
    rounds_count = None
    if tournament_format == FORMAT_MELEE:
        session_state.setdefault("tf_melee_rounds", 4)
        rounds_count = st.number_input(
            "Nombre de parties", min_value=1, max_value=20, step=1, key="tf_melee_rounds"
        )
    elif tournament_format == FORMAT_SWISS:
        max_rounds = max(1, len(teams) - 1)
        suggested = min(suggested_swiss_rounds(len(teams)) if teams else 4, max_rounds)
        if "tf_rounds" not in session_state or session_state.get("tf_rounds_for") != len(teams):
            session_state.tf_rounds = suggested
            session_state.tf_rounds_for = len(teams)
        session_state.tf_rounds = min(int(session_state.tf_rounds), max_rounds)
        rounds_count = st.number_input(
            "Nombre de parties par équipe",
            min_value=1,
            max_value=max_rounds,
            step=1,
            key="tf_rounds",
            help=f"Conseillé : {suggested} pour {len(teams)} équipes.",
        )
    elif tournament_format == FORMAT_KNOCKOUT:
        st.checkbox("Consolante pour les perdants du premier tour", key="tf_consolation")
    elif tournament_format == FORMAT_POOLS:
        team_count = max(len(teams), 2)
        if "tf_pool_count" not in session_state or session_state.get("tf_pools_for") != len(teams):
            session_state.tf_pool_count = min(suggested_pool_count(team_count), team_count // 2)
            session_state.tf_pools_for = len(teams)
        session_state.setdefault("tf_qualifiers", 2)
        first, second = st.columns(2)
        pool_count = first.number_input(
            "Nombre de poules", min_value=1, max_value=max(1, team_count // 2), step=1, key="tf_pool_count"
        )
        session_state.tf_qualifiers = min(int(session_state.tf_qualifiers), max(1, team_count // int(pool_count)))
        second.number_input(
            "Qualifiés par poule",
            min_value=1,
            max_value=max(1, team_count // int(pool_count)),
            step=1,
            key="tf_qualifiers",
        )
        st.checkbox("Consolante pour les non-qualifiés", key="tf_consolation")
    if teams:
        st.caption(_format_summary(
            tournament_format, len(teams), int(session_state.tf_courts), rounds_count, team_size,
            session_state.get("tf_pool_count"), session_state.get("tf_qualifiers"),
        ))

    if error:
        st.error(error)
    _render_yaml_download(st, tournament_format, teams, rounds_count)
    if st.button(
        "Lancer le tournoi",
        key="tf_launch",
        type="primary",
        disabled=bool(error) or len(teams) < 2,
        use_container_width=True,
    ):
        try:
            tournament = create_team_tournament(
                tournament_format,
                teams,
                int(session_state.tf_courts),
                rules=form_rules(session_state),
                team_size=team_size,
                name=session_state.tf_name.strip() or None,
                date=session_state.tf_date.isoformat() if session_state.tf_date else None,
                rounds=int(rounds_count) if rounds_count else None,
                consolation=bool(session_state.tf_consolation),
                seed=random.randrange(1_000_000),
                pool_count=int(session_state.get("tf_pool_count") or 0) or None,
                qualifiers=int(session_state.get("tf_qualifiers") or 2),
            )
        except ValueError as exception:
            st.error(str(exception))
            return
        start_tournament(st, tournament)
        st.rerun()


def _render_yaml_download(st, tournament_format: str, teams: list[dict], rounds_count) -> None:
    import yaml

    session_state = st.session_state
    drawn = tournament_format == FORMAT_MELEE or session_state.tf_team_source == SOURCE_DRAW
    data = settings_to_yaml_data(
        tournament_format,
        name=session_state.tf_name,
        date=session_state.tf_date.isoformat() if session_state.tf_date else None,
        courts=int(session_state.tf_courts),
        sport=session_state.tf_sport,
        team_size=int(session_state.tf_team_size),
        rules=form_rules(session_state),
        rounds=int(rounds_count) if rounds_count else None,
        consolation=bool(session_state.tf_consolation),
        teams=None if drawn else teams,
        players=[line.strip() for line in session_state.tf_players_text.splitlines() if line.strip()]
        if drawn
        else None,
        pool_count=session_state.get("tf_pool_count"),
        qualifiers=session_state.get("tf_qualifiers"),
    )
    slug = (session_state.tf_name or tournament_format).strip().replace(" ", "_") or tournament_format
    st.download_button(
        "Enregistrer cette configuration (YAML)",
        data=yaml.safe_dump(data, allow_unicode=True, sort_keys=False),
        file_name=f"config_{slug}.yaml",
        mime="application/x-yaml",
        key="tf_yaml_download",
        help="À poser à côté de l'application pour la retrouver dans « Fichier de configuration ».",
        use_container_width=True,
    )


def _render_melee_players(st, team_size: int) -> tuple[list[dict], str | None]:
    st.text_area("Joueurs (un par ligne)", key="tf_players_text", height=200)
    names = [line.strip() for line in st.session_state.tf_players_text.splitlines() if line.strip()]
    if not names:
        return [], None
    if len(names) < 2 * team_size:
        return [], f"Il faut au moins {2 * team_size} joueurs pour des équipes de {team_size}."
    return [{"players": [name]} for name in names], None


def _render_team_entry(st, team_size: int) -> tuple[list[dict], str | None]:
    session_state = st.session_state
    st.radio(
        "Composition des équipes",
        options=[SOURCE_TEAMS, SOURCE_DRAW],
        format_func=lambda source: (
            "Je saisis les équipes" if source == SOURCE_TEAMS else "Tirage au sort à partir des joueurs"
        ),
        horizontal=True,
        key="tf_team_source",
    )
    if session_state.tf_team_source == SOURCE_TEAMS:
        example = "Les Pointeurs : Ana, Bob, Céline" if team_size == 3 else "Les Fous : Ana, Bob"
        st.text_area(
            "Équipes (une par ligne)",
            key="tf_teams_text",
            height=200,
            help=(
                "« Nom : Joueur, Joueur » ou seulement les joueurs séparés par des "
                f"virgules. Exemple : {example}. En tête-à-tête, un joueur par ligne."
            ),
        )
        try:
            teams = parse_teams_text(session_state.tf_teams_text, team_size)
        except ValueError as exception:
            return [], str(exception)
        if teams:
            st.caption(f"{len(teams)} équipe(s) de {team_size} joueur(s).")
        return teams, None

    st.text_area("Joueurs (un par ligne)", key="tf_players_text", height=200)
    names = [line.strip() for line in session_state.tf_players_text.splitlines() if line.strip()]
    if not names:
        return [], None
    try:
        teams = draw_random_teams(names, team_size, seed=session_state.tf_draw_seed)
    except ValueError as exception:
        return [], str(exception)
    first, second = st.columns([3, 1])
    first.caption(f"{len(names)} joueurs → {len(teams)} équipes tirées au sort :")
    if second.button("Nouveau tirage", key="tf_redraw", use_container_width=True):
        session_state.tf_draw_seed = random.randrange(1_000_000)
        st.rerun()
    st.markdown(" · ".join(f"**{index}.** {' / '.join(team['players'])}" for index, team in enumerate(teams, 1)))
    return teams, None


def _format_summary(
    tournament_format: str,
    team_count: int,
    courts: int,
    rounds_count,
    team_size: int = 2,
    pool_count: int | None = None,
    qualifiers: int | None = None,
) -> str:
    if tournament_format == FORMAT_POOLS and pool_count:
        smallest, extra = divmod(team_count, int(pool_count))
        sizes = f"de {smallest}" + (f" ou {smallest + 1}" if extra else "")
        pool_games = sum(
            size * (size - 1) // 2
            for size in [smallest + 1] * extra + [smallest] * (int(pool_count) - extra)
        )
        qualified = int(pool_count) * int(qualifiers or 0)
        bracket = 1 << max(1, math.ceil(math.log2(max(2, qualified))))
        return (
            f"{pool_count} poule(s) {sizes} équipes : {pool_games} matchs de poule. "
            f"{qualified} qualifiés → tableau de {bracket}."
        )
    if tournament_format == FORMAT_MELEE:
        games, resting = melee_layout(team_count, team_size)
        rest_text = f", {resting} joueur(s) au repos à chaque partie" if resting else ""
        return (
            f"{team_count} joueurs : {games} matchs par partie{rest_text} ; "
            f"{rounds_count} parties sur {courts} terrain(s)."
        )
    if tournament_format == FORMAT_ROUND_ROBIN:
        matches = team_count * (team_count - 1) // 2
        rounds_total = team_count - 1 if team_count % 2 == 0 else team_count
        return f"{matches} matchs en {rounds_total} tours, sur {courts} terrain(s)."
    if tournament_format == FORMAT_SWISS:
        per_round = team_count // 2
        waves = math.ceil(per_round / courts)
        bye = " Un exempt par tour (nombre impair)." if team_count % 2 else ""
        return (
            f"{rounds_count} tours de {per_round} matchs ; {waves} vague(s) par tour "
            f"sur {courts} terrain(s).{bye}"
        )
    size = 1 << max(1, math.ceil(math.log2(team_count)))
    byes = size - team_count
    return f"Tableau de {size} : {byes} équipe(s) exemptée(s) au premier tour."


# ---------------------------------------------------------------------------
# Tournoi en cours
# ---------------------------------------------------------------------------

def start_tournament(st, tournament) -> None:
    st.session_state[SESSION_KEY] = tournament
    _clear_game_widgets(st.session_state)
    autosave(st)


def autosave(st) -> None:
    from state_persistence import STATE_DIRECTORY

    tournament = st.session_state.get(SESSION_KEY)
    if tournament is None:
        return
    try:
        st.session_state.tf_saved_path = str(save_tournament(tournament, STATE_DIRECTORY))
    except OSError as exception:
        st.session_state.tf_notice = f"Sauvegarde impossible : {exception}"


def _clear_game_widgets(session_state) -> None:
    for key in [k for k in session_state if str(k).startswith(("tf_s1_", "tf_s2_", "tf_win_"))]:
        del session_state[key]


def render_team_tournament(st, tournament) -> None:
    sport = SPORT_PRESETS.get(tournament.rules.sport, {}).get("label", tournament.rules.sport)
    st.header(tournament.name or FORMAT_LABELS[tournament.format])
    finished = is_finished(tournament)
    on_court = games_on_court(tournament)
    waiting = games_waiting(tournament)
    st.markdown(
        f"**{FORMAT_LABELS[tournament.format]}** · {sport} · "
        + _entrants_text(tournament) +
        f"{_progress_text(tournament)} · **{len(on_court)}** en cours · **{len(waiting)}** en attente"
    )
    _render_toolbar(st, tournament)

    notice = st.session_state.pop("tf_notice", None)
    if notice:
        st.success(notice)

    if finished:
        rows = standings_rows(tournament)
        if rows:
            winner = rows[0].get("Équipe") or rows[0].get("Joueur")
            st.success(f"Tournoi terminé. Vainqueur : **{winner}**.")
    else:
        _render_courts(st, tournament, on_court)
        if waiting:
            st.caption(
                "En attente d'un terrain : "
                + " · ".join(f"{tournament.label(g.team1)} – {tournament.label(g.team2)}" for g in waiting)
            )
        if can_start_next_round(tournament):
            label = {
                FORMAT_SWISS: "Lancer le tour suivant",
                FORMAT_MELEE: "Tirer les équipes de la partie suivante",
            }.get(tournament.format, "Lancer les matchs suivants")
            if tournament.format == FORMAT_POOLS and not brackets(tournament):
                label = "Lancer le tableau final"
            st.info(
                "Tous les résultats du tour sont saisis."
                if not on_court and not waiting
                else "Un tableau a fini son tour : ses matchs suivants peuvent être lancés."
            )
            if st.button(label, key="tf_next", type="primary", use_container_width=True):
                created = start_next_round(tournament)
                _clear_game_widgets(st.session_state)
                autosave(st)
                st.session_state.tf_notice = f"{len([g for g in created if not g.is_bye])} match(s) lancé(s)."
                st.rerun()

    _render_byes(st, tournament)
    if can_undo_last_round(tournament):
        with st.popover("Annuler le dernier tirage"):
            st.caption(
                "Supprime les matchs tout juste tirés (aucun score n'y est encore saisi) "
                "pour corriger un résultat du tour précédent ou retirer un joueur, puis relancer le tirage."
            )
            if st.button("Confirmer l'annulation", key="tf_undo", type="primary"):
                undo_last_round(tournament)
                _clear_game_widgets(st.session_state)
                autosave(st)
                st.session_state.tf_notice = "Dernier tirage annulé."
                st.rerun()
    if not finished:
        _render_absences(st, tournament)
    _render_results(st, tournament)
    _render_standings(st, tournament)

    from report_ui import render_report_section
    from tournament_report import report_from_team_tournament

    render_report_section(st, lambda: report_from_team_tournament(tournament), key="tf_report")


def _entrants_text(tournament) -> str:
    if tournament.format == FORMAT_MELEE:
        return f"{len(tournament.entrants)} joueurs, équipes de {tournament.team_size} tirées à chaque partie · "
    return f"{len(tournament.entrants)} {TEAM_SIZE_PLURALS[tournament.team_size]} · "


def _progress_text(tournament) -> str:
    real = [g for g in tournament.games if not g.is_bye]
    played = sum(g.is_played for g in real)
    if tournament.format == FORMAT_MELEE:
        return f"partie {len(rounds(tournament))}/{tournament.planned_rounds} · {played}/{len(real)} matchs joués"
    if tournament.format == FORMAT_SWISS:
        return f"tour {len(rounds(tournament))}/{tournament.planned_rounds} · {played}/{len(real)} matchs joués"
    if tournament.format == FORMAT_ROUND_ROBIN:
        return f"{played}/{len(real)} matchs joués"
    if tournament.format == FORMAT_POOLS and not brackets(tournament):
        return f"phase de poules · {played}/{len(real)} matchs joués"
    return f"{played} matchs joués"


def _render_toolbar(st, tournament) -> None:
    first, second, third, fourth = st.columns(4)
    slug = (tournament.name or tournament.format).replace(" ", "_")
    first.download_button(
        "Exporter vers Excel",
        data=export_to_bytes(tournament),
        file_name=f"{slug}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key="tf_export",
        use_container_width=True,
    )
    import json

    second.download_button(
        "Télécharger la sauvegarde",
        data=json.dumps(tournament_to_dict(tournament), ensure_ascii=False, indent=2),
        file_name=f"{slug}.json",
        mime="application/json",
        key="tf_download_state",
        use_container_width=True,
    )
    with third:
        from public_view import render_public_link

        render_public_link(st)
    with fourth.popover("Nouveau tournoi", use_container_width=True):
        st.caption("Le tournoi en cours reste dans les sauvegardes locales.")
        if st.button("Fermer ce tournoi", key="tf_close", use_container_width=True):
            st.session_state.pop(SESSION_KEY, None)
            _clear_game_widgets(st.session_state)
            st.rerun()


def _render_courts(st, tournament, games) -> None:
    if not games:
        return
    st.subheader("Terrains")
    st.caption(f"{tournament.rules.hint()} Le terrain libéré est aussitôt donné au match suivant.")
    # Largeur de carte stable : une colonne par terrain (6 au plus par ligne).
    per_row = min(MAX_CARDS_PER_ROW, max(len(games), tournament.courts))
    for start in range(0, len(games), per_row):
        columns = st.columns(per_row)
        for column, game in zip(columns, games[start:start + per_row]):
            with column:
                _render_game_card(st, tournament, game)


def _render_game_card(st, tournament, game) -> None:
    title = f"Terrain {game.court} · {round_label(tournament, game.bracket, game.round)}"
    if game.bracket == CONSOLATION_BRACKET:
        title += " (consolante)"
    with st.container(border=True):
        st.markdown(f"**{title}**")
        st.markdown(f"**Éq. A** · {tournament.label(game.team1)}  \n**Éq. B** · {tournament.label(game.team2)}")
        if tournament.rules.winner_only:
            winner = st.radio(
                "Gagnant",
                options=[1, 2],
                format_func=lambda value: "Éq. A gagne" if value == 1 else "Éq. B gagne",
                index=None,
                horizontal=True,
                key=f"tf_win_{game.id}",
                label_visibility="collapsed",
            )
            scores = None if winner is None else ((1, 0) if winner == 1 else (0, 1))
        else:
            first, second = st.columns(2)
            score1 = first.number_input("Éq. A", min_value=0, step=1, value=None, key=f"tf_s1_{game.id}")
            score2 = second.number_input("Éq. B", min_value=0, step=1, value=None, key=f"tf_s2_{game.id}")
            scores = None if score1 is None or score2 is None else (int(score1), int(score2))
        if st.button(
            "Valider",
            key=f"tf_ok_{game.id}",
            type="primary",
            disabled=scores is None,
            use_container_width=True,
        ):
            try:
                record_score(tournament, game.id, *scores)
            except ValueError as exception:
                st.error(str(exception))
                return
            autosave(st)
            st.session_state.tf_notice = _next_call_notice(tournament, game)
            st.rerun()


def _next_call_notice(tournament, finished_game) -> str:
    result = (
        f"{tournament.label(finished_game.winner)} gagne"
        if tournament.rules.winner_only
        else f"{tournament.label(finished_game.team1)} {finished_game.score1} – "
        f"{finished_game.score2} {tournament.label(finished_game.team2)}"
    )
    replacement = next(
        (g for g in games_on_court(tournament) if g.court == finished_game.court and g.id != finished_game.id),
        None,
    )
    if replacement is None:
        return f"Résultat enregistré : {result}."
    return (
        f"Résultat enregistré : {result}. Terrain {replacement.court} : appelez "
        f"{tournament.label(replacement.team1)} contre {tournament.label(replacement.team2)}."
    )


def _render_absences(st, tournament) -> None:
    absent = [tournament.label(entrant_id) for entrant_id in tournament.absent]
    if tournament.format == FORMAT_MELEE:
        title = "Absences, pauses, retours" + (f" ({len(absent)} en pause)" if absent else "")
        with st.expander(title):
            st.caption(
                "Un joueur en pause n'est plus tiré aux parties suivantes ; la partie en "
                "cours n'est pas modifiée. Retirez-le de la liste quand il revient."
            )
            names = {entrant.id: entrant.label() for entrant in tournament.entrants}
            selected = st.multiselect(
                "Joueurs en pause",
                options=list(names),
                default=list(tournament.absent),
                format_func=names.get,
                key="tf_paused",
            )
            if st.button(
                "Appliquer",
                key="tf_apply_pauses",
                disabled=sorted(selected) == sorted(tournament.absent),
            ):
                try:
                    set_melee_paused(tournament, selected)
                except ValueError as exception:
                    st.error(str(exception))
                    return
                autosave(st)
                st.session_state.tf_notice = "Pauses enregistrées : elles s'appliquent au prochain tirage."
                st.rerun()
        return

    title = "Forfaits" + (f" ({len(absent)})" if absent else "")
    with st.expander(title):
        if absent:
            st.caption("Forfait : " + ", ".join(absent))
        st.caption(
            "Une équipe qui abandonne perd ses matchs restants "
            f"{forfeit_text(tournament)} et n'est plus tirée. C'est définitif."
        )
        present = {e.id: e.label() for e in tournament.entrants if e.id not in tournament.absent}
        first, second = st.columns([3, 1])
        team = first.selectbox(
            "Équipe", options=list(present), format_func=present.get, index=None, key="tf_forfeit_team"
        )
        second.write("")
        if second.button("Déclarer forfait", key="tf_forfeit", disabled=team is None, use_container_width=True):
            try:
                awarded = declare_forfeit(tournament, team)
            except ValueError as exception:
                st.error(str(exception))
                return
            _clear_game_widgets(st.session_state)
            autosave(st)
            st.session_state.tf_notice = (
                f"{present[team]} déclare forfait : {len(awarded)} match(s) donné(s) aux adversaires."
            )
            st.rerun()


def forfeit_text(tournament) -> str:
    from team_formats import forfeit_score

    if tournament.rules.winner_only:
        return "par forfait"
    return f"{forfeit_score(tournament)} à 0"


def _render_byes(st, tournament) -> None:
    if tournament.format == FORMAT_MELEE:
        resting = melee_resting(tournament, _last_round(tournament, MAIN_BRACKET))
        if resting and not is_finished(tournament):
            st.caption("Au repos cette partie : " + ", ".join(resting))
        return
    current = [g for g in tournament.games if g.is_bye and g.round == _last_round(tournament, g.bracket)]
    if current and not is_finished(tournament):
        st.caption("Exempt(s) ce tour (victoire sans jouer) : " + ", ".join(tournament.label(g.winner) for g in current))


def _last_round(tournament, bracket: str) -> int:
    return max((g.round for g in tournament.games if g.bracket == bracket), default=0)


def _render_results(st, tournament) -> None:
    played = [g for g in tournament.games if g.is_played and not g.is_bye]
    if not played:
        return
    with st.expander(f"Résultats et corrections ({len(played)} matchs joués)"):
        for bracket in [*pool_brackets(tournament), *brackets(tournament)]:
            if tournament.format in (FORMAT_KNOCKOUT, FORMAT_POOLS):
                title = pool_name(bracket) if bracket in pool_brackets(tournament) else BRACKET_LABELS[bracket]
                st.markdown(f"**{title}**")
            for games in rounds(tournament, bracket):
                lines = [
                    f"{tournament.label(g.team1)} **{g.score1} – {g.score2}** {tournament.label(g.team2)}"
                    if not tournament.rules.winner_only
                    else f"{tournament.label(g.team1)} – {tournament.label(g.team2)} : **{tournament.label(g.winner)}**"
                    for g in games
                    if g.is_played and not g.is_bye
                ]
                if lines:
                    st.markdown(f"*{round_label(tournament, bracket, games[0].round)}* : " + " · ".join(lines))
        options = {g.id: g for g in played}
        first, second = st.columns([3, 1])
        selected = first.selectbox(
            "Match à corriger",
            options=list(options),
            format_func=lambda game_id: (
                f"{round_label(tournament, options[game_id].bracket, options[game_id].round)} : "
                f"{tournament.label(options[game_id].team1)} – {tournament.label(options[game_id].team2)}"
            ),
            key="tf_fix_game",
        )
        second.write("")
        if second.button("Effacer le score", key="tf_fix_clear", use_container_width=True):
            try:
                clear_score(tournament, selected)
            except ValueError as exception:
                st.error(str(exception))
            else:
                _clear_game_widgets(st.session_state)
                autosave(st)
                st.session_state.tf_notice = "Score effacé : le match est de nouveau à jouer."
                st.rerun()


def _render_standings(st, tournament) -> None:
    st.subheader("Classement")
    if tournament.format not in (FORMAT_KNOCKOUT, FORMAT_POOLS):
        render_ranking_table(st, standings_rows(tournament))
        return
    bracket_list = brackets(tournament)
    pools = pool_brackets(tournament)
    tabs = st.tabs([BRACKET_LABELS[b] for b in bracket_list] + [pool_name(b) for b in pools])
    for tab, bracket in zip(tabs, bracket_list):
        with tab:
            _render_bracket(st, tournament, bracket)
            render_ranking_table(st, knockout_rows(tournament, bracket))
    for tab, bracket in zip(tabs[len(bracket_list):], pools):
        with tab:
            if tournament.qualifiers and not bracket_list:
                st.caption(f"Les {tournament.qualifiers} premiers se qualifient pour le tableau final.")
            render_ranking_table(st, [
                {k: v for k, v in row.items() if k != "_id"} for row in pool_rows(tournament, bracket)
            ])


def _render_bracket(st, tournament, bracket: str) -> None:
    bracket_rounds = rounds(tournament, bracket)
    columns = st.columns(len(bracket_rounds))
    for column, games in zip(columns, bracket_rounds):
        lines = []
        for game in games:
            if game.is_bye:
                lines.append(f"{tournament.label(game.winner)} *(exempt)*")
            elif game.is_played:
                winner_first = game.winner == game.team1
                score = "" if tournament.rules.winner_only else (
                    f" {max(game.score1, game.score2)}-{min(game.score1, game.score2)}"
                )
                loser = game.team2 if winner_first else game.team1
                lines.append(f"**{tournament.label(game.winner)}**{score} {tournament.label(loser)}")
            else:
                lines.append(f"{tournament.label(game.team1)} – {tournament.label(game.team2)}")
        column.markdown(f"**{round_label(tournament, bracket, games[0].round)}**  \n" + "  \n".join(lines))
