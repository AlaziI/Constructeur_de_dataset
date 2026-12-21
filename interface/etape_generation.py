"""Étape 4 : génération des versions IA (fournisseurs en parallèle, ou rédaction manuelle via un assistant web)."""
import copy

import pandas as pd
import streamlit as st

from constructeur import generateurs, pipeline, prompts
from constructeur.config import DOSSIER_CACHE, sauver_reglages
from constructeur.fournisseurs import CATALOGUE

from . import style, taches
from .composants import suivi
from .donnees import cache, echantillon_courant, vider
from .etape_fournisseurs import actifs

TACHE = "generation"


def correspondance(etiquette: str, prets: list[dict]) -> dict | None:
    """Générateur prêt qui correspond à l'étiquette de l'échantillon (nom, ou identifiant de fournisseur)."""
    alias = {"claude": "anthropic"}
    for g in prets:
        if g["nom"] == etiquette:
            return g
    for g in prets:
        if g["fournisseur"] == alias.get(etiquette, etiquette):
            return g
    return None


def afficher(cfg: dict):
    style.titre_etape(4, "Génération des versions IA",
                      "Chaque segment de l'échantillon est confié à son générateur avec son style de consigne. "
                      "Les fournisseurs travaillent <strong>en parallèle</strong> ; chaque réponse est vérifiée "
                      "(français, longueur entre 60 et 150 % de l'original) et enregistrée aussitôt : on peut arrêter "
                      "et reprendre à tout moment sans rien perdre ni repayer.")
    segments, _, valides, toutes = cache()
    ech = echantillon_courant()
    if not ech:
        st.warning("Tirez d'abord un échantillon (étape 2).")
        return
    par_id = {s.pair_id: s for s in segments}
    prets = actifs(cfg)

    lignes, plan = [], {}
    for etiquette in sorted({e["generateur"] for e in ech}):
        prevus = [e for e in ech if e["generateur"] == etiquette and e["pair_id"] in par_id]
        restants = [e for e in prevus if e["pair_id"] not in valides]
        g = correspondance(etiquette, prets)
        f = CATALOGUE.get(g["fournisseur"]) if g else None
        if g:
            for e in restants:
                plan[e["pair_id"]] = (g["nom"], e["prompt_type"])
        duree = len(restants) * 60 / f.rpm if f and f.rpm else None
        lignes.append({"générateur prévu": etiquette, "exécuté par": f"{g['nom']} ({g['modele']})" if g else "non configuré",
                       "offre": f.offre if f else "", "prévus": len(prevus), "faits": len(prevus) - len(restants),
                       "restants": len(restants), "durée minimale": taches.duree_lisible(duree) if duree else "n.d."})
    st.dataframe(pd.DataFrame(lignes), width="stretch", hide_index=True)
    if any(l["exécuté par"] == "non configuré" and l["restants"] for l in lignes):
        st.caption("Les générateurs « non configurés » peuvent être activés à l'étape 3, ou leurs segments rédigés "
                   "manuellement ci-dessous.")

    gen_cfg = cfg["generation"]
    c1, c2 = st.columns([3, 2])
    gen_cfg["mode_confidentiel"] = c1.toggle(
        "Mode confidentiel : n'envoyer que des mots-clés, jamais le texte", gen_cfg.get("mode_confidentiel", False),
        help="Protège les documents, mais les styles « reformulation » et « fidèle » sont alors remplacés.")
    limite = c2.number_input("Segments à traiter maintenant (0 = tous)", 0, max(len(plan), 1), 0,
                             help="Commencez par une dizaine pour vérifier la qualité.")
    noms_plan = {n for n, _ in plan.values()}
    externes = any(getattr(CATALOGUE.get(g["fournisseur"]), "offre", "") != "local" for g in prets if g["nom"] in noms_plan)
    if externes and not gen_cfg["mode_confidentiel"]:
        st.warning("Des extraits des documents seront envoyés aux fournisseurs en ligne sélectionnés. Vérifiez que "
                   "l'université l'autorise, ou activez le mode confidentiel, ou utilisez Ollama.")

    t = taches.obtenir(TACHE)
    if t and (t.active or t.fin):
        suivi(TACHE, "Génération")
        if t.resultat and not t.active and t.resultat.get("arrets"):
            for nom, raison in t.resultat["arrets"].items():
                st.warning(f"**{nom}** s'est arrêté : {raison} Ses segments seront repris au prochain lancement.")
    if not (t and t.active):
        if st.button(f"Générer {min(limite or len(plan), len(plan))} version(s) IA", type="primary", disabled=not plan):
            sauver_reglages(cfg)
            choisis = list(plan.items())[: limite or None]
            sous_plan = dict(choisis)
            cible = [par_id[p] for p in sous_plan]
            noms = {g for g, _ in sous_plan.values()}
            config = copy.deepcopy(cfg)

            def travail(tache):
                objets = [generateurs.creer(g) for g in prets if g["nom"] in noms]
                rapport = {}
                pipeline.generer(cible, objets, config, DOSSIER_CACHE, tache.progression, tache.arret.is_set,
                                 plan=sous_plan, rapport=rapport)
                return rapport
            taches.lancer(TACHE, travail)
            st.rerun()

    if toutes:
        journal = pd.DataFrame([vars(g) for g in toutes])
        dans_ech = journal[journal["pair_id"].isin({e["pair_id"] for e in ech})]
        # Un échec suivi d'une réussite (nouvel essai) n'est plus un problème : on ne compte que les non résolus
        non_resolus = dans_ech[(dans_ech["statut"] != "ok") & ~dans_ech["pair_id"].isin(set(valides))]
        st.markdown("#### Journal des tentatives (échantillon actuel)")
        style.chiffres([(int(dans_ech[dans_ech["statut"] == "ok"]["pair_id"].nunique()), "versions acceptées", "humain"),
                        (int((non_resolus["statut"] == "rejete").sum()), "rejets non résolus (langue, longueur)", "alerte"),
                        (int((non_resolus["statut"] == "erreur").sum()), "erreurs non résolues", "ia" if (non_resolus["statut"] == "erreur").any() else ""),
                        (len(dans_ech), "tentatives au total", "")])
        echecs = non_resolus[["pair_id", "statut", "generator_name", "prompt_type", "detail"]]
        if not echecs.empty:
            with st.expander(f"Détail des rejets et erreurs ({len(echecs)})"):
                st.dataframe(echecs.tail(300), width="stretch", hide_index=True)

    manuel(cfg, ech, par_id, valides)


