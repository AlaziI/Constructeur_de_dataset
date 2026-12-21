"""Constructeur de dataset en ligne de commande (même pipeline que l'interface).

Exemples :
    .venv/bin/python generer_dataset.py --etapes ingestion
    .venv/bin/python generer_dataset.py --etapes generation --limite 20
    .venv/bin/python generer_dataset.py --etapes export
    .venv/bin/python generer_dataset.py --fictif          # test complet sans API
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from constructeur import echantillon, export, generateurs, pipeline  # noqa: E402
from constructeur.config import DOSSIER_CACHE, DOSSIER_ENTREE, DOSSIER_SORTIE, charger_config, charger_env  # noqa: E402
from constructeur.extraction import EXTENSIONS, EXTENSIONS_IMAGES, infos_dossier  # noqa: E402


def afficher(fraction: float, message: str) -> None:
    print(f"\r[{fraction:6.1%}] {message[:100]:<100}", end="", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--entree", type=Path, default=DOSSIER_ENTREE, help="dossier des documents humains")
    p.add_argument("--sortie", type=Path, default=DOSSIER_SORTIE)
    p.add_argument("--cache", type=Path, default=DOSSIER_CACHE)
    p.add_argument("--etapes", nargs="+", default=["ingestion", "generation", "export"],
                   choices=["ingestion", "generation", "export"])
    p.add_argument("--limite", type=int, default=0, help="nombre maximal de segments à générer (0 = tous)")
    p.add_argument("--processus", type=int, default=1, help="fichiers lus en parallèle (2 conseillé avec 8 Go de RAM)")
    p.add_argument("--sans-ocr", action="store_true", help="ignore les PDF scannés : seuls les textes natifs sont lus")
    p.add_argument("--sans-images", action="store_true", help="ignore les images (photos, figures) : pas d'OCR")
    p.add_argument("--tous", action="store_true",
                   help="génère pour tous les segments du cache, sans tenir compte de l'échantillon (coûteux)")
    p.add_argument("--fictif", action="store_true", help="générateur fictif hors ligne (test du pipeline, export inclus)")
    args = p.parse_args()

    charger_env()
    cfg = charger_config()
    if args.sans_ocr:
        cfg["nettoyage"]["ocr"] = False

    if "ingestion" in args.etapes:
        try:
            segments, rapports = pipeline.ingerer(args.entree, cfg, args.cache, afficher,
                                                  EXTENSIONS - EXTENSIONS_IMAGES if args.sans_images else None, args.processus)
        except pipeline.AucunSegment as e:
            sys.exit(f"\n{e}")
        print()
        par_dossier = {}
        for r in rapports:
            d = par_dossier.setdefault(infos_dossier(r.fichier)["source_dir"], [0, 0])
            d[0] += 1
            d[1] += r.segments
        print("Arborescence (parcours récursif) :")
        for dossier, (n_fichiers, n_segments) in sorted(par_dossier.items()):
            print(f"  {dossier:<50} {n_fichiers:>4} fichier(s) {n_segments:>6} segment(s)")
        for r in rapports:
            if r.avertissements:
                print(f"  ⚠ {r.fichier} : {' '.join(r.avertissements)}")

    segments, _, valides, _ = pipeline.charger_cache(args.cache)
    if "generation" in args.etapes:
        if args.fictif:
            objets = [generateurs.GenerateurFictif()]
        else:
            objets = [generateurs.creer(g) for g in cfg["generateurs"] if g["actif"] and generateurs.cle_presente(g)]
        if not objets:
            sys.exit("Aucun générateur actif avec sa clé : complétez le fichier .env ou config.toml.")
        print("Générateurs :", ", ".join(o.etiquette for o in objets))
        cible = [s for s in segments if s.pair_id not in valides or (not args.fictif and pipeline.est_fictive(valides[s.pair_id]))]
        ech = [] if args.tous else echantillon.lire(args.cache)
        plan = None
        if ech:
            # Même répartition que l'interface : seuls les segments de l'échantillon, avec leur générateur et leur style
            plan = pipeline.plan_depuis_echantillon(ech, objets)
            cible = [s for s in cible if s.pair_id in plan]
            print(f"Échantillon : {len(plan)} segment(s) attribué(s) aux générateurs actifs, {len(cible)} à générer "
                  "(--tous pour ignorer l'échantillon).")
        elif not args.limite:
            print(f"⚠ Pas d'échantillon : génération pour les {len(cible)} segments du cache.")
        pipeline.generer(cible[: args.limite] if args.limite else cible, objets, cfg, args.cache, afficher, plan=plan)
        print()
        segments, _, valides, _ = pipeline.charger_cache(args.cache)

    if "export" in args.etapes:
        df = export.construire(segments, valides, cfg["export"]["garder_paires_completes"], autoriser_fictif=args.fictif,
                               tirets_uniformes=cfg["export"].get("tirets_uniformes", True))
        if df.empty:
            sys.exit("Rien à exporter : aucune paire valide.")
        e = cfg["export"]
        df = export.attribuer_ensembles(df, (e["ratio_train"], e["ratio_validation"], e["ratio_test"]), cfg["generation"]["graine"],
                                      e.get("regrouper_par", "auto"))
        meta = export.exporter(df, args.sortie, cfg)
        print(f"Dataset exporté dans {args.sortie} : {meta['statistiques']['lignes']} lignes")
        for probleme in meta["problemes"]:
            print("  ⚠", probleme)


if __name__ == "__main__":
    main()
