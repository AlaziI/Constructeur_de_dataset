"""Consignes de génération. Quatre styles d'écriture IA, tous en français, de longueur comparable au segment humain.

En mode confidentiel, le segment humain n'est jamais envoyé : la consigne ne contient que des mots-clés
extraits localement (la reformulation, qui exige le texte, est alors désactivée).
"""
import re
from collections import Counter

from .langue import MOTS_FR

SYSTEME = (
    "Tu es un assistant de rédaction académique francophone. Tu écris exclusivement en français, "
    "en paragraphes de prose continue. Tu réponds uniquement par le texte demandé : pas de titre, pas de "
    "phrase d'introduction du type « Voici… », pas de Markdown, pas de liste à puces, pas de commentaire final."
)

CONSIGNES = {
    "formel": (
        "Rédige un texte académique d'environ {n} mots, au registre formel et soutenu, qui traite du même "
        "sujet et développe les mêmes idées principales que l'extrait ci-dessous. Ne recopie pas ses phrases.\n\n"
        "Extrait :\n{texte}"
    ),
    "synthese": (
        "Rédige un texte de synthèse d'environ {n} mots sur le sujet de l'extrait ci-dessous : présente "
        "clairement le problème, les arguments ou résultats essentiels, puis une conclusion. Ne recopie pas ses phrases.\n\n"
        "Extrait :\n{texte}"
    ),
    "reformulation": (
        "Reformule intégralement l'extrait ci-dessous en environ {n} mots : conserve le sens et le niveau "
        "de détail, mais avec tes propres phrases et ta propre structure.\n\n"
        "Extrait :\n{texte}"
    ),
    "etudiant": (
        "Écris, comme le ferait un étudiant de master dans un devoir ou un mémoire, un texte d'environ {n} mots "
        "sur le même sujet que l'extrait ci-dessous, avec ses propres mots et un ton naturel. Ne recopie pas ses phrases.\n\n"
        "Extrait :\n{texte}"
    ),
    # Style ajouté après l'audit des raccourcis : les autres consignes poussent l'IA à arrondir les chiffres
    # (« près d'un tiers ») et à supprimer sigles et renvois, si bien que la seule présence de « (54 %) »
    # trahissait un texte humain. Ici, l'IA garde ces éléments : le détecteur doit apprendre le style.
    "fidele": (
        "Rédige, dans le style d'un mémoire ou d'une thèse universitaire, un texte d'environ {n} mots qui présente "
        "le même contenu que l'extrait ci-dessous. Conserve exactement les données chiffrées (effectifs, "
        "pourcentages, dates, valeurs mesurées), les sigles et abréviations (définis entre parenthèses comme dans "
        "l'extrait) et les renvois aux tableaux, figures et auteurs. Ne recopie pas ses phrases.\n\n"
        "Extrait :\n{texte}"
    ),
}
CONSIGNES_TOUTES = set(CONSIGNES)
NOMS_STYLES = {"formel": "Formel", "synthese": "Synthèse", "reformulation": "Reformulation",
               "etudiant": "Étudiant", "fidele": "Fidèle (chiffres et sigles conservés)"}

CONSIGNES_CONFIDENTIELLES = {
    "formel": "Rédige un texte académique d'environ {n} mots, au registre formel et soutenu, sur un sujet défini par ces mots-clés : {mots_cles}.",
    "synthese": "Rédige un texte de synthèse d'environ {n} mots (problème, éléments essentiels, conclusion) sur un sujet défini par ces mots-clés : {mots_cles}.",
    "etudiant": "Écris, comme le ferait un étudiant de master dans un devoir, un texte d'environ {n} mots, au ton naturel, sur un sujet défini par ces mots-clés : {mots_cles}.",
}


def mots_cles(texte: str, k: int = 12) -> str:
    """Mots les plus fréquents du segment, hors mots-outils (calculés localement)."""
    mots = [m for m in re.findall(r"[a-zà-öø-ÿœ\-]{4,}", texte.lower()) if m not in MOTS_FR]
    return ", ".join(m for m, _ in Counter(mots).most_common(k))


def types_disponibles(types: list[str], confidentiel: bool) -> list[str]:
    source = CONSIGNES_CONFIDENTIELLES if confidentiel else CONSIGNES
    return [t for t in types if t in source]


def construire(type_prompt: str, texte: str, n_mots: int, confidentiel: bool = False) -> str:
    if confidentiel:
        return CONSIGNES_CONFIDENTIELLES[type_prompt].format(n=n_mots, mots_cles=mots_cles(texte))
    return CONSIGNES[type_prompt].format(n=n_mots, texte=texte)
