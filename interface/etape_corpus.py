"""Étape 1 : lecture du corpus de documents humains (extraction, nettoyage, découpage, filtres)."""
from collections import Counter
from pathlib import Path

import pandas as pd
import streamlit as st

from constructeur import pipeline
from constructeur.config import DOSSIER_CACHE, sauver_reglages
from constructeur.extraction import (EXTENSIONS, EXTENSIONS_IMAGES, FAMILLES, compter_par_extension, etat_formats,
                                     infos_dossier)

from . import explorateur, style, taches
from .composants import suivi
from .donnees import cache, dossier_par_defaut

TACHE = "extraction"
CLE_DOSSIER = "saisie-dossier-source"


@st.cache_data(show_spinner="Inventaire du dossier…", ttl=600)
def inventaire(dossier: str) -> dict:
    return compter_par_extension(Path(dossier))


def afficher(cfg: dict):
    style.titre_etape(1, "Corpus de documents humains",
                      "Indiquez le dossier des travaux universitaires authentiques (thèses, mémoires, rapports). "
                      "<strong>Tous les sous-dossiers sont parcourus</strong> ; chaque texte est nettoyé (pages de garde, "
                      "dédicaces, sommaire, bibliographie, en-têtes, citations), découpé en segments de 200 à 400 mots, "
                      "puis filtré : français uniquement, sans doublon, sans texte corrompu par un mauvais OCR.")
    explorateur.appliquer_choix(CLE_DOSSIER)
    if CLE_DOSSIER not in st.session_state:
        st.session_state[CLE_DOSSIER] = str(dossier_par_defaut(cfg))
    c_saisie, c_parcourir = st.columns([6, 1], vertical_alignment="bottom")
    saisie = c_saisie.text_input("Dossier source", key=CLE_DOSSIER,
                                 help="Par exemple /home/utilisateur/corpus_universitaire. "
                                      "Saisissez le chemin ou choisissez-le avec « Parcourir… ».")
    if c_parcourir.button("Parcourir…", icon=":material/folder_open:", width="stretch",
                          help="Naviguer dans vos dossiers pour choisir le dossier source"):
        explorateur.ouvrir(saisie)
    if explorateur.ouverte():
        explorateur.fenetre()
    dossier = Path(saisie.strip()).expanduser()
    if str(dossier) != cfg.get("dossier_source"):
        cfg["dossier_source"] = str(dossier)
        sauver_reglages(cfg)

    with st.expander("Ajouter des fichiers dans ce dossier"):
        deposes = st.file_uploader("Documents", accept_multiple_files=True, type=sorted(e.lstrip(".") for e in EXTENSIONS),
                                   label_visibility="collapsed")
        if deposes and st.button("Copier les fichiers déposés"):
            dossier.mkdir(parents=True, exist_ok=True)
            for f in deposes:
                (dossier / Path(f.name).name).write_bytes(f.getbuffer())
            inventaire.clear()
            st.success(f"{len(deposes)} fichier(s) copié(s).")

    if not dossier.is_dir():
        st.warning("Ce dossier n'existe pas.")
        return
    compte = inventaire(str(dossier))
    formats = etat_formats()
    ext_cfg = cfg.setdefault("extraction", {})
    lignes = []
    for famille, exts in FAMILLES.items():
        n = sum(compte.get(e, 0) for e in exts)
        if n:
            lisible = all(formats.get(e, (True,))[0] for e in exts)
            lignes.append((famille, n, lisible))
    st.markdown(" ".join(style.pastille(f"{f} · {n}", "ok" if ok else "ko") for f, n, ok in lignes), unsafe_allow_html=True)

    with st.expander("Réglages de lecture et de nettoyage (valeurs issues de l'expérience sur le corpus de l'UAM)"):
        c1, c2, c3 = st.columns(3)
        nett, dec = cfg["nettoyage"], cfg["decoupage"]
        nett["ocr"] = c1.toggle("Lire les PDF scannés (OCR)", nett.get("ocr", False),
                                help="Déconseillé : lent, et les erreurs de reconnaissance deviennent un indice « humain » "
                                     "pour le détecteur.")
        ext_cfg["images"] = c1.toggle("Lire les images (OCR)", ext_cfg.get("images", False),
                                      help="Dans le corpus de l'UAM, les images sont surtout des photos.")
        ext_cfg["processus"] = c1.slider("Fichiers lus en parallèle", 1, 4, ext_cfg.get("processus", 2),
                                         help="2 conseillé avec 8 Go de mémoire.")
        dec["segments_max_par_document"] = c2.number_input("Segments max. par document", 0, 1000,
                                                           dec.get("segments_max_par_document", 10))
        dec["mots_min"] = c2.number_input("Mots min. par segment", 50, 1000, dec["mots_min"], 10)
        dec["mots_max"] = c2.number_input("Mots max. par segment", 100, 2000, dec["mots_max"], 10)
        for cle, titre in [("exclure_fichiers_liminaires", "Ignorer les fichiers « Dédicace », « Page de garde »…"),
                           ("couper_pages_liminaires", "Retirer les pages avant l'introduction"),
                           ("couper_bibliographie", "Retirer la bibliographie"), ("couper_annexes", "Retirer les annexes"),
                           ("supprimer_citations", "Retirer les citations (Auteur, 2019) et [12]")]:
            nett[cle] = c3.checkbox(titre, nett.get(cle, True))
        if st.button("Enregistrer ces réglages"):
            sauver_reglages(cfg)
            st.toast("Réglages enregistrés.")

    t = taches.obtenir(TACHE)
    if t and (t.active or t.fin):
        suivi(TACHE, "Extraction du corpus")
    if not (t and t.active):
        c1, c2 = st.columns([1, 3])
        if c1.button("Extraire et découper", type="primary", disabled=not lignes):
            sauver_reglages(cfg)
            extensions = EXTENSIONS - (set() if ext_cfg.get("images") else EXTENSIONS_IMAGES)

            def travail(tache):
                return pipeline.ingerer(dossier, cfg, DOSSIER_CACHE, tache.progression, extensions,
                                        ext_cfg.get("processus", 2), tache.arret.is_set)
            taches.lancer(TACHE, travail)
            st.rerun()
        c2.caption("Les fichiers déjà lus sont repris instantanément depuis le cache : une extraction interrompue "
                   "ou relancée avec de nouveaux filtres ne relit que ce qui a changé.")

    segments, rapports, _, _ = cache()
    if rapports:
        bilan(segments, rapports)


