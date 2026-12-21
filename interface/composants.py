"""Composants partagés : suivi en direct d'une tâche d'arrière-plan."""
import streamlit as st

from . import style, taches
from .donnees import vider


def suivi(nom: str, titre: str):
    """Affiche l'avancement d'une tâche, rafraîchi chaque seconde, avec un bouton d'arrêt.

    À la fin de la tâche, l'application est rechargée une fois pour afficher les nouveaux résultats."""

    @st.fragment(run_every=1.0)
    def _panneau():
        t = taches.obtenir(nom)
        if t is None:
            return
        with st.container(border=True):
            etat = "en cours" if t.active else ("interrompue" if t.arret.is_set() else "échec" if t.erreur else "terminée")
            st.markdown(f"**{style.e(titre)}** : {etat} · {taches.duree_lisible(t.duree())}"
                        + (f" · reste environ {taches.duree_lisible(t.restant())}" if t.restant() else ""))
            st.progress(t.fraction, text=t.message[:160])
            if t.erreur:
                st.error(t.erreur)
            journal = "\n".join(list(t.journal)[-12:])
            if journal:
                st.markdown(f'<div class="journal">{style.e(journal)}</div>', unsafe_allow_html=True)
            if t.active:
                if st.button("Arrêter", key=f"arret-{nom}", help="Le travail déjà fait est conservé : relancer reprend où l'on s'est arrêté."):
                    t.arret.set()
                    t.progression(t.fraction, "Arrêt demandé : fin de l'élément en cours…")
            elif not st.session_state.get(f"vu-{nom}-{t.debut}"):
                st.session_state[f"vu-{nom}-{t.debut}"] = True
                vider()
                st.rerun(scope="app")

    _panneau()
