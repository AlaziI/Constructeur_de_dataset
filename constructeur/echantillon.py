"""Échantillon de segments humains à confier aux générateurs IA.

Leçons du corpus de l'UAM (19 744 segments, 2 800 documents, médecine ≈ 70 %) :
- un seul segment par document : diversité maximale et pas de domination d'une thèse ;
- quotas par discipline proportionnels à la racine carrée du nombre de documents : la discipline majoritaire
  ne domine pas, sans donner autant de poids à 2 documents qu'à 1 800 ;
- générateurs et styles de consigne attribués par un compteur global, discipline après discipline :
  chaque discipline est partagée entre générateurs et styles, et le total est exactement équilibré ;
- un segment invalidé plus tard (nouveau filtre) est remplacé dans la même discipline, avec le même générateur
  et le même style : les versions IA déjà produites restent valables.
"""
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

NOM = "echantillon.jsonl"


def discipline(source_file: str, racines_avec_fichiers: set[str]) -> str:
    """« THESE_BD_UAM/Medecine/1072 X/these.doc » → « THESE_BD_UAM/Medecine ».

    Un dossier de premier niveau qui contient lui-même des fichiers (mémoires en vrac mêlés à des dossiers
    d'étudiants) n'est pas organisé par discipline : il forme une seule strate.
    """
    parties = source_file.split("/")
    if len(parties) <= 2 or parties[0] in racines_avec_fichiers:
        return parties[0] if len(parties) > 1 else "."
    return "/".join(parties[:2])


def quotas(nb_documents: dict[str, int], taille: int) -> dict[str, int]:
    poids = {d: math.sqrt(n) for d, n in nb_documents.items()}
    total = sum(poids.values()) or 1
    q = {d: min(nb_documents[d], max(1, round(taille * p / total))) for d, p in poids.items()}
    # Trop : on retire aux plus grandes ; pas assez (disciplines plafonnées) : on ajoute aux plus grandes
    for d in sorted(nb_documents, key=nb_documents.get, reverse=True) * taille:
        if sum(q.values()) <= taille:
            break
        if q[d] > 1:
            q[d] -= 1
    for d in sorted(nb_documents, key=nb_documents.get, reverse=True) * taille:
        if sum(q.values()) >= taille:
            break
        if q[d] < nb_documents[d]:
            q[d] += 1
    return q


def _strates(segments: list[dict]):
    par_document = defaultdict(list)
    for s in segments:
        par_document[s["source_file"]].append(s)
    racines = {f.split("/")[0] for f in par_document if f.count("/") == 1}
    documents = defaultdict(list)
    for f in sorted(par_document):
        documents[discipline(f, racines)].append(f)
    return par_document, documents, (lambda f: discipline(f, racines))


def tirer(segments: list[dict], taille: int, generateurs: list[str], styles: list[str], graine: int = 42) -> list[dict]:
    """Échantillon équilibré : [{pair_id, discipline, generateur, prompt_type}]."""
    if not generateurs or not styles:
        raise ValueError("Choisissez au moins un générateur et un style de consigne.")
    rng = random.Random(graine)
    par_document, documents, _ = _strates(segments)
    taille = min(taille, len(par_document))
    q = quotas({d: len(fs) for d, fs in documents.items()}, taille)
    echantillon = []
    for d in sorted(documents):
        for f in rng.sample(documents[d], q[d]):
            echantillon.append({"pair_id": rng.choice(par_document[f])["pair_id"], "discipline": d})
    combinaisons = [(g, t) for t in styles for g in generateurs]
    for k, e in enumerate(echantillon):
        e["generateur"], e["prompt_type"] = combinaisons[k % len(combinaisons)]
    rng.shuffle(echantillon)
    return echantillon


def completer(echantillon: list[dict], segments: list[dict], n: int, generateurs: list[str], styles: list[str],
              graine: int = 43) -> list[dict]:
    """Ajoute n segments pris dans des documents absents de l'échantillon (même stratification), par exemple pour
    un nouveau style de consigne. Les entrées existantes ne changent pas."""
    pris = {s["source_file"] for s in segments if s["pair_id"] in {e["pair_id"] for e in echantillon}}
    libres = [s for s in segments if s["source_file"] not in pris]
    return echantillon + tirer(libres, n, generateurs, styles, graine)


def remplacer(echantillon: list[dict], segments: list[dict], graine: int = 42) -> tuple[list[dict], int]:
    """Remplace les segments disparus (filtrés) : même discipline, même générateur, même style."""
    rng = random.Random(graine)
    par_document, documents, disc = _strates(segments)
    valides = {s["pair_id"] for s in segments}
    source = {s["pair_id"]: s["source_file"] for s in segments}
    pris = {source[e["pair_id"]] for e in echantillon if e["pair_id"] in valides}
    remplaces = 0
    for e in echantillon:
        if e["pair_id"] in valides:
            continue
        libres = [f for f in documents.get(e["discipline"], []) if f not in pris]
        if not libres:   # discipline épuisée : on prend dans la plus grande
            libres = [f for f in max(documents.values(), key=len) if f not in pris]
        if not libres:
            continue
        f = rng.choice(libres)
        pris.add(f)
        e["pair_id"], e["discipline"] = rng.choice(par_document[f])["pair_id"], disc(f)
        remplaces += 1
    return echantillon, remplaces


def lire(cache: Path) -> list[dict]:
    chemin = cache / NOM
    if not chemin.exists():
        return []
    return [json.loads(l) for l in chemin.read_text(encoding="utf-8").splitlines() if l.strip()]


def ecrire(cache: Path, echantillon: list[dict]) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    (cache / NOM).write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in echantillon), encoding="utf-8")


def resume(echantillon: list[dict]) -> dict:
    return {"taille": len(echantillon),
            "par_discipline": Counter(e["discipline"] for e in echantillon),
            "par_generateur": Counter(e["generateur"] for e in echantillon),
            "par_style": Counter(e["prompt_type"] for e in echantillon)}
