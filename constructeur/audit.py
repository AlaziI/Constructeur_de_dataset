"""Audit des raccourcis : la provenance (humain / IA) se devine-t-elle sans comprendre le texte ?

On décrit chaque texte par quelques indices de forme (chiffres, majuscules, parenthèses, ponctuation, longueur…)
et on mesure, par validation croisée groupée par paire (le texte humain et sa version IA restent ensemble),
l'AUC d'une régression logistique qui n'utilise QUE ces indices. Plus elle est haute, plus un détecteur
pourrait réussir pour de mauvaises raisons. Cette « ligne de base superficielle » est le seuil qu'un vrai
détecteur doit nettement dépasser.

Sur le premier échantillon de l'UAM (273 paires), ces indices atteignaient une AUC de 0,94, surtout à cause des
parenthèses (« 129 patientes (54 %) ») que les IA suppriment : d'où le style de consigne « fidèle ».
"""
import re
import statistics

INDICES = {
    "mots": "Longueur (mots)",
    "mots_par_phrase": "Mots par phrase",
    "paragraphes": "Paragraphes",
    "chiffres": "Chiffres (%)",
    "majuscules": "Majuscules (%)",
    "ponctuation": "Point-virgule et deux-points (%)",
    "parentheses": "Parenthèses / 100 mots",
    "guillemets": "Guillemets",
    "longueur_mot": "Longueur moyenne des mots",
    "tirets": "Tirets de ponctuation / 100 mots",
}


def indices(texte: str) -> dict[str, float]:
    mots = texte.split()
    n = len(mots) or 1
    longueur = len(texte) or 1
    phrases = [p for p in re.split(r"(?<=[.!?])\s+", texte) if p.strip()]
    return {
        "mots": n,
        "mots_par_phrase": n / max(len(phrases), 1),
        "paragraphes": len([p for p in texte.split("\n\n") if p.strip()]),
        "chiffres": 100 * sum(c.isdigit() for c in texte) / longueur,
        "majuscules": 100 * sum(c.isupper() for c in texte) / longueur,
        "ponctuation": 100 * sum(c in ";:" for c in texte) / longueur,
        "parentheses": 100 * texte.count("(") / n,
        "guillemets": texte.count("«") + texte.count('"'),
        "longueur_mot": statistics.mean(len(m) for m in mots) if mots else 0,
        "tirets": 100 * len(re.findall(r"[\u2013\u2014]|\s-\s", texte)) / n,
    }


def normaliser(texte: str) -> str:
    """Neutralise chiffres et parenthèses (variante d'évaluation, appliquée aux deux classes)."""
    texte = re.sub(r"\d+(?:[.,]\d+)*", "0", texte)
    return re.sub(r"\s*\(([^()]*)\)", r", \1,", texte)


def auditer(paires: list[tuple[str, str, str]], plis: int = 5) -> dict:
    """paires : [(pair_id, texte_humain, texte_ia)]. Renvoie moyennes par classe et AUC des indices."""
    import numpy as np
    from sklearn.linear_model import LogisticRegression
    from sklearn.model_selection import GroupKFold, cross_val_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    if len(paires) < 2 * plis:
        return {"paires": len(paires), "erreur": f"Au moins {2 * plis} paires sont nécessaires pour l'audit."}
    cles = list(INDICES)

    def matrice(transformer):
        X, y, groupes = [], [], []
        for pid, h, ia in paires:
            for texte, lab in ((h, 0), (ia, 1)):
                f = indices(transformer(texte))
                X.append([f[k] for k in cles])
                y.append(lab)
                groupes.append(pid)
        return np.array(X), np.array(y), np.array(groupes)

    def auc(X, y, g, colonnes):
        modele = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
        return float(cross_val_score(modele, X[:, colonnes], y, groups=g, cv=GroupKFold(plis), scoring="roc_auc").mean())

    X, y, g = matrice(lambda t: t)
    Xn, _, _ = matrice(normaliser)
    moyennes = {k: {"humain": float(X[y == 0, j].mean()), "ia": float(X[y == 1, j].mean())} for j, k in enumerate(cles)}
    par_indice = {k: auc(X, y, g, [j]) for j, k in enumerate(cles)}
    # Une AUC inférieure à 0,5 est aussi informative (sens inverse) : on garde la plus éloignée de 0,5
    par_indice = {k: max(v, 1 - v) for k, v in par_indice.items()}
    return {
        "paires": len(paires),
        "auc_tous": auc(X, y, g, list(range(len(cles)))),
        "auc_normalise": auc(Xn, y, g, list(range(len(cles)))),
        "par_indice": par_indice,
        "moyennes": moyennes,
    }


def verdict(auc: float) -> tuple[str, str]:
    """Lecture de l'AUC superficielle : (niveau, phrase) pour l'interface et le mémoire."""
    if auc >= 0.9:
        return "eleve", "Raccourci fort : la forme suffit presque à deviner la provenance."
    if auc >= 0.75:
        return "moyen", "Raccourci notable : à neutraliser ou à comparer systématiquement au détecteur."
    return "faible", "Raccourci faible : la provenance ne se devine pas à la seule forme du texte."
