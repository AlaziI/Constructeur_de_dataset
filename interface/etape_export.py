"""Étape 6 : export du dataset (format simple texte / provenance, format complet, Hugging Face)."""
import io
import zipfile

import pandas as pd
import streamlit as st

from constructeur import export
from constructeur.config import DOSSIER_SORTIE, sauver_reglages

from . import style
from .donnees import cache

MODES = {"auto": "Automatique (petit dossier = une thèse, sinon fichier)", "dossier": "Par dossier", "document": "Par fichier"}


def afficher(cfg: dict):
    style.titre_etape(6, "Export du dataset",
                      "Le dataset associe chaque texte à sa provenance. Les ensembles d'entraînement, de validation et "
                      "de test sont séparés <strong>par thèse</strong> : un même travail (ou ses différentes versions) "
                      "n'apparaît jamais à la fois en entraînement et en test.")
    segments, _, valides, _ = cache()
    exp = cfg["export"]
    with st.expander("Réglages de l'export", expanded=False):
        c1, c2 = st.columns(2)
        exp["ratio_validation"] = c1.slider("Validation", 0.05, 0.3, exp["ratio_validation"], 0.05)
        exp["ratio_test"] = c1.slider("Test", 0.05, 0.3, exp["ratio_test"], 0.05)
        exp["ratio_train"] = round(1 - exp["ratio_validation"] - exp["ratio_test"], 2)
        c1.caption(f"Entraînement : {exp['ratio_train']:.0%}")
        exp["regrouper_par"] = c2.selectbox("Unité du découpage", list(MODES), list(MODES).index(exp.get("regrouper_par", "auto")),
                                            format_func=MODES.get)
        inclure_seuls = c2.checkbox("Inclure aussi les segments humains sans version IA", False,
                                    help="Utile pour inspecter les textes ; le dataset devient déséquilibré.")
        if st.button("Enregistrer ces réglages"):
            sauver_reglages(cfg)
            st.toast("Réglages enregistrés.")
    df = export.construire(segments, valides, exp["garder_paires_completes"] and not inclure_seuls,
                           tirets_uniformes=exp.get("tirets_uniformes", True))
    if df.empty:
        st.info("Rien à exporter pour l'instant : générez d'abord des versions IA (étape 4).")
        return
    ratios = (exp["ratio_train"], exp["ratio_validation"], exp["ratio_test"])
    df = export.attribuer_ensembles(df, ratios, cfg["generation"]["graine"], exp.get("regrouper_par", "auto"))
    stats = export.statistiques(df)
    mots_ia = stats["mots_moyens"]["ia"]
    style.chiffres([(stats["lignes"], "textes", "accent"), (stats["par_label"].get("0", 0), "humains", "humain"),
                    (stats["par_label"].get("1", 0), "IA", "ia"), (stats["documents_sources"], "documents sources", ""),
                    (f"{stats['mots_moyens']['humain']:.0f} / " + ("n.d." if mots_ia != mots_ia else f"{mots_ia:.0f}"), "mots moyens H / IA", "")])
    for probleme in export.verifier(df):
        st.warning(probleme)

    simple = export.format_simple(df)
    st.markdown("#### Un texte et sa provenance par ligne")
    st.dataframe(simple.head(30), width="stretch", hide_index=True,
                 column_config={"texte": st.column_config.TextColumn("texte", width="large")})
    st.download_button("Télécharger le dataset (texte, provenance) au format CSV", simple.to_csv(index=False).encode("utf-8"),
                       f"{export.NOM_SIMPLE}.csv", "text/csv", type="primary")

    st.markdown("#### Format complet (traçabilité, ensembles, fiche du dataset)")
    c1, c2 = st.columns(2)
    c1.dataframe(pd.DataFrame(stats["par_split"]).T, width="stretch")
    c2.dataframe(pd.DataFrame(stats["par_generateur"], index=["textes"]).T, width="stretch")
    if st.button("Écrire tous les formats (CSV, Parquet, Hugging Face, métadonnées, audit)"):
        with st.spinner("Écriture et audit des raccourcis…"):
            export.exporter(df, DOSSIER_SORTIE, cfg)
        st.success(f"Fichiers écrits dans {DOSSIER_SORTIE}")
    if (DOSSIER_SORTIE / f"{export.NOM}.csv").exists():
        tampon = io.BytesIO()
        with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(DOSSIER_SORTIE.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(DOSSIER_SORTIE))
        st.download_button("Télécharger tous les formats (zip)", tampon.getvalue(), f"{export.NOM}.zip", "application/zip")
        fiche = DOSSIER_SORTIE / "hf" / "README.md"
        if fiche.exists():
            with st.expander("Fiche du dataset (README Hugging Face)"):
                st.markdown(fiche.read_text(encoding="utf-8").split("---", 2)[-1])
