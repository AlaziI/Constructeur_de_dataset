"""Identité visuelle commune avec l'interface du détecteur (dépôt séparé) : thème sombre « tableau de
bord », dégradé cyan → violet, polices Inter et JetBrains Mono servies localement (static/), logo de l'UAM."""
import html

import streamlit as st

CSS = """
<style>
@font-face { font-family: "Inter Variable"; src: url("app/static/inter.woff2") format("woff2"); font-weight: 100 900; font-display: swap; }
@font-face { font-family: "JetBrains Mono Variable"; src: url("app/static/jetbrains-mono.woff2") format("woff2"); font-weight: 100 800; font-display: swap; }
:root {
  --fond: #070a12; --carte: rgba(17, 22, 36, 0.66); --texte: #e6ebf5; --texte-doux: #8b95ab;
  --bordure: rgba(148, 163, 214, 0.14); --bordure-forte: rgba(148, 163, 214, 0.28);
  --cyan: #22d3ee; --violet: #8b5cf6; --accent: #38bdf8; --accent-doux: rgba(56, 189, 248, 0.12);
  --degrade: linear-gradient(120deg, #22d3ee 0%, #6366f1 55%, #a855f7 100%);
  --ia: #ff6b4a; --ia-fond: rgba(255, 107, 74, 0.13); --humain: #34d399; --humain-fond: rgba(52, 211, 153, 0.12);
  --alerte: #fbbf24; --alerte-fond: rgba(251, 191, 36, 0.11); --erreur: #f87171; --erreur-fond: rgba(248, 113, 113, 0.12);
  --mono: "JetBrains Mono Variable", ui-monospace, monospace;
}
html, body, .stApp, .stMarkdown, p, li, label, button, input, textarea, select, h1, h2, h3, h4 {
  font-family: "Inter Variable", system-ui, sans-serif; }
/* Les icônes de Streamlit utilisent une police d'icônes : ne pas la remplacer */
[data-testid="stIconMaterial"], [data-testid="stExpanderIcon"], .material-symbols-rounded, span[class*="Icon"] {
  font-family: "Material Symbols Rounded" !important; }
code, pre, .mono, [data-testid="stMetricValue"] { font-family: var(--mono) !important; }
[data-testid="stAppViewContainer"] {
  background:
    radial-gradient(900px 500px at 8% -10%, rgba(34, 211, 238, 0.16), transparent 60%),
    radial-gradient(800px 500px at 100% 0%, rgba(139, 92, 246, 0.18), transparent 60%),
    linear-gradient(rgba(148, 163, 214, 0.06) 1px, transparent 1px) 0 0 / 32px 32px,
    linear-gradient(90deg, rgba(148, 163, 214, 0.06) 1px, transparent 1px) 0 0 / 32px 32px,
    var(--fond);
}
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 1.6rem; max-width: 1280px; }
h1, h2, h3, h4 { letter-spacing: -0.02em; }

/* En-tête */
.entete { display: flex; align-items: center; justify-content: space-between; gap: 18px; flex-wrap: wrap; margin-bottom: 6px; }
.marque { display: flex; align-items: center; gap: 14px; }
.marque img { width: 52px; height: 52px; border-radius: 50%; background: #fff; padding: 3px; box-shadow: 0 0 0 1px var(--bordure-forte), 0 0 24px rgba(56, 189, 248, 0.25); }
.marque h1 { margin: 0; padding: 0; font-size: 1.45rem; font-weight: 750; }
.degrade { background: var(--degrade); -webkit-background-clip: text; background-clip: text; color: transparent; }
.sous-titre { margin: 2px 0 0; font: 500 0.72rem var(--mono); letter-spacing: 0.06em; text-transform: uppercase; color: var(--texte-doux); }
.etats { display: flex; gap: 8px; flex-wrap: wrap; }
.etat { display: inline-flex; align-items: center; gap: 7px; padding: 6px 11px; border-radius: 999px; border: 1px solid var(--bordure);
        background: var(--carte); font: 600 0.7rem var(--mono); text-transform: uppercase; letter-spacing: 0.05em; color: var(--texte-doux); }
.etat .point { width: 7px; height: 7px; border-radius: 50%; background: var(--texte-doux); }
.etat.ok { color: var(--humain); border-color: rgba(52, 211, 153, 0.35); } .etat.ok .point { background: var(--humain); box-shadow: 0 0 8px var(--humain); animation: pulse 1.6s infinite; }
.etat.attention { color: var(--alerte); border-color: rgba(251, 191, 36, 0.35); } .etat.attention .point { background: var(--alerte); }
@keyframes pulse { 50% { opacity: 0.35; } }

/* Barre d'étapes (segmented control) */
[data-testid="stButtonGroup"] { margin: 10px 0 18px; }
[data-testid="stButtonGroup"] button { border-radius: 12px !important; padding: 8px 14px !important; font-weight: 600;
  background: var(--carte) !important; border: 1px solid var(--bordure) !important; color: var(--texte-doux) !important; }
[data-testid="stButtonGroup"] button[kind$="Active"], [data-testid="stButtonGroup"] button[aria-checked="true"] {
  color: var(--texte) !important; border-color: rgba(56, 189, 248, 0.55) !important;
  box-shadow: 0 0 0 1px rgba(56, 189, 248, 0.35), 0 0 22px rgba(56, 189, 248, 0.22) !important; background: var(--accent-doux) !important; }

/* Cartes et conteneurs */
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) { border-radius: 18px; }
div[data-testid="stExpander"] details { border-radius: 14px; border-color: var(--bordure); background: var(--carte); }
[data-testid="stMetric"] { background: rgba(255, 255, 255, 0.04); border: 1px solid var(--bordure); border-radius: 14px; padding: 12px 16px; }
[data-testid="stMetricLabel"] p { font: 600 0.68rem var(--mono) !important; text-transform: uppercase; letter-spacing: 0.06em; color: var(--texte-doux); }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"], .stFormSubmitButton > button[kind="primary"] {
  background: var(--degrade); border: 0; color: #fff; font-weight: 650; box-shadow: 0 0 22px rgba(99, 102, 241, 0.35); }
.stButton > button[kind="primary"]:hover { filter: brightness(1.08); box-shadow: 0 0 28px rgba(99, 102, 241, 0.55); }
.st-key-explorateur-liste .stButton > button { justify-content: flex-start; padding: 6px 10px; border-radius: 8px; }
.st-key-explorateur-liste .stButton > button > div { justify-content: flex-start; width: 100%; }
.st-key-explorateur-liste .stButton > button:hover { background: var(--accent-doux); }
.st-key-explorateur-liste .stButton { margin-bottom: -10px; }
[data-testid="stProgress"] > div > div > div > div { background: var(--degrade) !important; box-shadow: 0 0 12px rgba(56, 189, 248, 0.6); }
[data-testid="stDataFrame"] { border-radius: 12px; overflow: hidden; }

/* Composants maison */
.titre-etape { display: flex; align-items: center; gap: 12px; margin: 4px 0 2px; }
.titre-etape .num { display: grid; place-items: center; width: 34px; height: 34px; border-radius: 11px; font: 700 0.9rem var(--mono);
  color: var(--cyan); border: 1px solid rgba(34, 211, 238, 0.45); box-shadow: 0 0 16px rgba(34, 211, 238, 0.25); background: var(--accent-doux); }
.titre-etape h2 { margin: 0; padding: 0; font-size: 1.3rem; }
.intro { color: var(--texte-doux); margin: 4px 0 14px; max-width: 980px; }
.chiffres { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 8px 0 14px; }
.chiffre { padding: 13px 15px; border-radius: 13px; background: rgba(255, 255, 255, 0.04); border: 1px solid var(--bordure); }
.chiffre strong { display: block; font: 700 1.45rem var(--mono); letter-spacing: -0.03em; color: var(--texte); }
.chiffre span { font: 500 0.66rem var(--mono); text-transform: uppercase; letter-spacing: 0.06em; color: var(--texte-doux); }
.chiffre.ia strong { color: var(--ia); text-shadow: 0 0 18px rgba(255, 107, 74, 0.4); }
.chiffre.humain strong { color: var(--humain); text-shadow: 0 0 18px rgba(52, 211, 153, 0.35); }
.chiffre.accent strong { color: var(--cyan); text-shadow: 0 0 18px rgba(34, 211, 238, 0.4); }
.chiffre.alerte strong { color: var(--alerte); }
.pastille { display: inline-block; margin: 0 6px 6px 0; padding: 3px 9px; border-radius: 7px; border: 1px solid var(--bordure);
  font: 600 0.68rem var(--mono); text-transform: uppercase; letter-spacing: 0.05em; color: var(--texte-doux); }
.pastille.gratuit, .pastille.local { color: var(--humain); border-color: rgba(52, 211, 153, 0.4); background: var(--humain-fond); }
.pastille.essai { color: var(--alerte); border-color: rgba(251, 191, 36, 0.4); background: var(--alerte-fond); }
.pastille.payant { color: var(--violet); border-color: rgba(139, 92, 246, 0.45); background: rgba(139, 92, 246, 0.12); }
.pastille.ok { color: var(--humain); border-color: rgba(52, 211, 153, 0.4); }
.pastille.ko { color: var(--erreur); border-color: rgba(248, 113, 113, 0.4); }
.fournisseur-titre { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 4px; }
.fournisseur-titre strong { font-size: 1.05rem; }
.petit { color: var(--texte-doux); font-size: 0.84rem; margin: 2px 0; }
.etapes-vivantes { list-style: none; margin: 6px 0 0; padding: 0; display: grid; gap: 8px; }
.etapes-vivantes li { display: flex; gap: 10px; align-items: center; color: var(--texte-doux); }
.etapes-vivantes .puce { display: grid; place-items: center; width: 22px; height: 22px; border-radius: 7px; flex-shrink: 0;
  border: 1px solid var(--bordure-forte); font: 600 0.66rem var(--mono); }
.etapes-vivantes li.fait { color: var(--texte); } .etapes-vivantes li.fait .puce { background: var(--humain); border-color: var(--humain); color: #04120c; }
.etapes-vivantes li.encours { color: var(--texte); } .etapes-vivantes li.encours .puce { border-color: var(--cyan); color: var(--cyan); box-shadow: 0 0 12px rgba(34, 211, 238, 0.5); animation: pulse 1s infinite; }
.journal { font: 0.74rem var(--mono); color: var(--texte-doux); max-height: 190px; overflow: auto; padding: 10px 12px;
  border-radius: 12px; background: rgba(0, 0, 0, 0.25); border: 1px solid var(--bordure); white-space: pre-wrap; }
.paire { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
.paire .texte { padding: 12px 14px; border-radius: 14px; border: 1px solid var(--bordure); background: rgba(255, 255, 255, 0.03);
  font-size: 0.86rem; line-height: 1.55; max-height: 420px; overflow: auto; white-space: pre-wrap; }
.paire .texte.humain { border-color: rgba(52, 211, 153, 0.35); } .paire .texte.ia { border-color: rgba(255, 107, 74, 0.35); }
.paire h4 { margin: 0 0 6px; font: 600 0.72rem var(--mono); text-transform: uppercase; letter-spacing: 0.06em; }
.paire h4.humain { color: var(--humain); } .paire h4.ia { color: var(--ia); }
.verdict-audit { padding: 12px 14px; border-radius: 13px; margin: 8px 0; font-weight: 600; }
.verdict-audit.eleve { background: var(--ia-fond); color: var(--ia); border: 1px solid rgba(255, 107, 74, 0.35); }
.verdict-audit.moyen { background: var(--alerte-fond); color: var(--alerte); border: 1px solid rgba(251, 191, 36, 0.35); }
.verdict-audit.faible { background: var(--humain-fond); color: var(--humain); border: 1px solid rgba(52, 211, 153, 0.35); }
footer { visibility: hidden; }
.pied { margin-top: 34px; padding-top: 14px; border-top: 1px solid var(--bordure); color: var(--texte-doux); font-size: 0.78rem; }
@media (max-width: 720px) { .paire { grid-template-columns: 1fr; } .marque h1 { font-size: 1.1rem; } }
@media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation: none !important; transition: none !important; } }
</style>
"""


