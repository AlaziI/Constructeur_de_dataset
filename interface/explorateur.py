"""Sélecteur de dossier : navigation dans les dossiers de l'ordinateur depuis l'interface.

L'application tourne sur la machine de l'utilisateur : les dossiers affichés sont donc les siens.
La fenêtre reste ouverte d'une exécution à l'autre grâce à l'état de session. Le choix est transmis
au champ texte par une clé d'attente, car Streamlit interdit de modifier la valeur d'un champ déjà
affiché pendant la même exécution.
"""
from pathlib import Path

import streamlit as st

_COURANT = "explorateur-courant"
_CHOIX = "explorateur-choix"


def point_de_depart(saisie: str) -> Path:
    """Dossier existant le plus proche du chemin saisi ; à défaut, le dossier personnel."""
    if not saisie or not saisie.strip():
        return Path.home()
    chemin = Path(saisie.strip()).expanduser()
    for candidat in (chemin, *chemin.parents):
        try:
            if candidat.is_dir():
                return candidat.resolve()
        except OSError:
            continue
    return Path.home()


def sous_dossiers(dossier: Path, caches: bool = False) -> list[Path]:
    """Sous-dossiers directs, triés par nom ; les dossiers illisibles sont ignorés sans erreur."""
    try:
        entrees = list(dossier.iterdir())
    except OSError:
        return []
    resultat = []
    for entree in entrees:
        if not caches and entree.name.startswith("."):
            continue
        try:
            if entree.is_dir():
                resultat.append(entree)
        except OSError:
            continue
    return sorted(resultat, key=lambda p: p.name.casefold())


def appliquer_choix(cle: str):
    """À appeler avant d'afficher le champ texte : y reporte le dossier choisi dans la fenêtre."""
    choix = st.session_state.pop(_CHOIX, None)
    if choix:
        st.session_state[cle] = choix


def _aller(chemin: Path):
    st.session_state[_COURANT] = str(chemin)


def ouvrir(saisie: str):
    """Ouvre la fenêtre sur le dossier saisi (ou le plus proche qui existe)."""
    _aller(point_de_depart(saisie))


def ouverte() -> bool:
    return _COURANT in st.session_state


def fermer():
    st.session_state.pop(_COURANT, None)


@st.dialog("Choisir le dossier source", width="large", on_dismiss=fermer)
def fenetre():
    """Fenêtre de navigation : on descend dans un sous-dossier d'un clic, on remonte avec « Dossier parent ».

    Elle reste ouverte tant que la clé _COURANT existe, et se ferme par « Choisir », « Annuler » ou la croix."""
    courant = Path(st.session_state[_COURANT])
    if not courant.is_dir():
        courant = point_de_depart(str(courant))
        _aller(courant)

    st.code(str(courant), language=None)
    c1, c2, c3 = st.columns([1, 1, 1.4], vertical_alignment="center")
    c1.button("Dossier parent", icon=":material/arrow_upward:", disabled=courant.parent == courant,
              on_click=_aller, args=(courant.parent,), width="stretch")
    c2.button("Dossier personnel", icon=":material/home:", on_click=_aller, args=(Path.home(),), width="stretch")
    caches = c3.toggle("Afficher les dossiers cachés", key="explorateur-caches")

    enfants = sous_dossiers(courant, caches)
    with st.container(height=320, border=True, key="explorateur-liste"):
        if not enfants:
            st.caption("Aucun sous-dossier ici.")
        for enfant in enfants:
            st.button(enfant.name, icon=":material/folder:", key=f"explorateur-{enfant}", on_click=_aller,
                      args=(enfant,), width="stretch", type="tertiary")

    b1, b2 = st.columns(2)
    if b1.button("Choisir ce dossier", type="primary", icon=":material/check:", width="stretch"):
        st.session_state[_CHOIX] = str(courant)
        fermer()
        st.rerun()
    if b2.button("Annuler", width="stretch"):
        fermer()
        st.rerun()
