"""Construction et export du dataset final (CSV + Parquet, découpage train / validation / test).

Le découpage se fait PAR DOCUMENT SOURCE : tous les segments d'un même fichier, et leurs versions IA,
vont dans le même ensemble. Sinon, des passages d'un même document se retrouveraient à la fois en
entraînement et en test, et les performances mesurées seraient trop optimistes (fuite de données).
"""
import hashlib
import json
import random
import secrets
from datetime import date
from pathlib import Path

import pandas as pd

from .extraction import infos_dossier
from .nettoyage import uniformiser_tirets

COLONNES = ["text", "label", "source_file", "source_dir", "parent_dir", "dir_level_1", "dir_level_2", "dir_depth",
            "generator_model", "prompt_type", "char_count", "word_count",
            "pair_id", "chunk_index", "extraction_method", "split"]
NOM = "dataset_francophone_ia_humain"
NOM_SIMPLE = "dataset_simple"
PROVENANCES = {0: "humain", 1: "ia"}


def format_simple(df: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par texte : son contenu et sa provenance (« humain » ou « ia »)."""
    return pd.DataFrame({"texte": df["text"].values, "provenance": df["label"].map(PROVENANCES).values})


def construire(segments, generations: dict, garder_paires_completes=True, autoriser_fictif=False,
               tirets_uniformes=True) -> pd.DataFrame:
    """tirets_uniformes : tirets de ponctuation remplacés dans les deux classes (voir uniformiser_tirets)."""
    lignes = []
    for s in segments:
        g = generations.get(s.pair_id)
        if g and g.generator_model.startswith("fictif") and not autoriser_fictif:
            g = None
        if garder_paires_completes and not g:
            continue
        commun = dict(source_file=s.source_file, **infos_dossier(s.source_file), pair_id=s.pair_id,
                      chunk_index=s.chunk_index, extraction_method=s.extraction_method)
        lignes.append(dict(text=s.text, label=0, generator_model="humain", prompt_type="aucun", **commun))
        if g:
            lignes.append(dict(text=g.text, label=1, generator_model=g.generator_model, prompt_type=g.prompt_type, **commun))
    df = pd.DataFrame(lignes, columns=[c for c in COLONNES if c != "split"])
    if not df.empty and tirets_uniformes:
        df["text"] = df["text"].map(uniformiser_tirets)
    if not df.empty:
        df["char_count"] = df["text"].str.len()
        df["word_count"] = df["text"].str.split().str.len()
    return df


FICHIERS_MAX_DOSSIER_THESE = 10   # au-delà, un dossier est un dépôt de travaux différents, pas une seule thèse


def groupes(df: pd.DataFrame, regrouper_par: str = "auto") -> pd.Series:
    """Unité indivisible du découpage train / validation / test.

    « document » : chaque fichier ; « dossier » : chaque dossier ; « auto » : le dossier quand il contient peu de
    fichiers (dossier propre à une thèse, découpée en plusieurs fichiers ou versions : « Medecine/1072 Nom/ »),
    chaque fichier sinon (dépôt « DEPOT 2021/ » ou racine).
    """
    if regrouper_par == "document":
        return df["source_file"]
    if regrouper_par == "dossier":
        return "dossier:" + df["source_dir"]
    n_fichiers = df.groupby("source_dir")["source_file"].transform("nunique")
    these = (df["source_dir"] != ".") & (n_fichiers <= FICHIERS_MAX_DOSSIER_THESE)
    return ("dossier:" + df["source_dir"]).where(these, df["source_file"])


def attribuer_ensembles(df: pd.DataFrame, ratios=(0.70, 0.15, 0.15), graine=42, regrouper_par="auto") -> pd.DataFrame:
    """Répartit les groupes (documents ou dossiers) entre train / validation / test au plus près des ratios (en lignes)."""
    df = df.copy()
    cle = groupes(df, regrouper_par)
    tailles = cle.value_counts()
    fichiers = sorted(tailles.index)
    random.Random(graine).shuffle(fichiers)
    total = len(df)
    cibles = {"train": ratios[0] * total, "validation": ratios[1] * total, "test": ratios[2] * total}
    remplis = {k: 0 for k in cibles}
    affectation = {}
    # On garnit d'abord validation et test (les plus petits), le reste va en entraînement
    for f in sorted(fichiers, key=lambda f: -tailles[f]):
        manque = {k: cibles[k] - remplis[k] for k in ("test", "validation")}
        choix = max(manque, key=manque.get)
        if manque[choix] >= tailles[f] / 2:
            affectation[f] = choix
            remplis[choix] += tailles[f]
        else:
            affectation[f] = "train"
            remplis["train"] += tailles[f]
    df["split"] = cle.map(affectation)
    return df


def verifier(df: pd.DataFrame) -> list[str]:
    """Contrôles de qualité avant export : renvoie la liste des problèmes trouvés."""
    problemes = []
    par_fichier = df.groupby("source_file")["split"].nunique()
    if (par_fichier > 1).any():
        problemes.append("Un même document se retrouve dans plusieurs ensembles (fuite de données).")
    if df["text"].duplicated().any():
        problemes.append(f"{df['text'].duplicated().sum()} texte(s) en double.")
    for split in ("train", "validation", "test"):
        part = df[df["split"] == split]
        if part.empty:
            problemes.append(f"L'ensemble « {split} » est vide : ajoutez des documents sources.")
        elif part["label"].nunique() < 2:
            problemes.append(f"L'ensemble « {split} » ne contient qu'une seule classe.")
    return problemes


def statistiques(df: pd.DataFrame) -> dict:
    return {
        "lignes": len(df),
        "par_label": {str(k): int(v) for k, v in df["label"].value_counts().sort_index().items()},
        "par_split": {k: {"lignes": int(len(p)), "documents": int(p["source_file"].nunique()),
                          "humain": int((p["label"] == 0).sum()), "ia": int((p["label"] == 1).sum())}
                      for k, p in df.groupby("split")},
        "par_generateur": {k: int(v) for k, v in df["generator_model"].value_counts().items()},
        "par_type_prompt": {k: int(v) for k, v in df["prompt_type"].value_counts().items()},
        "mots_moyens": {"humain": round(float(df.loc[df.label == 0, "word_count"].mean()), 1),
                        "ia": round(float(df.loc[df.label == 1, "word_count"].mean()), 1)},
        "documents_sources": int(df["source_file"].nunique()),
        "par_dossier": {k: {"documents": int(p["source_file"].nunique()), "humain": int((p["label"] == 0).sum()),
                            "ia": int((p["label"] == 1).sum()), "splits": sorted(p["split"].unique().tolist())}
                        for k, p in df.groupby("source_dir")},
    }


def audit_dataframe(df: pd.DataFrame) -> dict:
    """Audit des raccourcis (constructeur/audit.py) sur les paires complètes du dataset."""
    from .audit import auditer
    paires = []
    for pid, g in df.groupby("pair_id"):
        h, ia = g[g["label"] == 0]["text"], g[g["label"] == 1]["text"]
        if len(h) and len(ia):
            paires.append((pid, h.iloc[0], ia.iloc[0]))
    return auditer(paires)


def _sel(cache: Path) -> str:
    """Secret propre à cette installation (jamais exporté) : sans lui, on ne peut pas retrouver un nom de dossier
    en hachant une liste de noms candidats."""
    chemin = Path(cache) / "sel_pseudonymes.txt"
    if not chemin.exists():
        chemin.parent.mkdir(parents=True, exist_ok=True)
        chemin.write_text(secrets.token_hex(16), encoding="utf-8")
        chemin.chmod(0o600)
    return chemin.read_text(encoding="utf-8").strip()


def pseudonymiser(df: pd.DataFrame, sel: str) -> pd.DataFrame:
    """Remplace les noms de dossiers et de fichiers (souvent le nom de l'auteur : « Medecine/1430 Prénom Nom/
    these.doc ») par des pseudonymes stables. On garde la collection et la discipline, utiles à l'analyse ;
    deux fichiers d'un même dossier gardent un même dossier pseudonyme (le découpage par thèse reste vérifiable)."""
    from .echantillon import discipline
    racines = {f.split("/")[0] for f in df["source_file"] if f.count("/") == 1}
    h = lambda prefixe, x: f"{prefixe}_{hashlib.sha256((sel + x).encode()).hexdigest()[:10]}"  # noqa: E731

    def chemin(f: str) -> str:
        disc = discipline(f, racines)
        dossier = str(Path(f).parent)
        reste = dossier[len(disc):].strip("/") if dossier.startswith(disc) else dossier
        parties = [disc] if disc != "." else []
        if reste and reste != ".":
            parties.append(h("dossier", dossier))
        return "/".join(parties + [h("document", f) + Path(f).suffix.lower()])

    df = df.copy()
    nouveaux = {f: chemin(f) for f in df["source_file"].unique()}
    df["source_file"] = df["source_file"].map(nouveaux)
    infos = pd.DataFrame([infos_dossier(f) for f in df["source_file"]], index=df.index)
    for col in infos.columns:
        df[col] = infos[col]
    return df


def exporter(df: pd.DataFrame, dossier: Path, config: dict, audit: dict | None = None, cache: Path | None = None) -> dict:
    dossier = Path(dossier)
    hf = dossier / "hf"
    hf.mkdir(parents=True, exist_ok=True)
    df = df[COLONNES]
    if config.get("export", {}).get("pseudonymiser", True):
        from .config import DOSSIER_CACHE
        df = pseudonymiser(df, _sel(cache or DOSSIER_CACHE))
    df.to_csv(dossier / f"{NOM}.csv", index=False, encoding="utf-8")
    format_simple(df).to_csv(dossier / f"{NOM_SIMPLE}.csv", index=False, encoding="utf-8")
    df.to_parquet(dossier / f"{NOM}.parquet", index=False)
    for split in ("train", "validation", "test"):
        df[df["split"] == split].drop(columns="split").to_parquet(hf / f"{split}.parquet", index=False)
    stats = statistiques(df)
    meta = {"date": date.today().isoformat(), "statistiques": stats, "problemes": verifier(df),
            "audit_raccourcis": audit if audit is not None else audit_dataframe(df),
            "configuration": {k: config[k] for k in ("decoupage", "nettoyage", "generation", "export")}}
    (dossier / "metadonnees.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    (hf / "README.md").write_text(fiche_dataset(stats, meta["audit_raccourcis"]), encoding="utf-8")
    return meta


def fiche_dataset(stats: dict, audit: dict | None = None) -> str:
    """Fiche du dataset au format Hugging Face (chargeable avec `datasets.load_dataset("parquet", ...)`)."""
    gens = "\n".join(f"| {k} | {v} |" for k, v in stats["par_generateur"].items())
    types = "\n".join(f"| {k} | {v} |" for k, v in stats["par_type_prompt"].items())
    splits = "\n".join(f"| {k} | {v['documents']} | {v['humain']} | {v['ia']} |" for k, v in stats["par_split"].items())
    dossiers = "\n".join(f"| {k} | {v['documents']} | {v['humain']} | {v['ia']} | {', '.join(v['splits'])} |"
                         for k, v in stats["par_dossier"].items())
    return f"""---
language:
- fr
task_categories:
- text-classification
configs:
- config_name: default
  data_files:
  - split: train
    path: train.parquet
  - split: validation
    path: validation.parquet
  - split: test
    path: test.parquet
---

# Dataset francophone : texte humain contre texte généré par IA

Segments de travaux académiques authentiques (label 0) et versions générées par des modèles de langage
sur le même sujet (label 1). Découpage par document source : aucun document n'est partagé entre ensembles.

| Ensemble | Documents | Humain | IA |
|---|---|---|---|
{splits}

| Générateur | Textes |
|---|---|
{gens}

| Type de consigne | Textes |
|---|---|
{types}

Répartition par dossier de l'arborescence source :

| Dossier | Documents | Humain | IA | Ensembles |
|---|---|---|---|---|
{dossiers}

Longueur moyenne : {stats['mots_moyens']['humain']} mots (humain), {stats['mots_moyens']['ia']} mots (IA).
{_section_audit(audit)}
Colonnes : `text`, `label` (0 = humain, 1 = IA), `source_file` (chemin relatif ; noms de dossiers et de fichiers
remplacés par des pseudonymes stables, la collection et la discipline étant conservées), `source_dir`, `parent_dir`,
`dir_level_1`, `dir_level_2`, `dir_depth` (position dans l'arborescence), `generator_model`, `prompt_type`, `char_count`,
`word_count`, `pair_id` (relie un segment humain et sa version IA), `chunk_index`, `extraction_method`.
"""


def _section_audit(audit: dict | None) -> str:
    if not audit or "auc_tous" not in audit:
        return ""
    lignes = "\n".join(f"| {k} | {v:.3f} |" for k, v in sorted(audit["par_indice"].items(), key=lambda kv: -kv[1]))
    return f"""
## Audit des raccourcis

Une régression logistique qui ne voit que des indices de forme (chiffres, majuscules, parenthèses, ponctuation,
longueur…) distingue humain et IA avec une AUC de **{audit['auc_tous']:.3f}** ({audit['paires']} paires,
validation croisée groupée par paire) ; **{audit['auc_normalise']:.3f}** une fois chiffres et parenthèses
neutralisés. Tout détecteur entraîné sur ce dataset doit être comparé à cette ligne de base.

| Indice | AUC seul |
|---|---|
{lignes}
"""