def bilan(segments, rapports):
    methodes = Counter(r.methode for r in rapports)
    avert = lambda mot: sum(any(mot in a for a in r.avertissements) for r in rapports)  # noqa: E731
    st.markdown("#### Bilan de la dernière extraction")
    style.chiffres([
        (f"{len(rapports):,}".replace(",", " "), "fichiers parcourus", ""),
        (f"{len(segments):,}".replace(",", " "), "segments humains", "humain"),
        (f"{len({s.source_file for s in segments}):,}".replace(",", " "), "documents utiles", "accent"),
        (methodes.get("exclu", 0), "exclus par leur nom", ""),
        (methodes.get("scanné", 0), "PDF scannés ignorés", ""),
        (avert("double"), "fichiers avec doublons", ""),
        (avert("inexploitable"), "avec texte corrompu", "alerte"),
        (methodes.get("erreur", 0) + methodes.get("non lu", 0), "illisibles", "alerte"),
    ])
    tableau = pd.DataFrame([{"dossier": infos_dossier(r.fichier)["source_dir"], "segments": r.segments, "mots": r.mots}
                            for r in rapports])
    par_dossier = (tableau.groupby("dossier").agg(fichiers=("segments", "size"), segments=("segments", "sum"))
                   .sort_values("segments", ascending=False).reset_index())
    c1, c2 = st.columns([3, 2])
    c1.dataframe(par_dossier, width="stretch", hide_index=True, height=300)
    with c2:
        if segments:
            i = st.number_input("Aperçu du segment n°", 0, len(segments) - 1, 0)
            s = segments[i]
            st.caption(f"{s.source_file} · segment {s.chunk_index} · {s.word_count} mots · {s.extraction_method}")
            st.markdown(f'<div class="paire" style="grid-template-columns:1fr"><div class="texte humain">{style.e(s.text)}</div></div>',
                        unsafe_allow_html=True)
    with st.expander("Détail par fichier (avertissements)"):
        st.dataframe(pd.DataFrame([{"fichier": r.fichier, "lecture": r.methode, "mots": r.mots, "segments": r.segments,
                                    "avertissements": " ".join(r.avertissements)} for r in rapports]),
                     width="stretch", hide_index=True)
