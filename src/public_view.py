"""
Écran public en lecture seule (vidéoprojecteur, télévision, téléphone des joueurs).

Il s'ouvre avec ``?vue=public`` et affiche la dernière sauvegarde automatique :
matchs en cours, prochains appelés et classement, rafraîchis toutes les
quelques secondes. Rien n'y est modifiable.
"""

from __future__ import annotations

import io
import json
from pathlib import Path
import socket

from table_rendering import render_ranking_table

PUBLIC_QUERY_KEY = "vue"
PUBLIC_QUERY_VALUE = "public"
REFRESH_SECONDS = 10
MAX_CARDS_PER_ROW = 6


def lan_addresses() -> list[str]:
    """Adresses IPv4 du PC sur le réseau local (Wi-Fi, câble, partage de connexion)."""
    addresses: list[str] = []
    try:
        # Aucun paquet n'est envoyé : on demande seulement au système quelle interface il utiliserait.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("10.255.255.255", 1))
            addresses.append(sock.getsockname()[0])
    except OSError:
        pass
    try:
        infos = socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET)
    except OSError:
        infos = []
    addresses.extend(info[4][0] for info in infos)
    usable = [ip for ip in addresses if not ip.startswith(("127.", "169.254.", "0."))]
    return list(dict.fromkeys(usable))


def is_remote_viewer(st) -> bool:
    """Vrai pour un téléphone ou un autre appareil : il n'a accès qu'à l'écran public."""
    ip = st.context.ip_address
    # None (ou autre chose qu'une adresse, en test) : navigateur de ce PC.
    return isinstance(ip, str) and bool(ip) and ip not in lan_addresses()


def public_url(port: int | None) -> str | None:
    addresses = lan_addresses()
    if not addresses or not port:
        return None
    return f"http://{addresses[0]}:{port}/?{PUBLIC_QUERY_KEY}={PUBLIC_QUERY_VALUE}"


def qr_png(text: str, scale: int = 6) -> bytes:
    import segno

    buffer = io.BytesIO()
    segno.make(text, error="m").save(buffer, kind="png", scale=scale, border=2)
    return buffer.getvalue()


def _server_port(st) -> int | None:
    try:
        return int(st.get_option("server.port"))
    except (TypeError, ValueError, RuntimeError):
        return None


def render_public_link(st) -> None:
    """Lien vers l'écran public et QR code pour les téléphones, dans l'écran du tournoi en cours."""
    with st.popover("📱 Écran public"):
        st.link_button(
            "Ouvrir sur ce PC ↗",
            f"?{PUBLIC_QUERY_KEY}={PUBLIC_QUERY_VALUE}",
            help="Matchs en cours, prochains appelés et classement, en lecture seule et mis à "
            "jour automatiquement (vidéoprojecteur, second écran).",
        )
        url = public_url(_server_port(st))
        if url is None:
            st.warning(
                "Pas de réseau : branchez le PC sur le Wi-Fi ou sur le partage de connexion "
                "d'un téléphone, puis rouvrez ce menu."
            )
            return
        st.image(qr_png(url), width=220)
        st.caption(
            f"À scanner avec l'appareil photo (iPhone ou Android) : `{url}`  \n"
            "Le téléphone doit être sur le même réseau que ce PC. Il ne voit que l'écran "
            "public : aucun score n'est modifiable depuis un téléphone. Sous Windows, "
            "autorisez Tournoi dans le pare-feu (réseau privé) si la page ne s'ouvre pas."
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
    if not is_remote_viewer(st):
        # Sur le vidéoprojecteur : les joueurs scannent pour suivre sur leur téléphone.
        url = public_url(_server_port(st))
        if url:
            st.image(qr_png(url), width=160, caption="Suivre sur votre téléphone")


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
