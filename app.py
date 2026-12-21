"""Constructeur de dataset francophone (Humain vs IA) : interface.

Lancement :  ./lancer.sh   (ou : .venv/bin/python -m streamlit run app.py)

Parcours en six étapes : corpus humain → échantillon équilibré → fournisseurs d'IA → génération →
contrôle qualité → export. Même identité visuelle que l'interface du détecteur (dépôt séparé).
"""
import sys
from pathlib import Path

import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))

from constructeur.config import charger_config, charger_env  # noqa: E402
from interface import (etape_controle, etape_corpus, etape_echantillon, etape_export, etape_fournisseurs,  # noqa: E402
                       etape_generation, style, taches)
from interface.donnees import cache, echantillon_courant  # noqa: E402

st.set_page_config(page_title="Constructeur de dataset (UAM)", page_icon="static/favicon-uam.png", layout="wide")
charger_env()
if "config" not in st.session_state:
    st.session_state.config = charger_config()
cfg = st.session_state.config
style.appliquer()

segments, _, valides, _ = cache()
ech = echantillon_courant()
prets = etape_fournisseurs.actifs(cfg)
faits = sum(e["pair_id"] in valides for e in ech)
en_cours = [n for n in ("extraction", "generation") if (t := taches.obtenir(n)) and t.active]
style.entete([
    (f"{len(segments):,} segments".replace(",", " "), "ok" if segments else "attention"),
    (f"{faits}/{len(ech)} paires" if ech else "pas d'échantillon", "ok" if ech and faits == len(ech) else "attention" if ech else ""),
    (f"{len(prets)} générateur(s) prêt(s)", "ok" if prets else "attention"),
] + [(f"{n} en cours", "ok") for n in en_cours])

ETAPES = {
    "corpus": ("1 · Corpus", etape_corpus),
    "echantillon": ("2 · Échantillon", etape_echantillon),
    "fournisseurs": ("3 · Fournisseurs IA", etape_fournisseurs),
    "generation": ("4 · Génération", etape_generation),
    "controle": ("5 · Contrôle qualité", etape_controle),
    "export": ("6 · Export", etape_export),
}
choix = st.segmented_control("Étapes", list(ETAPES), format_func=lambda k: ETAPES[k][0], default="corpus",
                             key="etape", label_visibility="collapsed") or "corpus"
ETAPES[choix][1].afficher(cfg)
style.pied()
