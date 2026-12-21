"""Orchestration : ingestion des documents humains, puis génération des versions IA.

Tout est enregistré au fil de l'eau dans donnees/cache/ (fichiers JSONL) : on peut interrompre la
génération et la reprendre sans repayer les appels déjà faits.
"""
import hashlib
import json
import random
import re
import shutil
import threading
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from . import prompts
from .decoupage import compter_mots, decouper
from .extraction import extraire, lister_fichiers
from .fournisseurs import message_erreur
from .generateurs import ErreurGeneration, Generateur, QuotaEpuise
from .langue import detecter_langue
from .nettoyage import est_liminaire, nettoyer_document, nettoyer_sortie_ia, qualite_texte

Progression = Callable[[float, str], None]


@dataclass
class Segment:
    pair_id: str
    source_file: str
    chunk_index: int
    text: str
    word_count: int
    extraction_method: str


@dataclass
class Generation:
    pair_id: str
    statut: str            # ok | rejete | erreur
    text: str = ""
    generator_model: str = ""
    generator_name: str = ""
    prompt_type: str = ""
    word_count: int = 0
    detail: str = ""


@dataclass
class RapportFichier:
    fichier: str
    methode: str
    mots: int
    segments: int
    avertissements: list


class AucunSegment(ValueError):
    """L'extraction n'a produit aucun segment : le cache existant n'est pas écrasé."""


