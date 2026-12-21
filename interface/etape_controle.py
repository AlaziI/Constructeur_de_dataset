"""Étape 5 : contrôle qualité (lecture des paires, audit des raccourcis)."""
import pandas as pd
import streamlit as st

from constructeur import audit, prompts

from . import style
from .donnees import cache, echantillon_courant


@st.cache_data(show_spinner="Audit des raccourcis…", max_entries=4)
def _audit(paires: tuple) -> dict:
    return audit.auditer(list(paires))


def afficher(cfg: dict):
    style.titre_etape(5, "Contrôle qualité",
                      "Avant d'exporter : lire quelques paires, puis vérifier que la provenance ne se devine pas "
                      "à la seule forme des textes. Si un classifieur qui ne voit que des chiffres, des majuscules ou "
                      "des parenthèses reconnaît déjà l'IA, le détecteur risque d'apprendre ces indices plutôt que le style.")
    segments, _, valides, toutes = cache()
    ech = {e["pair_id"]: e for e in echantillon_courant()}
    par_id = {s.pair_id: s for s in segments}
    paires = [(par_id[p], g, ech.get(p, {})) for p, g in valides.items() if p in par_id and (not ech or p in ech)]
    if not paires:
        st.info("Aucune paire complète pour l'instant : lancez la génération (étape 4).")
        return

    onglet_audit, onglet_paires, onglet_stats = st.tabs(["Audit des raccourcis", "Lire les paires", "Statistiques"])

    with onglet_audit:
        r = _audit(tuple((s.pair_id, s.text, g.text) for s, g, _ in paires))
        if "erreur" in r:
            st.info(r["erreur"])
        else:
            niveau, phrase = audit.verdict(r["auc_tous"])
            style.chiffres([(f"{r['auc_tous']:.3f}", "AUC des seuls indices de forme", "ia" if niveau == "eleve" else "alerte" if niveau == "moyen" else "humain"),
                            (f"{r['auc_normalise']:.3f}", "après neutralisation chiffres / parenthèses", ""),
                            (r["paires"], "paires auditées", "accent")])
            st.markdown(f'<div class="verdict-audit {niveau}">{style.e(phrase)}</div>', unsafe_allow_html=True)
            tableau = pd.DataFrame([{"indice": audit.INDICES[k], "AUC seul": round(v, 3),
                                     "moyenne humain": round(r["moyennes"][k]["humain"], 2),
                                     "moyenne IA": round(r["moyennes"][k]["ia"], 2)}
                                    for k, v in sorted(r["par_indice"].items(), key=lambda kv: -kv[1])])
            st.dataframe(tableau, width="stretch", hide_index=True,
                         column_config={"AUC seul": st.column_config.ProgressColumn(min_value=0.5, max_value=1.0, format="%.3f")})
            st.caption("Lecture : 0,5 = indice inutile ; 1 = indice qui suffit à lui seul. Pour le mémoire, tout détecteur "
                       "doit être comparé à cette « ligne de base superficielle ». Remède le plus efficace : le style de "
                       "consigne « fidèle » (étape 2), qui garde chiffres, sigles et renvois côté IA.")

    with onglet_paires:
        c1, c2, c3 = st.columns(3)
        gens = sorted({g.generator_name for _, g, _ in paires})
        styles_ = sorted({g.prompt_type for _, g, _ in paires})
        disciplines = sorted({e.get("discipline", "") for _, _, e in paires})
        fg = c1.multiselect("Générateur", gens, placeholder="Tous")
        fs = c2.multiselect("Style", styles_, format_func=lambda t: prompts.NOMS_STYLES.get(t, t), placeholder="Tous")
        fd = c3.multiselect("Discipline", disciplines, placeholder="Toutes")
        filtrees = [(s, g) for s, g, e in paires if (not fg or g.generator_name in fg) and (not fs or g.prompt_type in fs)
                    and (not fd or e.get("discipline") in fd)]
        if not filtrees:
            st.info("Aucune paire pour ces filtres.")
        else:
            i = st.slider("Paire", 1, len(filtrees), 1) - 1 if len(filtrees) > 1 else 0
            s, g = filtrees[i]
            st.caption(f"{s.source_file} · {g.generator_name} ({g.generator_model}) · style « "
                       f"{prompts.NOMS_STYLES.get(g.prompt_type, g.prompt_type)} » · {s.word_count} → {g.word_count} mots")
            st.markdown(f'<div class="paire"><div><h4 class="humain">Humain</h4><div class="texte humain">{style.e(s.text)}</div></div>'
                        f'<div><h4 class="ia">IA</h4><div class="texte ia">{style.e(g.text)}</div></div></div>',
                        unsafe_allow_html=True)

    with onglet_stats:
        df = pd.DataFrame([{"générateur": g.generator_name, "style": prompts.NOMS_STYLES.get(g.prompt_type, g.prompt_type),
                            "mots humain": s.word_count, "mots IA": g.word_count} for s, g, _ in paires])
        st.markdown("**Longueur moyenne par générateur**")
        st.dataframe(df.groupby("générateur")[["mots humain", "mots IA"]].mean().round(0).astype(int), width="stretch")
        st.markdown("**Paires par style de consigne**")
        st.bar_chart(df["style"].value_counts(), color="#8b5cf6", height=240)
        if toutes:
            j = pd.DataFrame([vars(t) for t in toutes if t.statut != "ok"])
            if not j.empty:
                st.markdown("**Motifs de rejet**")
                st.dataframe(j["detail"].str.replace(r"\(.*", "", regex=True).value_counts().head(10), width="stretch")