# La page est déjà en français : la traduction automatique du navigateur réécrirait le DOM géré par React,
# ce qui fait planter l'interface (« removeChild … n'est pas un enfant de ce nœud »).
SANS_TRADUCTION = """<script>
const d = window.parent.document;
d.documentElement.lang = "fr";
d.documentElement.setAttribute("translate", "no");
d.documentElement.classList.add("notranslate");
if (!d.querySelector('meta[name="google"]')) {
  const m = d.createElement("meta"); m.name = "google"; m.content = "notranslate"; d.head.appendChild(m);
}
</script>"""


def appliquer():
    st.markdown(CSS, unsafe_allow_html=True)
    st.iframe(SANS_TRADUCTION, height=1)


def e(texte) -> str:
    return html.escape(str(texte))


def entete(etats: list[tuple[str, str]]):
    """Logo, titre et pastilles d'état [(texte, "ok" | "attention" | "")]."""
    pastilles = "".join(f'<span class="etat {c}"><span class="point"></span>{e(t)}</span>' for t, c in etats)
    st.markdown(f"""
<div class="entete">
  <div class="marque">
    <img src="app/static/logo-uam.png" alt="Logo de l'Université Abdou Moumouni de Niamey">
    <div>
      <h1>Constructeur de dataset <span class="degrade">Humain vs IA</span></h1>
      <p class="sous-titre">Université Abdou Moumouni de Niamey · Mémoire de Master 2 IFA</p>
    </div>
  </div>
  <div class="etats">{pastilles}</div>
</div>""", unsafe_allow_html=True)