def _ecrire_jsonl(chemin: Path, objets) -> None:
    chemin.parent.mkdir(parents=True, exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as f:
        for o in objets:
            f.write(json.dumps(asdict(o), ensure_ascii=False) + "\n")


def lire_jsonl(chemin: Path, classe):
    if not chemin.exists():
        return []
    with open(chemin, encoding="utf-8") as f:
        return [classe(**json.loads(l)) for l in f if l.strip()]


# ---------------------------------------------------------------- 1. Ingestion (classe 0 – Humain)
# Copie d'un système ou de logiciels dans un dossier d'étudiant (« Program Files/…/eula.txt ») : pas un travail universitaire
DOSSIERS_LOGICIELS = re.compile(r"^(program files( \(x86\))?|windows|winnt|system32|appdata|\$recycle\.bin|recycler)$", re.I)
FICHIERS_LOGICIELS = re.compile(r"^(eula|readme|lisezmoi|license|copying)$", re.I)


def fichier_exclu(chemin: Path, nettoyage: dict) -> bool:
    """Fichier séparé de pages liminaires ou d'annexes (« Dédicaces & Remerciements.doc ») : reconnu à son nom.
    Les fichiers de logiciels copiés avec les travaux (licences, dossiers système) sont toujours exclus."""
    if FICHIERS_LOGICIELS.match(chemin.stem) or any(DOSSIERS_LOGICIELS.match(p) for p in chemin.parts[:-1]):
        return True
    motif = nettoyage.get("motif_fichiers_exclus", "")
    return bool(nettoyage.get("exclure_fichiers_liminaires", True) and motif and re.search(motif, chemin.stem, re.I))


def empreinte(texte: str) -> str:
    """Identique pour deux copies d'un même passage, malgré la casse, la ponctuation ou les espaces."""
    return hashlib.sha1(" ".join(re.findall(r"\w+", texte.lower())).encode()).hexdigest()


def _lire_fichier(chemin: Path, dossier: Path, config: dict, cache: Path) -> dict:
    """Extraction, nettoyage, découpage et filtre de langue d'un fichier (sans plafond ni dédoublonnage).

    Le résultat est mis en cache par fichier : une extraction interrompue reprend là où elle s'était arrêtée.
    La clé dépend du fichier (taille, date) et des réglages de nettoyage et de découpage.
    """
    nett, dec = config["nettoyage"], config["decoupage"]
    relatif = chemin.relative_to(dossier).as_posix()   # « master_2/chimie/memoire.pdf » : garde l'arborescence
    info = chemin.stat()
    # Le choix OCR / sans OCR ne change rien aux fichiers natifs : il n'entre pas dans la clé (voir plus bas)
    reglages = {k: v for k, v in {**nett, **dec}.items() if k not in ("segments_max_par_document", "ocr")}
    cle = hashlib.sha1(json.dumps([relatif, info.st_size, info.st_mtime_ns, reglages], sort_keys=True).encode()).hexdigest()
    fichier_cache = cache / "fichiers" / f"{cle}.json"
    ocr = nett.get("ocr", True)
    if fichier_cache.exists():
        resultat = json.loads(fichier_cache.read_text(encoding="utf-8"))
        if ocr or resultat["methode"] not in ("ocr", "mixte"):   # lu par OCR mais OCR désormais refusé : on relit
            return resultat

    ext = extraire(chemin, nett.get("ocr_langue", "fra"), nett.get("ocr_dpi", 300), ocr)
    texte = nettoyer_document(ext.pages, nett["couper_bibliographie"], nett["couper_annexes"],
                              nett["supprimer_citations"], nett.get("couper_pages_liminaires", True))
    avert = list(ext.avertissements)
    n_mots = compter_mots(texte)
    morceaux = []
    if n_mots < dec["mots_min_document"]:
        avert.append(f"Ignoré : {n_mots} mots après nettoyage.")
    else:
        candidats = decouper(texte, dec["mots_min"], dec["mots_max"])
        morceaux = [m for m in candidats if detecter_langue(m) == "fr"]
        ecartes = len(candidats) - len(morceaux)
        if ecartes:
            avert.append(f"{ecartes} segment(s) écarté(s) : langue non française.")
    resultat = {"relatif": relatif, "methode": ext.methode, "mots": n_mots, "morceaux": morceaux, "avertissements": avert}
    if ext.methode not in ("erreur", "non lu") and (ocr or ext.methode != "scanné"):   # un échec (outil manquant…) sera retenté au prochain passage
        fichier_cache.parent.mkdir(parents=True, exist_ok=True)
        fichier_cache.write_text(json.dumps(resultat, ensure_ascii=False), encoding="utf-8")
    return resultat


def _lire_fichier_tuple(args):
    return _lire_fichier(*args)


def ingerer(dossier: Path, config: dict, cache: Path, progression: Progression = lambda f, m: None,
            extensions: set[str] | None = None, processus: int = 1, arreter: Callable[[], bool] = lambda: False):
    """Lit tous les fichiers (récursivement), puis applique, dans l'ordre des fichiers, le dédoublonnage et le
    plafond par document. « processus » > 1 lit plusieurs fichiers en parallèle (résultat identique)."""
    nett, dec = config["nettoyage"], config["decoupage"]
    plafond = dec.get("segments_max_par_document", 0)
    fichiers = lister_fichiers(dossier, extensions)   # récursif : tous les sous-dossiers
    segments, rapports = [], []
    vus = set()   # empreintes des segments déjà retenus : une thèse déposée en plusieurs versions ne compte qu'une fois
    a_lire = [c for c in fichiers if not fichier_exclu(c, nett)]
    taches = [(c, dossier, config, cache) for c in a_lire]
    if processus > 1:
        from concurrent.futures import ProcessPoolExecutor
        pool = ProcessPoolExecutor(max_workers=processus)
        lus = pool.map(_lire_fichier_tuple, taches, chunksize=1)
    else:
        pool, lus = None, map(_lire_fichier_tuple, taches)
    lus = iter(lus)
    try:
        for i, chemin in enumerate(fichiers):
            if arreter():   # les fichiers déjà lus restent dans le cache par fichier : la reprise est immédiate
                progression(i / max(len(fichiers), 1), "Interrompu : relancez pour reprendre (cache conservé).")
                return segments, rapports
            relatif = chemin.relative_to(dossier).as_posix()
            progression(i / max(len(fichiers), 1), f"Lecture de {chemin.name} ({i + 1}/{len(fichiers)})")
            if fichier_exclu(chemin, nett):
                rapports.append(RapportFichier(relatif, "exclu", 0, 0, ["Exclu d'après son nom (pages liminaires ou annexes)."]))
                continue
            r = next(lus)
            avert = list(r["avertissements"])
            # Position d'origine de chaque segment dans le document, pages liminaires restantes écartées
            gardes = [(j, m) for j, m in enumerate(r["morceaux"]) if not est_liminaire(m)]
            if len(gardes) < len(r["morceaux"]):
                avert.append(f"{len(r['morceaux']) - len(gardes)} segment(s) de pages liminaires écarté(s) (dédicace, remerciements…).")
            indices, morceaux = [j for j, _ in gardes], [m for _, m in gardes]
            uniques = [(j, m) for j, m in zip(indices, morceaux) if empreinte(m) not in vus]
            if len(uniques) < len(morceaux):
                avert.append(f"{len(morceaux) - len(uniques)} segment(s) en double ignoré(s) (déjà vus dans un autre fichier).")
                indices, morceaux = [j for j, _ in uniques], [m for _, m in uniques]
            if plafond and len(morceaux) > plafond:
                # Tirage reproductible, réparti sur tout le document, ordre d'origine conservé
                garder = sorted(random.Random(f"{config['generation']['graine']}#{relatif}").sample(range(len(morceaux)), plafond))
                avert.append(f"{plafond} segments tirés au hasard sur {len(morceaux)} (plafond par document).")
                indices = [indices[k] for k in garder]
                morceaux = [morceaux[k] for k in garder]
            vus.update(empreinte(m) for m in morceaux)
            # Filtre de qualité appliqué après le tirage : les identifiants des segments conservés ne changent pas
            defauts = [qualite_texte(m) for m in morceaux]
            if any(defauts):
                avert.append(f"{sum(map(bool, defauts))} segment(s) inexploitable(s) écarté(s) : "
                             + ", ".join(sorted({d for d in defauts if d})) + ".")
                indices = [j for j, d in zip(indices, defauts) if not d]
                morceaux = [m for m, d in zip(morceaux, defauts) if not d]
            for j, m in zip(indices, morceaux):
                pair_id = hashlib.sha1(f"{relatif}#{j}#{m[:200]}".encode()).hexdigest()[:12]
                segments.append(Segment(pair_id, relatif, j, m, compter_mots(m), r["methode"]))
            rapports.append(RapportFichier(relatif, r["methode"], r["mots"], len(morceaux), avert))
    finally:
        if pool:
            pool.shutdown(cancel_futures=True)
    progression(1.0, f"{len(segments)} segments humains extraits de {len(fichiers)} fichiers")
    ancien = cache / "segments.jsonl"
    if not segments and ancien.exists() and ancien.stat().st_size:
        # Mauvais dossier source (par exemple le dossier d'un dataset déjà exporté) : on garde le travail précédent
        raise AucunSegment(f"Aucun segment trouvé dans {dossier} ({len(fichiers)} fichier(s) parcouru(s)) : "
                           "le cache précédent est conservé. Vérifiez le dossier source.")
    if ancien.exists() and ancien.stat().st_size:
        shutil.copy2(ancien, cache / "segments.jsonl.bak")   # copie de la version précédente
    _ecrire_jsonl(ancien, segments)
    _ecrire_jsonl(cache / "rapport_ingestion.jsonl", rapports)
    return segments, rapports


# ---------------------------------------------------------------- 2. Génération (classe 1 – IA)
def plan_generation(segments: list[Segment], generateurs: list[Generateur], types: list[str], graine: int):
    """Attribue à chaque segment un générateur et un type de consigne, de façon équilibrée et reproductible."""
    rng = random.Random(graine)
    combinaisons = [(g, t) for g in generateurs for t in types]
    ordre = list(range(len(segments)))
    rng.shuffle(ordre)
    plan = {}
    for rang, i in enumerate(ordre):
        plan[segments[i].pair_id] = combinaisons[rang % len(combinaisons)]
    return plan


def plan_depuis_echantillon(echantillon: list[dict], generateurs: list[Generateur]) -> dict:
    """{pair_id: (nom du générateur, style)} d'après l'échantillon. L'étiquette de l'échantillon désigne un
    générateur par son nom ou par son fournisseur (« claude » = anthropic) ; avec un seul générateur (fictif,
    par exemple), il reçoit tout l'échantillon. Les entrées sans générateur correspondant sont laissées de côté."""
    alias = {"claude": "anthropic"}

    def trouver(etiquette):
        if len(generateurs) == 1 and generateurs[0].fournisseur == "fictif":
            return generateurs[0]
        return (next((g for g in generateurs if g.nom == etiquette), None)
                or next((g for g in generateurs if g.fournisseur == alias.get(etiquette, etiquette)), None))
    plan = {}
    for e in echantillon:
        g = trouver(e["generateur"])
        if g:
            plan[e["pair_id"]] = (g.nom, e["prompt_type"])
    return plan


def _avec_reprise(appel, progression, attente=60, essais=30):
    """Serveur injoignable (Ollama redémarré après un manque de mémoire, coupure réseau) : on attend qu'il revienne
    au lieu d'enregistrer une erreur pour tous les segments restants."""
    for k in range(essais):
        try:
            return appel()
        except Exception as e:
            if "Connection" not in type(e).__name__ or k == essais - 1:
                raise
            progression(0, f"Serveur injoignable, nouvel essai dans {attente} s ({k + 1}/{essais})")
            time.sleep(attente)


def generer(segments: list[Segment], generateurs: list[Generateur], config: dict, cache: Path,
            progression: Progression = lambda f, m: None, arreter: Callable[[], bool] = lambda: False,
            plan: dict | None = None, rapport: dict | None = None):
    """Produit la version IA de chaque segment et l'enregistre au fil de l'eau (reprise possible).

    `plan` (facultatif) : {pair_id: (nom du générateur, style de consigne)}, par exemple issu de l'échantillon ;
    sans plan, générateurs et styles sont attribués à tour de rôle. Chaque générateur travaille dans son propre
    fil : les quotas des fournisseurs gratuits s'additionnent au lieu de s'attendre. Un générateur dont le quota
    est épuisé s'arrête seul ; ses segments restants ne sont pas marqués en échec et seront repris plus tard.
    `rapport` (facultatif) reçoit {"arrets": {nom: raison}, "faits": n}.
    """
    gen_cfg = config["generation"]
    confidentiel = gen_cfg["mode_confidentiel"]
    types = prompts.types_disponibles(gen_cfg["types_prompt"], confidentiel)
    if not generateurs or not types:
        raise ValueError("Aucun générateur ou aucun type de consigne disponible.")
    par_nom = {g.nom: g for g in generateurs}
    if plan is None:
        plan = plan_generation(segments, generateurs, types, gen_cfg["graine"])
    else:
        permis = prompts.CONSIGNES_CONFIDENTIELLES if confidentiel else prompts.CONSIGNES
        plan = {pid: (par_nom[g], t if t in permis else types[0]) for pid, (g, t) in plan.items() if g in par_nom}
    tol_min, tol_max = gen_cfg["tolerance_longueur"]

    chemin = cache / "generations.jsonl"
    # Une version produite par le générateur fictif (test) ne compte pas comme faite pour une vraie génération
    tous_fictifs = all(g.fournisseur == "fictif" for g in generateurs)
    deja = {g.pair_id: g for g in lire_jsonl(chemin, Generation)
            if g.statut == "ok" and (tous_fictifs or not est_fictive(g))}
    files = {g.nom: [] for g in generateurs}
    for s in segments:
        if s.pair_id not in deja and s.pair_id in plan:
            files[plan[s.pair_id][0].nom].append(s)
    total = sum(len(f) for f in files.values())
    chemin.parent.mkdir(parents=True, exist_ok=True)
    verrou = threading.Lock()
    etat = {"faits": 0, "arrets": {}}

    def un_segment(gen, seg, type_prompt):
        consigne = prompts.construire(type_prompt, seg.text, seg.word_count, confidentiel)
        resultat = Generation(seg.pair_id, "erreur", generator_name=gen.nom, prompt_type=type_prompt)
        for _ in range(gen_cfg["essais_max"]):
            try:
                rep = _avec_reprise(lambda: gen.generer(prompts.SYSTEME, consigne), progression)
            except QuotaEpuise:
                raise
            except ErreurGeneration as e:
                resultat.detail = str(e)
                break
            except Exception as e:   # erreurs réseau ou d'API après les tentatives du SDK
                resultat.detail = message_erreur(e)
                break
            texte = nettoyer_sortie_ia(rep.texte)
            n = compter_mots(texte)
            resultat = Generation(seg.pair_id, "ok", texte, rep.modele, gen.nom, type_prompt, n)
            if detecter_langue(texte) != "fr":
                resultat.statut, resultat.detail = "rejete", "Réponse non française"
            elif not tol_min * seg.word_count <= n <= tol_max * seg.word_count:
                resultat.statut, resultat.detail = "rejete", f"Longueur hors tolérance ({n} mots pour {seg.word_count})"
            if resultat.statut == "ok":
                break
        return resultat

    def travailler(gen, file, sortie):
        for seg in file:
            if arreter():
                return
            try:
                resultat = un_segment(gen, seg, plan[seg.pair_id][1])
            except QuotaEpuise as e:
                with verrou:
                    etat["arrets"][gen.nom] = str(e)
                progression(etat["faits"] / max(total, 1), f"⚠ {gen.nom} arrêté : {e}")
                return
            with verrou:
                sortie.write(json.dumps(asdict(resultat), ensure_ascii=False) + "\n")
                sortie.flush()
                if resultat.statut == "ok":
                    deja[seg.pair_id] = resultat
                etat["faits"] += 1
                n = etat["faits"]
            progression(n / max(total, 1), f"{n}/{total}, {gen.nom}, consigne « {resultat.prompt_type} » : "
                                           + ("acceptée" if resultat.statut == "ok" else resultat.detail))
            time.sleep(gen_cfg.get("pause_entre_appels", 0))

    with open(chemin, "a", encoding="utf-8") as sortie:
        fils = [threading.Thread(target=travailler, args=(g, files[g.nom], sortie), name=g.nom, daemon=True)
                for g in generateurs if files[g.nom]]
        for f in fils:
            f.start()
        for f in fils:
            f.join()
    if rapport is not None:
        rapport.update(etat)
    fin = "Interrompu (relancez pour reprendre)" if arreter() else "Génération terminée"
    progression(1.0, f"{fin} : {len(deja)} versions IA valides" +
                (f" ; arrêtés (quota) : {', '.join(etat['arrets'])}" if etat["arrets"] else ""))
    return deja


def enregistrer_reponse(segment: Segment, texte: str, modele: str, nom: str, type_prompt: str, config: dict,
                        cache: Path) -> Generation:
    """Version IA rédigée hors de l'outil (assistant web, autre logiciel) : mêmes contrôles que le pipeline."""
    tol_min, tol_max = config["generation"]["tolerance_longueur"]
    texte = nettoyer_sortie_ia(texte)
    n = compter_mots(texte)
    g = Generation(segment.pair_id, "ok", texte, modele, nom, type_prompt, n)
    if detecter_langue(texte) != "fr":
        g.statut, g.detail = "rejete", "Réponse non française"
    elif not tol_min * segment.word_count <= n <= tol_max * segment.word_count:
        g.statut, g.detail = "rejete", f"Longueur hors tolérance ({n} mots pour {segment.word_count})"
    cache.mkdir(parents=True, exist_ok=True)
    with open(cache / "generations.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(asdict(g), ensure_ascii=False) + "\n")
    return g


def est_fictive(g: Generation) -> bool:
    return g.generator_model.startswith("fictif")


def charger_cache(cache: Path):
    segments = lire_jsonl(cache / "segments.jsonl", Segment)
    rapports = lire_jsonl(cache / "rapport_ingestion.jsonl", RapportFichier)
    generations = lire_jsonl(cache / "generations.jsonl", Generation)
    valides = {}
    for g in generations:   # la dernière réussite l'emporte, mais une vraie génération n'est jamais remplacée par une fictive
        if g.statut == "ok" and not (est_fictive(g) and g.pair_id in valides and not est_fictive(valides[g.pair_id])):
            valides[g.pair_id] = g
    return segments, rapports, valides, generations
