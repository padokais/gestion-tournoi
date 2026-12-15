"""
Bloc « Statistiques et bilan PDF », affiché sous le classement de chaque type
de tournoi : records et anecdotes, équilibre des matchs, scores, et bouton de
téléchargement du bilan PDF.
"""

from __future__ import annotations

from typing import Callable

from table_rendering import render_ranking_table
from tournament_report import ESTIMATED_LEVELS_TEXT, TournamentReport


def played_rounds(st, tournament) -> list:
    """Manches validées (rotation continue : matchs terminés)."""
    if getattr(tournament, "rotation", "manches") == "continue":
        return [rnd for rnd in tournament.rounds if rnd.finished_at]
    return list(tournament.rounds[: len(st.session_state.get("played_rounds", []))])


def render_report_section(st, make_report: Callable[[], TournamentReport], *, key: str) -> None:
    with st.expander("📊 Statistiques et bilan PDF", expanded=False):
        report = make_report()
        if not report.matches:
            st.info("Les statistiques apparaîtront après le premier match terminé.")
            return

        from pdf_export import pdf_filename, report_to_pdf

        st.download_button(
            "📄 Télécharger le bilan PDF",
            # Fabriqué seulement au clic : rien ne ralentit l'écran entre-temps.
            data=lambda: report_to_pdf(report),
            file_name=pdf_filename(report),
            mime="application/pdf",
            key=f"{key}_pdf",
            help="Podium, classement complet, statistiques et historique des matchs.",
            use_container_width=True,
        )

        records = report.records()
        if records:
            st.markdown("#### 🏅 Records et anecdotes")
            st.markdown("\n".join(f"- **{title}** : {text}" for title, text in records))

        st.markdown("#### ⚖️ Équilibre des matchs")
        st.caption("Nombre de matchs de chacun, et avec combien de partenaires et d'adversaires différents.")
        render_ranking_table(st, report.balance_rows())

        scores = report.score_rows()
        if scores:
            st.markdown("#### 🎯 Scores")
            render_ranking_table(st, scores)

        if report.estimated_levels:
            st.markdown("#### 📈 Niveaux estimés")
            st.caption(ESTIMATED_LEVELS_TEXT)
            render_ranking_table(st, [{"Joueur": name, "Niveau estimé": level} for name, level in report.estimated_levels])
