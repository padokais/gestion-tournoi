"""Export HTML imprimable pour tournois par poules et tableaux éliminatoires."""
from __future__ import annotations

_CSS = """
<style>
  * { box-sizing: border-box; }
  body {
    font-family: Arial, sans-serif;
    font-size: 13px;
    color: #222;
    margin: 0;
    padding: 20px;
  }
  h1 { font-size: 22px; margin: 0 0 4px; }
  h2 { font-size: 16px; margin: 18px 0 6px; border-bottom: 2px solid #4472C4; color: #4472C4; }
  h3 { font-size: 13px; margin: 12px 0 4px; color: #555; }
  .meta { color: #888; font-size: 11px; margin-bottom: 20px; }
  table { border-collapse: collapse; width: 100%; margin-bottom: 10px; }
  th {
    background: #4472C4; color: #fff;
    padding: 5px 8px; text-align: center;
    font-size: 12px;
  }
  td { padding: 4px 8px; border: 1px solid #ddd; text-align: center; }
  tr:nth-child(even) td { background: #EBF0FA; }
  .played td { background: #E2EFDA !important; }
  .winner { font-weight: bold; }
  .pools-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 16px;
    margin-bottom: 20px;
  }
  .pool-block { break-inside: avoid; }
  .bracket {
    display: flex;
    gap: 20px;
    overflow-x: auto;
    padding-bottom: 10px;
  }
  .bracket-round { min-width: 180px; }
  .bracket-round h3 { text-align: center; }
  .bracket-match {
    border: 1px solid #bbb;
    border-radius: 4px;
    margin-bottom: 10px;
    overflow: hidden;
    break-inside: avoid;
  }
  .bracket-match .team {
    padding: 4px 8px;
    display: flex;
    justify-content: space-between;
    gap: 8px;
  }
  .bracket-match .team:first-child { border-bottom: 1px solid #ddd; }
  .bracket-match .team.winner { background: #E2EFDA; font-weight: bold; }
  .bracket-match .team.bye { background: #f0f0f0; color: #888; font-style: italic; }
  .bracket-match .score { min-width: 20px; text-align: right; color: #4472C4; font-weight: bold; }
  .podium { font-size: 15px; margin-bottom: 6px; }
  @media print {
    body { padding: 10px; }
    .pools-grid { grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
  }
</style>
"""


