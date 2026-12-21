"""Étape 2 : échantillon équilibré de segments humains à confier aux générateurs."""
from dataclasses import asdict

import pandas as pd
import streamlit as st

from constructeur import echantillon, prompts
from constructeur.config import DOSSIER_CACHE, sauver_reglages

from . import style
from .donnees import cache, echantillon_courant, vider
from .etape_fournisseurs import actifs

TAILLE_CONSEILLEE = 10


def bornes_taille(n_docs: int, souhaitee: int) -> tuple[int, int, int, int]:
    """(minimum, maximum, valeur, pas) du champ « Taille de l'échantillon », toujours cohérents.

    Un document ne fournit qu'un segment : la taille ne peut pas dépasser le nombre de documents.
    Avec moins de TAILLE_CONSEILLEE documents, le minimum descend à 1 au lieu de faire planter Streamlit."""
    maximum = max(n_docs, 1)
    minimum = min(TAILLE_CONSEILLEE, maximum)
    pas = 10 if maximum >= TAILLE_CONSEILLEE else 1
    valeur = max(minimum, min(int(souhaitee or 0), maximum))
    return minimum, maximum, valeur, pas


def afficher(cfg: dict):
    style.titre_etape(2, "Échantillon équilibré",
                      "Un corpus réel est déséquilibré (au départ, la médecine représentait 70 % des segments de l'UAM). "
                      "L'échantillon retient <strong>un seul segment par document</strong>, avec des quotas par "
                      "discipline proportionnels à la racine carrée du nombre de documents, puis attribue générateurs "
                      "et styles de consigne à tour de rôle : chaque combinaison reçoit le même nombre de segments.")
    segments, _, valides, _ = cache()
    if not segments:
        st.warning("Lancez d'abord l'extraction du corpus (étape 1).")
        return
    ech = echantillon_courant()
    n_docs = len({s.source_file for s in segments})
    if n_docs < TAILLE_CONSEILLEE:
        dossier = cfg.get("dossier_source", "")
        st.warning(f"Seulement {n_docs} document(s) utile(s) dans le corpus extrait"
                   + (f" (dossier source : {dossier})" if dossier else "") + ". "
                   "Vérifiez le dossier source à l'étape 1 puis relancez l'extraction : un échantillon aussi petit "
                   "ne suffit pas pour entraîner un détecteur.")
    ech_cfg = cfg.setdefault("echantillon", {})
    gens = [g["nom"] for g in actifs(cfg)]

    c1, c2, c3 = st.columns([2, 3, 3])
    mini, maxi, valeur, pas = bornes_taille(n_docs, ech_cfg.get("taille", 400))
    taille = c1.number_input("Taille de l'échantillon", mini, maxi, valeur, pas,
                             help=f"{n_docs} documents disponibles. 400 segments donnent un dataset de 800 textes.")
    choisis = c2.multiselect("Générateurs", gens + [n for n in ("claude", "ollama") if n not in gens and any(e["generateur"] == n for e in ech)],
                             gens, placeholder="Choisir un ou plusieurs générateurs", help="Fournisseurs prêts (étape 3). Une génération rédigée hors de l'outil peut "
                                        "porter une étiquette libre (ex. « claude »).")
    styles = c3.multiselect("Styles de consigne", list(prompts.CONSIGNES), [t for t in cfg["generation"]["types_prompt"] if t in prompts.CONSIGNES],
                            format_func=lambda t: prompts.NOMS_STYLES.get(t, t), placeholder="Choisir un ou plusieurs styles",
                            help="« Fidèle » conserve chiffres, sigles et renvois : il corrige le principal raccourci "
                                 "mesuré par l'audit (étape 5). Recommandé.")
    if not gens:
        st.info("Aucun fournisseur n'est prêt : activez-en au moins un à l'étape 3 (une clé gratuite suffit).")

    deja = sum(e["pair_id"] in valides for e in ech)
    b1, b2, b3 = st.columns([2, 2, 3])
    if b1.button("Tirer l'échantillon", type="primary", disabled=not (choisis and styles)):
        if ech and deja and not st.session_state.get("confirmer_tirage"):
            st.session_state.confirmer_tirage = True
            st.warning(f"L'échantillon actuel a déjà {deja} versions IA. Un nouveau tirage peut écarter ces paires. "
                       "Cliquez à nouveau pour confirmer.")
        else:
            st.session_state.confirmer_tirage = False
            nouveau = echantillon.tirer([asdict(s) for s in segments], taille, choisis, styles, cfg["generation"]["graine"])
            echantillon.ecrire(DOSSIER_CACHE, nouveau)
            ech_cfg["taille"] = taille
            cfg["generation"]["types_prompt"] = styles
            sauver_reglages(cfg)
            vider()
            st.rerun()
    if b2.button("Remplacer les segments invalides", disabled=not ech,
                 help="Après un nouveau filtrage : remplace les segments disparus (même discipline, générateur et style)."):
        ech2, n = echantillon.remplacer(ech, [asdict(s) for s in segments], cfg["generation"]["graine"])
        echantillon.ecrire(DOSSIER_CACHE, ech2)
        vider()
        st.toast(f"{n} segment(s) remplacé(s).")
        st.rerun()

    if not ech:
        return
    r = echantillon.resume(ech)
    valides_ech = {e["pair_id"] for e in ech} & {s.pair_id for s in segments}
    style.chiffres([(r["taille"], "segments tirés", "accent"), (len(r["par_discipline"]), "disciplines", ""),
                    (deja, "versions IA déjà faites", "humain"), (r["taille"] - len(valides_ech), "segments devenus invalides",
                                                                  "alerte" if r["taille"] - len(valides_ech) else "")])
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**Par discipline**")
        serie = pd.Series(r["par_discipline"]).sort_values(ascending=False).head(20)
        serie.index = [d.rsplit("/", 1)[-1][:40] for d in serie.index]   # « THESE_BD_UAM/Medecine » → « Medecine »
        st.bar_chart(serie, color="#22d3ee", height=320, horizontal=True)
    with c2:
        st.markdown("**Générateur × style**")
        croise = pd.crosstab(pd.Series([e["generateur"] for e in ech], name="générateur"),
                             pd.Series([prompts.NOMS_STYLES.get(e["prompt_type"], e["prompt_type"]) for e in ech], name="style"))
        st.dataframe(croise, width="stretch")
        faits = pd.Series([e["generateur"] for e in ech if e["pair_id"] in valides]).value_counts()
        st.markdown("**Avancement par générateur**")
        st.dataframe(pd.DataFrame({"prévus": pd.Series(r["par_generateur"]), "faits": faits}).fillna(0).astype(int), width="stretch")
