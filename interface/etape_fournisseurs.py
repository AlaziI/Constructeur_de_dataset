"""Étape 3 : fournisseurs d'IA (clés, modèles disponibles, test, activation)."""
import streamlit as st

from constructeur import generateurs
from constructeur.config import enregistrer_cle, sauver_reglages
from constructeur.fournisseurs import CATALOGUE, OFFRES, lister_modeles, message_erreur, tester

from . import style

ORDRE = {"gratuit": 0, "local": 1, "essai": 2, "payant": 3}


def actifs(cfg: dict) -> list[dict]:
    """Générateurs activés dont la clé est présente."""
    return [g for g in cfg["generateurs"] if g.get("actif") and generateurs.cle_presente(g)]


def afficher(cfg: dict):
    style.titre_etape(3, "Fournisseurs d'IA",
                      "Les versions IA sont produites par plusieurs modèles, pour que le détecteur apprenne le style "
                      "« IA » en général et non celui d'un seul modèle. <strong>Quatre fournisseurs ont une offre gratuite "
                      "sans carte bancaire</strong> (Gemini, Groq, OpenRouter, Mistral) et Ollama fonctionne sur ce PC. "
                      "Leurs quotas sont respectés automatiquement ; quand un quota du jour est épuisé, le fournisseur "
                      "s'arrête et ses segments sont repris le lendemain.")
    st.info("**Confidentialité.** Sauf avec Ollama ou en mode confidentiel, des extraits des documents sont envoyés au "
            "fournisseur. Certaines offres gratuites peuvent réutiliser ces données (indiqué sur chaque carte) : "
            "obtenez l'accord de l'université, désactivez l'option dans la console du fournisseur quand elle existe, "
            "ou préférez Ollama pour les documents sensibles.", icon="🔒")

    n_actifs = len(actifs(cfg))
    style.chiffres([(n_actifs, "générateurs prêts", "accent" if n_actifs else "alerte"),
                    (sum(CATALOGUE.get(g["fournisseur"]) is not None and CATALOGUE[g["fournisseur"]].offre == "gratuit"
                         and g in actifs(cfg) for g in cfg["generateurs"]), "dont gratuits", "humain")])

    modifie = False
    for g in sorted(cfg["generateurs"], key=lambda g: ORDRE.get(getattr(CATALOGUE.get(g["fournisseur"]), "offre", ""), 9)):
        f = CATALOGUE.get(g["fournisseur"])
        if f is None:
            continue
        modifie |= carte(g, f)
    if modifie:
        sauver_reglages(cfg)


def carte(g: dict, f) -> bool:
    cle_ok = generateurs.cle_presente(g)
    modele_avant, actif_avant = g["modele"], g.get("actif", False)
    with st.container(border=True):
        st.markdown(
            f'<div class="fournisseur-titre"><strong>{style.e(f.nom)}</strong>'
            f'{style.pastille(OFFRES[f.offre], f.offre)}'
            f'{style.pastille("clé enregistrée" if cle_ok and f.variable_cle else "sans clé" if not f.variable_cle else "clé absente", "ok" if cle_ok else "ko")}'
            f'{style.pastille("actif" if g.get("actif") and cle_ok else "inactif", "ok" if g.get("actif") and cle_ok else "")}</div>'
            f'<p class="petit">{style.e(f.quotas)}</p><p class="petit">🔒 {style.e(f.donnees)}</p>',
            unsafe_allow_html=True)
        c1, c2, c3 = st.columns([5, 5, 3])
        with c1:
            if f.variable_cle:
                saisie = st.text_input(f"Clé {f.variable_cle}", type="password", key=f"cle-{g['nom']}",
                                       placeholder="clé enregistrée (saisir pour remplacer)" if cle_ok else "collez votre clé ici")
                b1, b2 = st.columns(2)
                if b1.button("Enregistrer la clé", key=f"enr-{g['nom']}", disabled=not saisie):
                    enregistrer_cle(f.variable_cle, saisie.strip())
                    st.toast(f"Clé {f.variable_cle} enregistrée dans .env (lisible par vous seul).")
                    st.rerun()
                b2.link_button("Obtenir une clé", f.obtenir_cle)
            else:
                st.caption("Aucune clé : le modèle tourne sur cet ordinateur.")
                st.link_button("Installer Ollama", f.obtenir_cle)
        with c2:
            listes = st.session_state.setdefault("modeles", {})
            options = listes.get(f.id, [])
            if options:
                choix = options if g["modele"] in options else [g["modele"]] + options
                g["modele"] = st.selectbox("Modèle", choix, index=choix.index(g["modele"]), key=f"mod-{g['nom']}")
            else:
                g["modele"] = st.text_input("Modèle", g["modele"], key=f"modtxt-{g['nom']}",
                                            help=f"Suggestion : {f.modele_suggere}. Cliquez sur « Lister » pour voir ceux disponibles.")
            if st.button("Lister les modèles disponibles", key=f"lst-{g['nom']}", disabled=not cle_ok):
                try:
                    listes[f.id] = lister_modeles(f)
                    st.toast(f"{len(listes[f.id])} modèle(s) disponibles chez {f.nom}.")
                except Exception as e:
                    st.error(message_erreur(e))
                st.rerun()
        with c3:
            g["actif"] = st.toggle("Utiliser", g.get("actif", False) and cle_ok, disabled=not cle_ok, key=f"act-{g['nom']}")
            if st.button("Tester", key=f"tst-{g['nom']}", disabled=not cle_ok):
                with st.spinner("Appel de test…"):
                    ok, msg = tester(f, g["modele"])
                (st.success if ok else st.error)(msg)
    return g["modele"] != modele_avant or g.get("actif", False) != actif_avant