def _html_doc(title: str, body: str, subtitle: str = "") -> str:
    meta = f"<p class='meta'>{subtitle}</p>" if subtitle else ""
    return f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>{title}</title>
{_CSS}
</head>
<body>
<h1>{title}</h1>
{meta}
{body}
</body>
</html>"""


# ---------------------------------------------------------------------------
# Export tournoi par poules
# ---------------------------------------------------------------------------

def export_pool_tournament_to_html(tournament) -> str:
    from pool_ranking import rank_pool, final_rankings

    name = tournament.name or "Tournoi par poules"
    date_str = f"Date : {tournament.date}" if tournament.date else ""
    parts: list[str] = []

    # Classement final si disponible
    if tournament.is_complete or len(tournament.phases) > 1:
        try:
            standings = final_rankings(tournament)
            if standings:
                parts.append("<h2>Classement final</h2>")
                parts.append("<table>")
                parts.append("<tr><th>Rang</th><th>Équipe</th><th>Poule</th><th>V</th><th>D</th><th>+/-</th></tr>")
                for s in standings:
                    parts.append(
                        f"<tr><td>{s.rank}</td><td style='text-align:left'>{_esc(s.team.label())}</td>"
                        f"<td>{_esc(s.pool_name)}</td><td>{s.wins}</td><td>{s.losses}</td><td>{s.point_diff}</td></tr>"
                    )
                parts.append("</table>")
        except Exception:
            pass

    # Chaque phase
    for phase in tournament.phases:
        parts.append(f"<h2>Phase {phase.number}</h2>")

        # Classements par poule
        parts.append("<div class='pools-grid'>")
        for pool in phase.pools:
            parts.append("<div class='pool-block'>")
            parts.append(f"<h3>{_esc(pool.name)}</h3>")
            pool_standings = rank_pool(pool)
            parts.append("<table>")
            parts.append("<tr><th>#</th><th>Équipe</th><th>V</th><th>D</th><th>+/-</th></tr>")
            for i, s in enumerate(pool_standings):
                parts.append(
                    f"<tr><td>{i+1}</td><td style='text-align:left'>{_esc(s.team.label())}</td>"
                    f"<td>{s.wins}</td><td>{s.losses}</td><td>{s.point_diff}</td></tr>"
                )
            parts.append("</table>")
            parts.append("</div>")
        parts.append("</div>")

        # Matchs
        parts.append(f"<h3>Résultats des matchs — Phase {phase.number}</h3>")
        parts.append("<table>")
        parts.append("<tr><th>Terrain</th><th>Équipe 1</th><th>Score</th><th>Équipe 2</th></tr>")
        for pool in phase.pools:
            for m in pool.matches:
                if not m.is_played:
                    continue
                w1 = m.winner == 1
                w2 = m.winner == 2
                t1 = f"<span class='{'winner' if w1 else ''}'>{_esc(m.team1.label())}</span>"
                t2 = f"<span class='{'winner' if w2 else ''}'>{_esc(m.team2.label())}</span>"
                parts.append(
                    f"<tr class='played'><td>{m.court}</td><td>{t1}</td>"
                    f"<td><b>{m.score1} — {m.score2}</b></td><td>{t2}</td></tr>"
                )
        parts.append("</table>")

    return _html_doc(name, "\n".join(parts), date_str)


# ---------------------------------------------------------------------------
# Export tableau éliminatoire
# ---------------------------------------------------------------------------

def export_knockout_bracket_to_html(bracket) -> str:
    from knockout_workflow import final_result

    name = bracket.name or "Tableau éliminatoire"
    date_str = f"Date : {bracket.date}" if bracket.date else ""
    parts: list[str] = []

    # Podium si terminé
    if bracket.is_complete:
        res = final_result(bracket)
        parts.append("<h2>Résultats finaux</h2>")
        if res["winner"]:
            parts.append(f"<p class='podium'>🥇 {_esc(res['winner'].label)}</p>")
        if res["runner_up"]:
            parts.append(f"<p class='podium'>🥈 {_esc(res['runner_up'].label)}</p>")
        if res["third"]:
            parts.append(f"<p class='podium'>🥉 {_esc(res['third'].label)}</p>")
        if res["fourth"]:
            parts.append(f"<p class='podium'>4e &nbsp; {_esc(res['fourth'].label)}</p>")

    # Bracket par tours
    parts.append("<h2>Tableau</h2>")
    parts.append("<div class='bracket'>")
    for rnd in bracket.rounds:
        parts.append(f"<div class='bracket-round'><h3>{_esc(rnd.name)}</h3>")
        for match in rnd.matches:
            is_third = match.position == 0
            parts.append("<div class='bracket-match'>")
            if match.is_bye:
                t1 = match.team1.label if match.team1 else "?"
                parts.append(f"<div class='team bye'><span>{_esc(t1)}</span><span>exempt</span></div>")
                parts.append("<div class='team bye'><span>—</span></div>")
            else:
                t1_label = match.team1.label if match.team1 else "À déterminer"
                t2_label = match.team2.label if match.team2 else "À déterminer"
                w1 = match.is_played and match.winner == match.team1
                w2 = match.is_played and match.winner == match.team2
                s1 = str(match.score1) if match.score1 is not None else ""
                s2 = str(match.score2) if match.score2 is not None else ""
                cls1 = "team winner" if w1 else "team"
                cls2 = "team winner" if w2 else "team"
                prefix = "🏅 " if is_third else ""
                parts.append(
                    f"<div class='{cls1}'><span>{prefix}{_esc(t1_label)}</span><span class='score'>{s1}</span></div>"
                    f"<div class='{cls2}'><span>{_esc(t2_label)}</span><span class='score'>{s2}</span></div>"
                )
            parts.append("</div>")
        parts.append("</div>")
    parts.append("</div>")

    return _html_doc(name, "\n".join(parts), date_str)


def _esc(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
