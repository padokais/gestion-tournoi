"""
Fin de tournoi sur l'écran public : un grand « Bravo à tous ! » et un joueur
de badminton épuisé, assis par terre, qui reprend son souffle.

Tout est en HTML, SVG et CSS (aucun script, aucune image externe) : le dessin
s'affiche aussi dans l'exécutable hors ligne. Les animations s'arrêtent si
l'ordinateur demande de réduire les mouvements.

Au badminton, c'est un GIF seul (assets/joueurs_epuises.gif), qui porte déjà
son « Bravo à tous ! ». Il est affiché avec st.image : Streamlit le sert par une
adresse stable, il n'est donc ni renvoyé ni relancé à chaque rafraîchissement
de l'écran public. Il occupe 75 % de la hauteur laissée libre sous le classement.

Pour les autres jeux, st.html supprimant les balises SVG, le dessin est glissé
dans une balise <img> (SVG encodé en base64), animations comprises.
"""

from __future__ import annotations

from base64 import b64encode
from html import escape

from app_paths import resource_root

BADMINTON_GIF = resource_root() / "assets" / "joueurs_epuises.gif"
_GIF_ALT = "Fin du tournoi : bravo à tous !"
_GIF_RATIO = 640 / 357  # largeur / hauteur
_GIF_SHARE = 0.75  # part de la hauteur restante donnée au GIF
# Hors classement : titre, sous-titre, légende du départage, marges et pied de page.
_PAGE_FIXED_PX = 230

_CONFETTI_COLORS = ["#e74c3c", "#f1c40f", "#2ecc71", "#3498db", "#9b59b6", "#e67e22"]
_CONFETTI_COUNT = 28

_CSS = """
<style>
.bravo { position:relative; overflow:hidden; text-align:center; margin:28px 0 8px;
         padding:24px 12px 8px; border-radius:16px;
         background:linear-gradient(180deg,#fffbea 0%,#fff 100%); }
.bravo .bravo-title { font-size:clamp(2.6rem,6vw,4.8rem) !important; margin:0; line-height:1.15; font-weight:900;
            background:linear-gradient(90deg,#e74c3c,#f39c12,#27ae60,#2980b9,#8e44ad);
            -webkit-background-clip:text; background-clip:text; color:transparent;
            animation:bravo-bounce 1.6s ease-in-out infinite; display:inline-block; }
.bravo p  { font-size:clamp(1.1rem,2.4vw,1.6rem); color:#555; margin:10px 0 0; }
.bravo img { width:min(520px,90%); height:auto; margin-top:6px; }
.confetti { position:absolute; top:-12px; width:10px; height:16px; opacity:.9;
            animation:confetti-fall linear infinite; }


@keyframes bravo-bounce { 0%,100% { transform:translateY(0) rotate(-1deg); }
                          50%     { transform:translateY(-8px) rotate(1deg); } }
@keyframes confetti-fall { 0%   { transform:translateY(0) rotate(0); }
                           100% { transform:translateY(560px) rotate(720deg); } }

@media (prefers-reduced-motion: reduce) {
  .bravo * { animation:none !important; }
  .confetti { display:none; }
}
</style>"""

# Joueur assis par terre, jambes allongées, raquette lâchée à côté de lui.
_PLAYER_SVG = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 210">
  <style>
.breath   { transform-box:fill-box; transform-origin:50% 100%; animation:breath 1.1s ease-in-out infinite; }
.pant     { transform-box:fill-box; transform-origin:center; animation:pant .55s ease-in-out infinite; }
.drop     { animation:drop 1.8s ease-in infinite; }
.drop.d2  { animation-delay:.6s; }
.drop.d3  { animation-delay:1.2s; }
.shuttle  { transform-box:fill-box; transform-origin:center; animation:hop 2.4s ease-in-out infinite; }
.sigh     { animation:sigh 3s ease-in-out infinite; }
@keyframes breath { 0%,100% { transform:scale(1,1); } 50% { transform:scale(1.03,1.06); } }
@keyframes pant   { 0%,100% { transform:scaleY(.5); } 50% { transform:scaleY(1.15); } }
@keyframes drop   { 0% { transform:translateY(0); opacity:0; } 15% { opacity:1; }
                    100% { transform:translateY(34px); opacity:0; } }
@keyframes hop    { 0%,70%,100% { transform:translateY(0) rotate(0); }
                    80% { transform:translateY(-14px) rotate(-25deg); } 90% { transform:translateY(0) rotate(10deg); } }
