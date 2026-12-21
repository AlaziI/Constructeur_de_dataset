"""Tire un échantillon de segments humains équilibré entre disciplines (voir constructeur/echantillon.py).

    .venv/bin/python echantillonner.py --taille 400 --generateurs Gemini Groq
    .venv/bin/python echantillonner.py --remplacer   # après un nouveau filtrage des segments

« --remplacer » garde l'échantillon existant et ne remplace que les segments qui ont disparu (filtrés) : même
discipline, même générateur, même style de consigne. Les versions IA déjà produites restent valables.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from constructeur import echantillon  # noqa: E402
from constructeur.config import DOSSIER_CACHE, charger_config  # noqa: E402


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--taille", type=int, default=None)
    p.add_argument("--generateurs", nargs="+", default=["claude", "ollama"],
                   help="noms des générateurs (ceux de config.toml, ou des étiquettes libres pour la génération manuelle)")
    p.add_argument("--cache", type=Path, default=DOSSIER_CACHE)
    p.add_argument("--remplacer", action="store_true", help="ne remplace que les segments devenus invalides")
    p.add_argument("--ajouter", type=int, default=0, help="ajoute N segments de nouveaux documents (avec --styles)")
    p.add_argument("--styles", nargs="+", default=None, help="styles des segments ajoutés (défaut : config)")
    args = p.parse_args()
    cfg = charger_config()
    graine = cfg["generation"]["graine"]
    segments = [json.loads(l) for l in open(args.cache / "segments.jsonl", encoding="utf-8")]

    if args.remplacer:
        ech, n = echantillon.remplacer(echantillon.lire(args.cache), segments, graine)
        echantillon.ecrire(args.cache, ech)
        print(f"{n} segment(s) remplacé(s) sur {len(ech)}")
        return

    if args.ajouter:
        avant = echantillon.lire(args.cache)
        ech = echantillon.completer(avant, segments, args.ajouter, args.generateurs,
                                    args.styles or cfg["generation"]["types_prompt"], graine + 1)
        echantillon.ecrire(args.cache, ech)
        print(f"{len(ech) - len(avant)} segment(s) ajouté(s) : {len(ech)} au total")
        return

    taille = args.taille or cfg.get("echantillon", {}).get("taille", 400)
    ech = echantillon.tirer(segments, taille, args.generateurs, cfg["generation"]["types_prompt"], graine)
    echantillon.ecrire(args.cache, ech)
    r = echantillon.resume(ech)
    print(f"{r['taille']} segments → {args.cache / echantillon.NOM}")
    for d, n in r["par_discipline"].most_common():
        print(f"  {d:<62} {n:>4}")


if __name__ == "__main__":
    main()