def manuel(cfg, ech, par_id, valides):
    """Génération sans API : copier la consigne dans un assistant web gratuit, coller sa réponse."""
    with st.expander("Génération manuelle avec un assistant web gratuit (ChatGPT, Gemini, Le Chat, Claude.ai…)"):
        st.markdown('<p class="petit">Pour les segments sans fournisseur configuré : copiez la consigne dans l\'assistant '
                    "de votre choix, collez sa réponse, puis enregistrez. La réponse subit les mêmes contrôles que "
                    "les autres. Indiquez honnêtement l'assistant utilisé : il est enregistré dans le dataset.</p>",
                    unsafe_allow_html=True)
        etiquettes = sorted({e["generateur"] for e in ech})
        c1, c2 = st.columns(2)
        etiquette = c1.selectbox("Segments prévus pour", etiquettes)
        modele = c2.text_input("Assistant utilisé (enregistré dans le dataset)", "chatgpt-web",
                               help="Par exemple : chatgpt-web, gemini-web, le-chat-mistral, claude-ai.")
        restants = [e for e in ech if e["generateur"] == etiquette and e["pair_id"] in par_id and e["pair_id"] not in valides]
        if not restants:
            st.success("Tous les segments de ce générateur ont leur version IA.")
            return
        e = restants[0]
        seg = par_id[e["pair_id"]]
        consigne = prompts.SYSTEME + "\n\n" + prompts.construire(e["prompt_type"], seg.text, seg.word_count,
                                                                  cfg["generation"].get("mode_confidentiel", False))
        st.caption(f"{len(restants)} restant(s) · segment {seg.pair_id} · style « {prompts.NOMS_STYLES.get(e['prompt_type'])} » · {seg.word_count} mots")
        st.code(consigne, language=None, wrap_lines=True)
        reponse = st.text_area("Réponse de l'assistant", key=f"rep-{seg.pair_id}", height=220)
        if st.button("Enregistrer la réponse", disabled=not reponse.strip(), key=f"enr-{seg.pair_id}"):
            g = pipeline.enregistrer_reponse(seg, reponse, f"manuel:{modele.strip() or 'inconnu'}", etiquette,
                                             e["prompt_type"], cfg, DOSSIER_CACHE)
            vider()
            if g.statut == "ok":
                st.toast("Réponse acceptée.")
            else:
                st.error(f"Réponse rejetée : {g.detail}. Demandez une nouvelle version à l'assistant.")
            st.rerun()