def titre_etape(numero: int, titre: str, intro: str = ""):
    st.markdown(f'<div class="titre-etape"><span class="num">{numero}</span><h2>{e(titre)}</h2></div>'
                + (f'<p class="intro">{intro}</p>' if intro else ""), unsafe_allow_html=True)


def chiffres(elements: list[tuple]):
    """[(valeur, libellé, classe)] → grille de chiffres clés."""
    st.markdown('<div class="chiffres">' + "".join(
        f'<div class="chiffre {c}"><strong>{e(v)}</strong><span>{e(l)}</span></div>' for v, l, c in elements) + "</div>",
        unsafe_allow_html=True)


def pastille(texte: str, classe: str = "") -> str:
    return f'<span class="pastille {classe}">{e(texte)}</span>'


def etapes_vivantes(etapes: list[tuple[str, str, str]]):
    """[(titre, détail, état "fait" | "encours" | "")] → liste d'étapes animée."""
    lignes = "".join(
        f'<li class="{s}"><span class="puce">{"✓" if s == "fait" else i + 1}</span>'
        f'<span><strong>{e(t)}</strong> <span class="mono" style="font-size:.74rem">{e(d)}</span></span></li>'
        for i, (t, d, s) in enumerate(etapes))
    st.markdown(f'<ol class="etapes-vivantes">{lignes}</ol>', unsafe_allow_html=True)


def pied():
    st.markdown('<p class="pied">Outil de recherche local : les documents restent sur cet ordinateur, sauf les extraits '
                "envoyés aux fournisseurs d'IA choisis (rien n'est envoyé avec Ollama ou en mode confidentiel). "
                "Université Abdou Moumouni de Niamey, Mémoire de Master 2 Informatique Fondamentale et Appliquée.</p>",
                unsafe_allow_html=True)
