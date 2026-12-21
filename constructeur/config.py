"""Lecture de config.toml, des réglages faits dans l'interface et du fichier .env (clés API)."""
import json
import os
import stat
import tomllib
from pathlib import Path

RACINE = Path(__file__).resolve().parents[1]
FICHIER_CONFIG = RACINE / "config.toml"
DOSSIER_ENTREE = RACINE / "donnees" / "entree"
DOSSIER_SORTIE = RACINE / "donnees" / "sortie"
DOSSIER_CACHE = RACINE / "donnees" / "cache"
FICHIER_REGLAGES = RACINE / "donnees" / "reglages.json"   # choix faits dans l'interface (jamais versionné)
FICHIER_ENV = RACINE / ".env"
SECTIONS_REGLABLES = ("decoupage", "nettoyage", "extraction", "echantillon", "generation", "export")


def charger_config(chemin: Path = FICHIER_CONFIG, reglages: Path | None = FICHIER_REGLAGES) -> dict:
    """config.toml, complété par les réglages enregistrés depuis l'interface."""
    with open(chemin, "rb") as f:
        cfg = tomllib.load(f)
    if reglages and reglages.exists():
        r = json.loads(reglages.read_text(encoding="utf-8"))
        for section in SECTIONS_REGLABLES:
            cfg.setdefault(section, {}).update(r.get(section, {}))
        modifs = {g["nom"]: g for g in r.get("generateurs", [])}
        cfg["generateurs"] = [{**g, **modifs.pop(g["nom"], {})} for g in cfg["generateurs"]] + list(modifs.values())
        if "dossier_source" in r:
            cfg["dossier_source"] = r["dossier_source"]
    return cfg


def sauver_reglages(cfg: dict, chemin: Path = FICHIER_REGLAGES) -> None:
    donnees = {k: cfg[k] for k in SECTIONS_REGLABLES if k in cfg}
    donnees["generateurs"] = cfg["generateurs"]
    if "dossier_source" in cfg:
        donnees["dossier_source"] = cfg["dossier_source"]
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(donnees, indent=2, ensure_ascii=False), encoding="utf-8")


def enregistrer_cle(variable: str, valeur: str, chemin: Path = FICHIER_ENV) -> None:
    """Écrit (ou remplace) VARIABLE=valeur dans .env, lisible par le seul utilisateur, et l'active aussitôt."""
    lignes = chemin.read_text(encoding="utf-8").splitlines() if chemin.exists() else [
        "# Clés API du constructeur de dataset. Fichier jamais enregistré dans Git : ne le partagez pas."]
    lignes = [l for l in lignes if not l.strip().startswith(f"{variable}=")] + ([f"{variable}={valeur}"] if valeur else [])
    chemin.write_text("\n".join(lignes) + "\n", encoding="utf-8")
    chemin.chmod(stat.S_IRUSR | stat.S_IWUSR)
    if valeur:
        os.environ[variable] = valeur
    else:
        os.environ.pop(variable, None)


def charger_env(chemin: Path = RACINE / ".env") -> None:
    """Charge les lignes CLE=valeur du fichier .env dans l'environnement (sans écraser l'existant)."""
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8").splitlines():
        ligne = ligne.strip()
        if not ligne or ligne.startswith("#") or "=" not in ligne:
            continue
        cle, valeur = ligne.split("=", 1)
        valeur = valeur.split(" #", 1)[0].strip().strip('"').strip("'")   # commentaire en fin de ligne
        if valeur:
            os.environ.setdefault(cle.strip(), valeur)
