"""Génération « hors API » : des versions IA rédigées directement par un assistant (ici Claude dans Claude Code).

1. ``lot`` écrit les consignes d'un lot de segments de l'échantillon (mêmes consignes que le pipeline API) ;
2. l'assistant rédige ses réponses dans un fichier JSONL {"pair_id": …, "texte": …} ;
3. ``importer`` les contrôle exactement comme le pipeline (nettoyage, langue, longueur) et les ajoute à
   generations.jsonl, avec le modèle réellement utilisé dans ``generator_model``.

    .venv/bin/python generation_manuelle.py lot --generateur claude --taille 10 > lot.txt
    .venv/bin/python generation_manuelle.py importer reponses.jsonl --modele "claude-opus-5-5 (Claude Code)"

``automatique`` confie la part d'un générateur de config.toml (ex. Ollama) au pipeline habituel, en respectant
les styles de consigne attribués par l'échantillon :

    .venv/bin/python generation_manuelle.py automatique --generateur ollama --nom "Llama 3 8B (local, Ollama)"
"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from constructeur import pipeline, prompts  # noqa: E402
from constructeur.config import DOSSIER_CACHE, charger_config  # noqa: E402
from constructeur.decoupage import compter_mots  # noqa: E402
from constructeur.langue import detecter_langue  # noqa: E402
from constructeur.nettoyage import nettoyer_sortie_ia  # noqa: E402


def charger(cache: Path):
    segments = {s.pair_id: s for s in pipeline.lire_jsonl(cache / "segments.jsonl", pipeline.Segment)}
    echantillon = [json.loads(l) for l in open(cache / "echantillon.jsonl", encoding="utf-8")]
    faits = {g.pair_id for g in pipeline.lire_jsonl(cache / "generations.jsonl", pipeline.Generation) if g.statut == "ok"}
    return segments, echantillon, faits


def absents(echantillon: list[dict], segments: dict) -> list[dict]:
    """Entrées de l'échantillon dont le segment n'est plus dans le cache (nouveau filtre, cache à reconstruire)."""
    manquants = [e for e in echantillon if e["pair_id"] not in segments]
    if manquants:
        print(f"⚠ {len(manquants)} segment(s) de l'échantillon absent(s) de segments.jsonl : relancez l'extraction, "
              "puis echantillonner.py --remplacer.", file=sys.stderr)
    return manquants


def lot(args):
    cfg = charger_config()
    confidentiel = cfg["generation"].get("mode_confidentiel", False)
    segments, echantillon, faits = charger(args.cache)
    absents(echantillon, segments)
    restants = [e for e in echantillon if e["generateur"] == args.generateur and e["pair_id"] not in faits
                and e["pair_id"] in segments]
    print(f"# {len(restants)} segment(s) restant(s) pour « {args.generateur} »\n")
    for e in restants[: args.taille]:
        s = segments[e["pair_id"]]
        type_prompt = e["prompt_type"]
        if confidentiel and type_prompt not in prompts.CONSIGNES_CONFIDENTIELLES:
            type_prompt = next(iter(prompts.CONSIGNES_CONFIDENTIELLES))   # même remplacement que le pipeline
        print(f"=== pair_id={s.pair_id} type={type_prompt} mots={s.word_count}")
        print(prompts.construire(type_prompt, s.text, s.word_count, confidentiel), "\n")


def importer(args):
    cfg = charger_config()
    segments, echantillon, faits = charger(args.cache)
    plan = {e["pair_id"]: e for e in echantillon}
    tol_min, tol_max = cfg["generation"]["tolerance_longueur"]
    bilan = {"ok": 0, "rejete": 0, "ignore": 0, "absent": 0}
    with open(args.cache / "generations.jsonl", "a", encoding="utf-8") as sortie:
        for ligne in open(args.reponses, encoding="utf-8"):
            if not ligne.strip():
                continue
            r = json.loads(ligne)
            if r["pair_id"] not in plan or r["pair_id"] in faits:
                bilan["ignore"] += 1
                continue
            if r["pair_id"] not in segments:
                bilan["absent"] += 1   # segment disparu du cache : la réponse ne peut pas être contrôlée
                continue
            seg, e = segments[r["pair_id"]], plan[r["pair_id"]]
            texte = nettoyer_sortie_ia(r["texte"])
            n = compter_mots(texte)
            g = pipeline.Generation(seg.pair_id, "ok", texte, args.modele, args.nom, e["prompt_type"], n)
            if detecter_langue(texte) != "fr":
                g.statut, g.detail = "rejete", "Réponse non française"
            elif not tol_min * seg.word_count <= n <= tol_max * seg.word_count:
                g.statut, g.detail = "rejete", f"Longueur hors tolérance ({n} mots pour {seg.word_count})"
            sortie.write(json.dumps(asdict(g), ensure_ascii=False) + "\n")
            bilan[g.statut] += 1
            faits.add(seg.pair_id) if g.statut == "ok" else print(f"  rejeté {seg.pair_id} : {g.detail}")
    print(bilan)


def automatique(args):
    from constructeur import generateurs

    cfg = charger_config()
    segments, echantillon, faits = charger(args.cache)
    config_gen = next((g for g in cfg["generateurs"] if g["nom"] == args.nom), None)
    if config_gen is None:
        sys.exit(f"Générateur « {args.nom} » introuvable. Noms disponibles : "
                 + ", ".join(g["nom"] for g in cfg["generateurs"]))
    gen = generateurs.creer({**config_gen, "actif": True})
    absents(echantillon, segments)
    part = [e for e in echantillon if e["generateur"] == args.generateur and e["pair_id"] not in faits
            and e["pair_id"] in segments]
    print(f"{len(part)} segment(s) à générer avec {gen.etiquette}", flush=True)
    for t in sorted({e["prompt_type"] for e in part}):
        cfg["generation"]["types_prompt"] = [t]
        lot_t = [segments[e["pair_id"]] for e in part if e["prompt_type"] == t]
        pipeline.generer(lot_t, [gen], cfg, args.cache,
                         lambda f, m: print(f"[{t}] {m}", flush=True))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--cache", type=Path, default=DOSSIER_CACHE)
    sous = p.add_subparsers(dest="commande", required=True)
    a = sous.add_parser("lot")
    a.add_argument("--generateur", default="claude")
    a.add_argument("--taille", type=int, default=10)
    a.set_defaults(fonction=lot)
    b = sous.add_parser("importer")
    b.add_argument("reponses", type=Path)
    b.add_argument("--modele", default="claude-opus-5-5 (Claude Code)")
    b.add_argument("--nom", default="Claude")
    b.set_defaults(fonction=importer)
    c = sous.add_parser("automatique")
    c.add_argument("--generateur", default="ollama")
    c.add_argument("--nom", default="Llama 3 8B (local, Ollama)")
    c.set_defaults(fonction=automatique)
    args = p.parse_args()
    args.fonction(args)


if __name__ == "__main__":
    main()