@keyframes sigh   { 0%,100% { opacity:0; transform:translateY(4px); } 30%,70% { opacity:1; transform:translateY(0); } }
    @media (prefers-reduced-motion: reduce) { * { animation:none !important; } }
  </style>
  <ellipse cx="160" cy="188" rx="130" ry="11" fill="#000" opacity=".08"/>
  <g class="breath">
    <!-- jambes, chaussures -->
    <path d="M150 160 L232 172" stroke="#f2c9a0" stroke-width="15" stroke-linecap="round"/>
    <path d="M146 166 L222 184" stroke="#f2c9a0" stroke-width="15" stroke-linecap="round"/>
    <ellipse cx="240" cy="168" rx="12" ry="9" fill="#fff" stroke="#333" stroke-width="2"/>
    <ellipse cx="230" cy="182" rx="12" ry="9" fill="#fff" stroke="#333" stroke-width="2"/>
    <ellipse cx="152" cy="160" rx="27" ry="16" fill="#1f2937"/>
    <!-- buste penché en arrière, bras ballants -->
    <path d="M118 104 L96 168" stroke="#f2c9a0" stroke-width="12" stroke-linecap="round"/>
    <ellipse cx="134" cy="128" rx="29" ry="38" fill="#2f80ed" transform="rotate(-18 134 128)"/>
    <path d="M152 108 L186 146" stroke="#f2c9a0" stroke-width="12" stroke-linecap="round"/>
    <!-- tête renversée, yeux fermés, bouche qui halète -->
    <circle cx="116" cy="70" r="27" fill="#f2c9a0"/>
    <path d="M90 64 Q96 38 122 42 Q142 46 143 62 Q128 52 112 56 Q98 58 90 64 Z" fill="#5b3a22"/>
    <path d="M90 61 Q116 49 142 59" stroke="#e74c3c" stroke-width="6" fill="none" stroke-linecap="round"/>
    <path d="M101 70 q5 4 10 0" stroke="#333" stroke-width="2.5" fill="none" stroke-linecap="round"/>
    <path d="M119 70 q5 4 10 0" stroke="#333" stroke-width="2.5" fill="none" stroke-linecap="round"/>
    <circle cx="101" cy="80" r="4.5" fill="#f5a3a3" opacity=".8"/>
    <circle cx="133" cy="80" r="4.5" fill="#f5a3a3" opacity=".8"/>
    <ellipse class="pant" cx="117" cy="86" rx="6" ry="6" fill="#7f1d1d"/>
  </g>
  <!-- gouttes de sueur -->
  <path class="drop"    d="M150 40 q-5 8 0 11 q5 -3 0 -11 z" fill="#5dade2"/>
  <path class="drop d2" d="M82 46 q-5 8 0 11 q5 -3 0 -11 z"  fill="#5dade2"/>
  <path class="drop d3" d="M140 26 q-4 7 0 9 q4 -2 0 -9 z"  fill="#5dade2"/>
  <text class="sigh" x="158" y="30" font-family="sans-serif" font-size="18" font-style="italic" fill="#888">pfiou…</text>
  {racket}
</svg>"""

_RACKET_SVG = """
  <!-- raquette lâchée et volant qui sautille -->
  <path d="M186 146 L206 132" stroke="#333" stroke-width="5" stroke-linecap="round"/>
  <ellipse cx="226" cy="114" rx="17" ry="24" fill="none" stroke="#e11d48" stroke-width="4"
           transform="rotate(52 226 114)"/>
  <path d="M214 100 L238 128 M208 108 L232 136 M222 94 L244 120 M206 120 L236 104 M212 130 L244 112"
        stroke="#e11d48" stroke-width="1" opacity=".5"/>
  <g class="shuttle">
    <path d="M276 150 L296 138 L300 160 Z" fill="#fff" stroke="#999" stroke-width="1.5"/>
    <circle cx="276" cy="156" r="6" fill="#f5f5f5" stroke="#999" stroke-width="1.5"/>
  </g>"""


def celebration_html(message: str = "Bravo à tous !", subtitle: str = "Merci d'avoir joué, et à la prochaine !",
                     *, badminton: bool = True) -> str:
    """Bloc HTML de fin de tournoi, à afficher sous le classement."""
    confetti = "".join(
        f'<span class="confetti" style="left:{(index * 37) % 100}%;'
        f"background:{_CONFETTI_COLORS[index % len(_CONFETTI_COLORS)]};"
        f"animation-duration:{3 + (index * 7) % 4}s;animation-delay:{(index * 0.37) % 3:.2f}s;"
        f'transform:rotate({index * 29}deg)"></span>'
        for index in range(_CONFETTI_COUNT)
    )
    player_svg = _PLAYER_SVG.replace("{racket}", _RACKET_SVG if badminton else "")
    player = (
        '<img alt="Un joueur de badminton épuisé reprend son souffle" '
        f'src="data:image/svg+xml;base64,{b64encode(player_svg.encode("utf-8")).decode("ascii")}">'
    )
    return (
        _CSS
        + '<div class="bravo">'
        + confetti
        + f'<div class="bravo-title">🎉 {escape(message)} 🎉</div>'
        + f"<p>{escape(subtitle)}</p>"
        + player
        + "</div>"
    )


def render_celebration(st, *, badminton: bool = True, space_above: int = 0) -> None:
    """Fin de tournoi, sous les résultats ; space_above = hauteur (pixels) du classement ou du podium."""
    if badminton and BADMINTON_GIF.exists():
        # Largeur déduite de la hauteur visée : 75 % de la place restante dans la fenêtre,
        # sans jamais dépasser la largeur de la page ni descendre sous 320 px.
        free = f"(100vh - {_PAGE_FIXED_PX + space_above}px)"
        width = f"max(320px, calc({free} * {_GIF_SHARE} * {_GIF_RATIO:.4f}))"
        st.html(f"<style>.stElementContainer:has(img[alt='{_GIF_ALT}']) div {{ width:100% !important;"
                f" max-width:none !important; }} img[alt='{_GIF_ALT}'] {{ width:min(100%, {width}) !important;"
                " height:auto; display:block; margin:24px auto 0; }</style>")
        st.image(str(BADMINTON_GIF), width="stretch", alt=_GIF_ALT)
        return
    st.html(celebration_html(badminton=badminton))
