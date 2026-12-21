"""Tests du constructeur de dataset (aucun appel à une API payante)."""
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

RACINE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE))

from constructeur import export, generateurs, pipeline, prompts  # noqa: E402
from constructeur.config import charger_config  # noqa: E402
from constructeur.decoupage import compter_mots, decouper  # noqa: E402
from constructeur.extraction import extraire  # noqa: E402
from constructeur.langue import detecter_langue  # noqa: E402
from constructeur.nettoyage import nettoyer_document, nettoyer_sortie_ia  # noqa: E402

PHRASES = [
    "La gestion durable des ressources en eau constitue un enjeu majeur pour les communes rurales du Sahel.",
    "Les données collectées auprès des ménages montrent une forte variabilité saisonnière de la consommation.",
    "Cette étude s'appuie sur des entretiens menés auprès des responsables des comités de gestion des forages.",
    "Les résultats indiquent que la participation des femmes améliore nettement l'entretien des infrastructures.",
    "Par ailleurs, le coût de la maintenance reste un frein important pour les villages les plus éloignés.",
    "Nous proposons donc un modèle de financement mixte associant l'État, les collectivités et les usagers.",
    "Il est nécessaire de renforcer la formation des techniciens locaux afin de réduire les délais de réparation.",
    "Enfin, la mise en place d'un suivi numérique des pannes permettrait d'anticiper les ruptures de service.",
]


def paragraphe(n_phrases: int, decalage: int = 0) -> str:
    return " ".join(PHRASES[(i + decalage) % len(PHRASES)] for i in range(n_phrases))


def document(n_paragraphes: int = 8, marque: str = "") -> str:
    """« marque » rend le texte propre à un fichier : sinon tous les fichiers de test seraient des doublons."""
    debut = f"Dans l'étude {marque}, " if marque else ""
    return "\n\n".join(debut + paragraphe(5, i) for i in range(n_paragraphes))


# ------------------------------------------------------------------ nettoyage
def test_entetes_pieds_numeros_et_bibliographie():
    pages = [f"Université Abdou Moumouni, Mémoire 2024\n{paragraphe(6, i)}\nPage {i + 1} sur 6" for i in range(6)]
    pages[-1] += "\n\nBibliographie\nDupont, J. (2019). Un livre. Paris : Éditions."
    texte = nettoyer_document(pages)
    assert "Université Abdou Moumouni" not in texte
    assert "Page" not in texte and "Dupont" not in texte and "Bibliographie" not in texte
    assert "gestion durable" in texte


def test_citations_cesures_et_contacts():
    pages = ["Selon les travaux récents (Diallo et al., 2021 ; Moussa, 2019) et [12], le dévelop-\npement "
             "local dépend de l'accès à l'eau. Contact : auteur@uam.edu.ne ou https://exemple.org/page. " + paragraphe(4)]
    texte = nettoyer_document(pages)
    assert "Diallo" not in texte and "[12]" not in texte
    assert "développement" in texte
    assert "@" not in texte and "https" not in texte


def test_nettoyage_sortie_ia():
    brut = "Voici un texte académique sur le sujet demandé :\n\n## Titre\n\n**La gestion** de l’eau est un enjeu."
    assert nettoyer_sortie_ia(brut) == "La gestion de l'eau est un enjeu."


# ------------------------------------------------------------------ découpage et langue
def test_decoupage_respecte_les_bornes():
    segments = decouper(document(12), 200, 400)
    assert segments
    assert all(200 <= compter_mots(s) <= 400 for s in segments)


def test_paragraphe_geant_coupe_entre_phrases():
    segments = decouper(paragraphe(60), 200, 400)
    assert len(segments) >= 2 and all(compter_mots(s) <= 400 for s in segments)
    assert all(s.rstrip().endswith(".") for s in segments)


def test_langue():
    assert detecter_langue(paragraphe(3)) == "fr"
    assert detecter_langue("The management of water resources is a major issue for the rural areas of the region.") == "en"


# ------------------------------------------------------------------ extraction multi-format
def test_extraction_docx_pptx_txt(tmp_path):
    import docx
    from pptx import Presentation

    d = docx.Document()
    for i in range(3):
        d.add_paragraph(paragraphe(4, i))
    d.save(tmp_path / "a.docx")
    prs = Presentation()
    diapo = prs.slides.add_slide(prs.slide_layouts[1])
    diapo.shapes.title.text = "Gestion de l'eau"
    diapo.placeholders[1].text = paragraphe(2)
    prs.save(tmp_path / "b.pptx")
    (tmp_path / "c.txt").write_text(paragraphe(3), encoding="cp1252")   # codage Windows

    for nom, methode in [("a.docx", "docx"), ("b.pptx", "pptx"), ("c.txt", "txt")]:
        e = extraire(tmp_path / nom)
        assert e.methode == methode and "gestion" in e.texte.lower(), nom


def _pdf(chemin: Path, pages: list[str]) -> Path:
    """Petit PDF au texte natif, écrit à la main : les tests n'ont besoin d'aucun document extérieur."""
    import textwrap

    n = len(pages)
    objets = [b"<< /Type /Catalog /Pages 2 0 R >>",
              f"<< /Type /Pages /Count {n} /Kids [{' '.join(f'{4 + 2 * i} 0 R' for i in range(n))}] >>".encode(),
              b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    for i, page in enumerate(pages):
        lignes = [l.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)") for l in textwrap.wrap(page, 80)]
        contenu = ("BT /F1 12 Tf 16 TL 50 780 Td " + " ".join(f"({l}) Tj T*" for l in lignes) + " ET").encode("cp1252")
        objets.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents {5 + 2 * i} 0 R "
                      "/Resources << /Font << /F1 3 0 R >> >> >>".encode())
        objets.append(b"<< /Length %d >>\nstream\n" % len(contenu) + contenu + b"\nendstream")
    pdf, positions = b"%PDF-1.4\n", []
    for k, o in enumerate(objets, 1):
        positions.append(len(pdf))
        pdf += b"%d 0 obj\n" % k + o + b"\nendobj\n"
    table = len(pdf)
    pdf += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objets) + 1) + b"".join(b"%010d 00000 n \n" % p for p in positions)
    pdf += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objets) + 1, table)
    chemin.write_bytes(pdf)
    return chemin


def test_extraction_pdf_natif(tmp_path):
    e = extraire(_pdf(tmp_path / "memoire.pdf", [paragraphe(8, i) for i in range(5)]))
    assert e.methode == "natif" and len(e.pages) == 5
    assert "gestion durable" in e.texte and "éloignés" in e.texte


# ------------------------------------------------------------------ générateurs
def test_consignes():
    c = prompts.construire("reformulation", paragraphe(3), 300)
    assert "300 mots" in c and "gestion durable" in c
    confidentielle = prompts.construire("formel", paragraphe(3), 300, confidentiel=True)
    assert "gestion durable des ressources" not in confidentielle and "mots-clés" in confidentielle
    assert "reformulation" not in prompts.types_disponibles(["formel", "reformulation"], confidentiel=True)


def test_generateur_claude_avec_faux_client(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle-de-test")
    g = generateurs.GenerateurClaude("Claude", "claude-opus-5-5")
    appels = {}

    def creer(**kw):
        appels.update(kw)
        return SimpleNamespace(stop_reason="end_turn", stop_details=None, model="claude-opus-5-5",
                               content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text="Bonjour.")])
    g.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=creer)))
    r = g.generer("système", "consigne")
    assert r.texte == "Bonjour." and r.modele == "anthropic:claude-opus-5-5"
    assert appels["fallbacks"] == "default" and "temperature" not in appels

    def refus(**kw):
        return SimpleNamespace(stop_reason="refusal", stop_details=SimpleNamespace(category="cyber"), model="x", content=[])
    g.client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=refus)))
    with pytest.raises(generateurs.Refus):
        g.generer("système", "consigne")


# ------------------------------------------------------------------ export
def _df_test(n_fichiers=10, segments_par_fichier=3):
    segs = [pipeline.Segment(f"p{f}-{j}", f"doc{f}.pdf", j, f"texte humain {f} {j}", 3, "natif")
            for f in range(n_fichiers) for j in range(segments_par_fichier)]
    gens = {s.pair_id: pipeline.Generation(s.pair_id, "ok", f"texte ia {s.pair_id}", "openai:gpt-4o", "GPT", "formel", 3)
            for s in segs}
    return segs, gens


def test_export_sans_fuite_et_equilibre(tmp_path):
    segs, gens = _df_test()
    df = export.attribuer_ensembles(export.construire(segs, gens), (0.7, 0.15, 0.15))
    assert export.verifier(df) == []
    assert (df.groupby("source_file")["split"].nunique() == 1).all()
    assert (df.groupby("pair_id")["split"].nunique() == 1).all()
    assert df["label"].value_counts().to_dict() == {0: 30, 1: 30}
    meta = export.exporter(df, tmp_path, charger_config(), cache=tmp_path)
    sortie = pd.read_csv(tmp_path / f"{export.NOM}.csv")
    assert set(["text", "label", "source_file", "generator_model", "prompt_type", "char_count"]) <= set(sortie.columns)
    assert sum(len(pd.read_parquet(tmp_path / "hf" / f"{s}.parquet")) for s in ("train", "validation", "test")) == len(df)
    assert meta["problemes"] == []


def test_export_exclut_fictif():
    segs, gens = _df_test(2, 1)
    gens[segs[0].pair_id].generator_model = "fictif:test"
    df = export.construire(segs, gens)
    assert len(df) == 2 and "fictif:test" not in df["generator_model"].values


# ------------------------------------------------------------------ parcours complet hors ligne
def test_parcours_complet_fictif(tmp_path):
    import docx

    entree, cache = tmp_path / "entree", tmp_path / "cache"
    entree.mkdir()
    for k in range(4):
        d = docx.Document()
        for p in document(10, f"memoire {k}").split("\n\n"):
            d.add_paragraph(p)
        d.save(entree / f"memoire_{k}.docx")
    cfg = charger_config()
    segments, rapports = pipeline.ingerer(entree, cfg, cache)
    assert segments and all(r.segments > 0 for r in rapports)
    valides = pipeline.generer(segments, [generateurs.GenerateurFictif()], cfg, cache)
    assert len(valides) == len(segments)
    # Une vraie génération ne considère pas les versions fictives comme déjà faites
    class Faux(generateurs.Generateur):
        def generer(self, s, c):
            return generateurs.Reponse(paragraphe(len(c.split()) // 18 or 1), "faux:modele")
    vraies = pipeline.generer(segments[:2], [Faux("Faux", "faux", "modele")], cfg, cache)
    assert all(not pipeline.est_fictive(vraies[s.pair_id]) for s in segments[:2] if s.pair_id in vraies)


def test_formules_titres_ligatures_et_citations_crochets():
    pages = ["Introduction\n" + paragraphe(3) + " Cet eﬀet est réel [Gehrmann et al., 2019 ; Wu et al., 2024].\n"
             "t d tf (t, d) =′ 1 + ln tf(t, d), idf(t) = ln +1\n"
             "Méthodologie\n" + paragraphe(3, 2)]
    texte = nettoyer_document(pages)
    assert "Introduction" not in texte and "Méthodologie" not in texte
    assert "=′" not in texte and "idf" not in texte
    assert "effet" in texte and "ﬀ" not in texte
    assert "Gehrmann" not in texte
    assert "gestion durable" in texte


def test_page_de_garde_et_sommaire_ecartes():
    garde = ("Université Abdou Moumouni de Niamey\nFaculté des Sciences et Techniques\nMÉMOIRE DE MASTER\n"
             "Étude de la gestion des ressources en eau dans les communes rurales du Sahel nigérien\n"
             "Présenté par Jean Dupont\nSous la direction du Professeur Moussa Diallo\nAnnée universitaire 2023 2024\n"
             "Jury composé de trois membres du département de géographie et de deux experts")
    pages = [garde, paragraphe(6), paragraphe(6, 3)]
    texte = nettoyer_document(pages)
    assert "Présenté par" not in texte and "Jury" not in texte
    assert "gestion durable" in texte


def test_ocr_pdf_scanne(tmp_path):
    """Un PDF ne contenant que des images (scan) est lu par OCR ; ignoré si Tesseract n'est pas installé."""
    from constructeur.extraction import etat_ocr
    if not etat_ocr()[0]:
        pytest.skip("Tesseract (fra) non installé")
    if not shutil.which("pdftoppm"):
        pytest.skip("Poppler non installé")
    from pdf2image import convert_from_path
    pdf = _pdf(tmp_path / "natif.pdf", [paragraphe(8)])
    page = convert_from_path(str(pdf), dpi=200)[0]
    page.save(tmp_path / "scan.pdf")
    e = extraire(tmp_path / "scan.pdf", dpi=200)
    assert e.methode == "ocr"
    # Le texte lu par OCR doit être très proche du texte natif de la même page
    import difflib
    from pypdf import PdfReader
    natif = nettoyer_document([PdfReader(str(pdf)).pages[0].extract_text()]).split()
    lu = nettoyer_document(e.pages).split()
    assert difflib.SequenceMatcher(None, natif, lu, autojunk=False).ratio() > 0.85


def _docx(chemin: Path, n_paragraphes: int = 10, marque: str | None = None) -> None:
    import docx
    chemin.parent.mkdir(parents=True, exist_ok=True)
    d = docx.Document()
    for p in document(n_paragraphes, chemin.stem if marque is None else marque).split("\n\n"):
        d.add_paragraph(p)
    d.save(chemin)


def test_arborescence_recursive_et_tracabilite(tmp_path):
    from constructeur.extraction import infos_dossier, lister_fichiers

    racine = tmp_path / "corpus"
    _docx(racine / "master_1" / "informatique" / "memoire_a.docx")
    _docx(racine / "master_2" / "chimie" / "memoire_b.docx")
    _docx(racine / "master_2" / "chimie" / "2023" / "session_juin" / "memoire_c.docx")   # profondeur 4
    _docx(racine / "rapport_racine.docx")                                                # à la racine
    _docx(racine / ".cache" / "cache.docx")                                              # dossier caché : ignoré
    _docx(racine / "master_1" / "~$brouillon.docx")                                      # fichier temporaire Word : ignoré
    (racine / "master_2" / "boucle").symlink_to(racine, target_is_directory=True)        # lien en boucle : non suivi

    noms = sorted(p.relative_to(racine).as_posix() for p in lister_fichiers(racine))
    assert noms == ["master_1/informatique/memoire_a.docx", "master_2/chimie/2023/session_juin/memoire_c.docx",
                    "master_2/chimie/memoire_b.docx", "rapport_racine.docx"]

    assert infos_dossier("master_2/chimie/2023/session_juin/memoire_c.docx") == {
        "source_dir": "master_2/chimie/2023/session_juin", "parent_dir": "session_juin",
        "dir_level_1": "master_2", "dir_level_2": "chimie", "dir_depth": 4}
    assert infos_dossier("rapport_racine.docx")["source_dir"] == "." and infos_dossier("rapport_racine.docx")["dir_depth"] == 0

    cfg = charger_config()
    segments, _ = pipeline.ingerer(racine, cfg, tmp_path / "cache")
    valides = pipeline.generer(segments, [generateurs.GenerateurFictif()], cfg, tmp_path / "cache")
    df = export.attribuer_ensembles(export.construire(segments, valides, autoriser_fictif=True), (0.5, 0.25, 0.25))
    chimie = df[df.source_file == "master_2/chimie/memoire_b.docx"].iloc[0]
    assert (chimie.source_dir, chimie.parent_dir, chimie.dir_level_1, chimie.dir_level_2, chimie.dir_depth) == \
        ("master_2/chimie", "chimie", "master_2", "chimie", 2)
    stats = export.statistiques(df)
    assert set(stats["par_dossier"]) == {".", "master_1/informatique", "master_2/chimie", "master_2/chimie/2023/session_juin"}


def test_format_simple_texte_provenance(tmp_path):
    segs, gens = _df_test(4, 2)
    df = export.attribuer_ensembles(export.construire(segs, gens), (0.5, 0.25, 0.25))
    simple = export.format_simple(df)
    assert list(simple.columns) == ["texte", "provenance"]
    assert simple["provenance"].value_counts().to_dict() == {"humain": 8, "ia": 8}
    export.exporter(df, tmp_path, charger_config(), cache=tmp_path)
    assert pd.read_csv(tmp_path / f"{export.NOM_SIMPLE}.csv").equals(simple)


def test_plafond_par_document_et_filtre_formats(tmp_path):
    from constructeur.extraction import lister_fichiers

    _docx(tmp_path / "corpus" / "long.docx", 60)          # document long : beaucoup de segments
    (tmp_path / "corpus" / "notes.txt").write_text(document(10), encoding="utf-8")
    cfg = charger_config()
    cfg["decoupage"]["segments_max_par_document"] = 3
    segs, rapports = pipeline.ingerer(tmp_path / "corpus", cfg, tmp_path / "cache")
    longs = [s for s in segs if s.source_file == "long.docx"]
    assert len(longs) == 3
    assert [s.chunk_index for s in longs] == sorted(s.chunk_index for s in longs) and max(s.chunk_index for s in longs) > 2
    assert any("plafond" in a for r in rapports for a in r.avertissements)
    # Reproductible : même tirage à chaque exécution
    segs2, _ = pipeline.ingerer(tmp_path / "corpus", cfg, tmp_path / "cache2")
    assert [s.pair_id for s in segs2] == [s.pair_id for s in segs]
    # Filtre par format
    assert [p.name for p in lister_fichiers(tmp_path / "corpus", {".txt"})] == ["notes.txt"]


def test_doc_sans_outil_signale(tmp_path, monkeypatch):
    from constructeur import extraction
    monkeypatch.setattr(extraction.shutil, "which", lambda nom: None)
    (tmp_path / "ancien.doc").write_bytes(b"\xd0\xcf\x11\xe0 faux document Word 97")
    e = extraire(tmp_path / "ancien.doc")
    assert e.methode == "non lu" and "antiword" in e.avertissements[0]


def test_fichiers_liminaires_exclus_et_doublons(tmp_path):
    racine = tmp_path / "corpus"
    _docx(racine / "These" / "corps.docx", marque="corps")
    _docx(racine / "These" / "Dédicaces & Remerciements.docx")    # fichier séparé de pages liminaires
    _docx(racine / "These" / "Entete04.docx")
    _docx(racine / "DEPOT 2021" / "corps_copie.docx", marque="corps")               # même thèse déposée deux fois
    cfg = charger_config()
    segs, rapports = pipeline.ingerer(racine, cfg, tmp_path / "cache")
    exclus = {r.fichier for r in rapports if r.methode == "exclu"}
    assert exclus == {"These/Dédicaces & Remerciements.docx", "These/Entete04.docx"}
    assert segs and {s.source_file for s in segs} == {"DEPOT 2021/corps_copie.docx"}   # premier rencontré (ordre trié)
    assert any("double" in a for r in rapports for a in r.avertissements)
    assert len({pipeline.empreinte(s.text) for s in segs}) == len(segs)
    assert pipeline.empreinte("Le Texte,  ici.") == pipeline.empreinte("le texte ici")
    # Option désactivée : les fichiers liminaires sont lus
    cfg["nettoyage"]["exclure_fichiers_liminaires"] = False
    _, rapports = pipeline.ingerer(racine, cfg, tmp_path / "cache2")
    assert not any(r.methode == "exclu" for r in rapports)


def test_decoupage_par_dossier_de_these():
    lignes = []
    for f, chemin in enumerate(["Medecine/0001 Exemple/corps.doc", "Medecine/0001 Exemple/version2.doc",
                                "Medecine/0002 Modele/these.doc"] + [f"DEPOT 2021/memoire_{i}.pdf" for i in range(12)]):
        dossier = chemin.rsplit("/", 1)[0]
        for label in (0, 1):
            lignes.append({"text": f"{chemin} {label}", "label": label, "source_file": chemin, "source_dir": dossier,
                           "dir_depth": dossier.count("/") + 1})
    df = pd.DataFrame(lignes)
    auto = export.attribuer_ensembles(df, (0.6, 0.2, 0.2), regrouper_par="auto")
    assert auto[auto.source_dir == "Medecine/0001 Exemple"]["split"].nunique() == 1    # une thèse = un seul ensemble
    assert auto[auto.source_dir == "DEPOT 2021"]["split"].nunique() > 1                 # dossier plat : par fichier
    assert set(export.groupes(df, "dossier")) == {"dossier:Medecine/0001 Exemple", "dossier:Medecine/0002 Modele",
                                                  "dossier:DEPOT 2021"}
    assert export.groupes(df, "document").equals(df["source_file"])


def test_balises_diaporama_retirees(tmp_path):
    from pptx import Presentation
    prs = Presentation()
    diapo = prs.slides.add_slide(prs.slide_layouts[1])
    diapo.shapes.title.text = "Gestion de l'eau <number>"
    diapo.placeholders[1].text = "<date/time>"
    prs.save(tmp_path / "d.pptx")
    e = extraire(tmp_path / "d.pptx")
    assert "<" not in e.texte and "Gestion de l'eau" in e.texte


def test_citations_sans_blocage():
    import time
    piege = "(" + " ".join(["OMS"] * 40) + " Organisation Mondiale de la Santé Niger Niamey " * 3 + ")"
    t = time.time()
    texte = nettoyer_document([paragraphe(4) + " " + piege + " " + paragraphe(4, 3) * 50])
    assert time.time() - t < 5
    garde = nettoyer_document([paragraphe(3) + " Les cas ont doublé (entre 2010 et 2015) selon (Dupont, 2019). " + paragraphe(3, 1)])
    assert "entre 2010 et 2015" in garde and "Dupont" not in garde


def test_ingestion_parallele_et_reprise(tmp_path, monkeypatch):
    for k in range(4):
        _docx(tmp_path / "corpus" / f"d{k}" / f"memoire_{k}.docx")
    _docx(tmp_path / "corpus" / "d0" / "copie.docx", marque="memoire_1")   # doublon d'un autre dossier
    cfg = charger_config()
    seq, _ = pipeline.ingerer(tmp_path / "corpus", cfg, tmp_path / "c1")
    par, _ = pipeline.ingerer(tmp_path / "corpus", cfg, tmp_path / "c2", processus=2)
    assert [s.pair_id for s in par] == [s.pair_id for s in seq] and seq
    assert len(list((tmp_path / "c1" / "fichiers").glob("*.json"))) == 5
    # Reprise : les fichiers déjà lus ne sont plus extraits
    monkeypatch.setattr(pipeline, "extraire", lambda *a, **k: pytest.fail("fichier relu malgré le cache"))
    again, _ = pipeline.ingerer(tmp_path / "corpus", cfg, tmp_path / "c1")
    assert [s.pair_id for s in again] == [s.pair_id for s in seq]


def test_pdf_scanne_ignore_sans_ocr(tmp_path):
    from PIL import Image, ImageDraw
    image = Image.new("RGB", (1200, 400), "white")
    ImageDraw.Draw(image).text((20, 20), "Page scannée", fill="black")
    image.save(tmp_path / "scan.pdf")
    e = extraire(tmp_path / "scan.pdf", ocr=False)
    assert e.methode == "scanné" and not e.texte and "ignoré" in e.avertissements[0]


def test_segment_liminaire_ecarte():
    from constructeur.nettoyage import est_liminaire
    assert est_liminaire("Je dédie ce travail à mon père. Nos remerciements vont à nos maîtres et juges, au Doyen.")
    assert not est_liminaire(paragraphe(6))


def test_qualite_texte():
    from constructeur.nettoyage import qualite_texte
    assert qualite_texte(paragraphe(8)) is None
    assert "OCR" in qualite_texte("approches．Ilinsiste宜5− " + paragraphe(2) + " 繭樹齢触摘甑綱繭舶統廟瀞醐離")
    assert "colles" in qualite_texte(paragraphe(2) + " " + " ".join(["Aujourdhuiplusquelechomageestdevenu"] * 10)).replace("é", "e")
    assert "fragments" in qualite_texte("\n\n".join([paragraphe(1)] * 6 + ["et", "chez", "un", "%et"] * 2))


# ---------- Fournisseurs gratuits, quotas, génération parallèle, échantillon, audit ----------

def test_catalogue_fournisseurs():
    from constructeur.fournisseurs import CATALOGUE, OFFRES
    assert {"gemini", "groq", "openrouter", "mistral", "ollama", "anthropic", "openai"} <= set(CATALOGUE)
    for f in CATALOGUE.values():
        assert f.offre in OFFRES and f.obtenir_cle.startswith("https://") and f.modele_suggere and f.donnees
        assert f.id in {"anthropic", "openai"} or f.url_base.startswith("http")
    cfg = charger_config()
    assert all(g["fournisseur"] in CATALOGUE for g in cfg["generateurs"])


def test_limiteur_espace_les_requetes():
    import time
    from constructeur.generateurs import Limiteur
    lim = Limiteur(rpm=600)   # une requête toutes les 0,1 s
    t0 = time.monotonic()
    for _ in range(4):
        lim.attendre()
    assert time.monotonic() - t0 >= 0.29


class _ErreurQuota(Exception):
    def __init__(self, message, statut=429):
        super().__init__(message)
        self.status_code = statut
        self.response = SimpleNamespace(headers={"retry-after": "0"})


def test_quota_journalier_et_reprise_429(monkeypatch):
    from constructeur import generateurs as G
    monkeypatch.setattr(G.time, "sleep", lambda s: None)
    gen = G.GenerateurFictif()
    appels = iter([_ErreurQuota("Rate limit reached for requests per minute"), "ok"])

    def appel():
        r = next(appels)
        if isinstance(r, Exception):
            raise r
        return r
    assert gen._avec_quota(appel) == "ok"                       # 429 passager : nouvel essai
    with pytest.raises(G.QuotaEpuise):
        gen._avec_quota(lambda: (_ for _ in ()).throw(_ErreurQuota("Daily quota exceeded (RPD)")))
    with pytest.raises(G.QuotaEpuise):
        gen._avec_quota(lambda: (_ for _ in ()).throw(_ErreurQuota("Insufficient credits", 402)))


def test_generation_parallele_avec_plan_et_quota(tmp_path):
    from constructeur import generateurs as G
    segs = [pipeline.Segment(f"p{i}", f"d{i}.docx", 0, document(4, f"doc {i}"), compter_mots(document(4, f"doc {i}")), "docx")
            for i in range(6)]

    class Epuise(G.Generateur):
        def __init__(self):
            super().__init__("Gratuit", "groq", "m")
            self.n = 0

        def generer(self, s, c):
            self.n += 1
            if self.n > 1:
                raise G.QuotaEpuise("quota du jour atteint")
            return G.Reponse(c.split("Extrait :\n", 1)[-1], "groq:m")

    class Local(G.Generateur):
        def __init__(self):
            super().__init__("Local", "ollama", "m")

        def generer(self, s, c):
            return G.Reponse(c.split("Extrait :\n", 1)[-1], "ollama:m")

    plan = {s.pair_id: ("Gratuit" if i % 2 else "Local", "fidele") for i, s in enumerate(segs)}
    rapport = {}
    cfg = charger_config()
    valides = pipeline.generer(segs, [Epuise(), Local()], cfg, tmp_path, plan=plan, rapport=rapport)
    assert {p for p, g in valides.items() if g.generator_name == "Local"} == {"p0", "p2", "p4"}
    assert sum(g.generator_name == "Gratuit" for g in valides.values()) == 1
    assert "Gratuit" in rapport["arrets"]
    lignes = (tmp_path / "generations.jsonl").read_text().splitlines()
    assert len(lignes) == 4 and all('"fidele"' in l for l in lignes)   # pas d'échec écrit pour les segments en attente


def test_echantillon_equilibre_et_remplacement():
    from collections import Counter
    from constructeur import echantillon
    segs = [{"pair_id": f"{d}-{k}-{j}", "source_file": f"BASE/{d}/doc{k}.pdf"}
            for d, n in (("Medecine", 60), ("Lettres", 8), ("Chimie", 2)) for k in range(n) for j in range(3)]
    ech = echantillon.tirer(segs, 24, ["A", "B"], ["formel", "fidele"])
    assert len(ech) == 24 and len({e["pair_id"].rsplit("-", 1)[0] for e in ech}) == 24   # un segment par document
    par = Counter(e["discipline"] for e in ech)
    assert par["BASE/Chimie"] == 2 and par["BASE/Medecine"] < 18                          # racine carrée
    assert set(Counter((e["generateur"], e["prompt_type"]) for e in ech).values()) == {6}
    retire = ech[0]["pair_id"]
    ech2, n = echantillon.remplacer([dict(e) for e in ech], [s for s in segs if s["pair_id"] != retire])
    assert n == 1 and ech2[0]["generateur"] == ech[0]["generateur"] and ech2[0]["pair_id"] != retire


def test_audit_detecte_un_raccourci():
    from constructeur import audit
    paires = []
    for i in range(30):
        h = paragraphe(6, i) + f" Au total, {i + 12} patientes ({30 + i} %) ont été incluses (Tableau {i})."
        ia = paragraphe(6, i + 3) + " Au total, une partie importante des patientes a été incluse."
        paires.append((f"p{i}", h, ia))
    r = audit.auditer(paires)
    assert r["auc_tous"] > 0.9 and r["par_indice"]["parentheses"] > 0.9
    assert audit.verdict(r["auc_tous"])[0] == "eleve"
    assert "(" not in audit.normaliser("12 patientes (54 %)")


def test_reglages_et_cles(tmp_path, monkeypatch):
    import os
    from constructeur import config as C
    env = tmp_path / ".env"
    env.write_text("GROQ_API_KEY=          # https://console.groq.com/keys\nGEMINI_API_KEY=abc  # ma clé\n")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    C.charger_env(env)
    assert "GROQ_API_KEY" not in os.environ and os.environ["GEMINI_API_KEY"] == "abc"   # commentaire ≠ clé
    C.enregistrer_cle("GROQ_API_KEY", "gsk_test", env)
    assert "GROQ_API_KEY=gsk_test" in env.read_text() and oct(env.stat().st_mode)[-3:] == "600"
    assert os.environ["GROQ_API_KEY"] == "gsk_test"
    reglages = tmp_path / "reglages.json"
    cfg = C.charger_config(reglages=None)
    cfg["generateurs"][0]["actif"] = False
    cfg["echantillon"]["taille"] = 123
    C.sauver_reglages(cfg, reglages)
    relu = C.charger_config(reglages=reglages)
    assert relu["generateurs"][0]["actif"] is False and relu["echantillon"]["taille"] == 123


def test_fichiers_de_logiciels_exclus():
    """Copie de Windows dans un dossier d'étudiant : les licences ne sont pas des travaux universitaires."""
    nettoyage = charger_config()["nettoyage"]
    assert pipeline.fichier_exclu(Path("Medecine/1407 X/Program Files/Windows Media Player/eula.txt"), nettoyage)
    assert pipeline.fichier_exclu(Path("Medecine/1407 X/WINDOWS/system32/notes.txt"), nettoyage)
    assert pipeline.fichier_exclu(Path("Medecine/1407 X/README.txt"), nettoyage)
    assert not pipeline.fichier_exclu(Path("BD2026UAM/memoire licence 2016.docx"), nettoyage)
    assert not pipeline.fichier_exclu(Path("Medecine/1407 X/these.doc"), nettoyage)


def test_telephone_en_contexte_retire_sans_toucher_aux_annees():
    page = ("Pour toute question, veuillez nous contacter au 96520767/90334476. " * 3
            + "Les effectifs passent de 2006 en 2012-2013 à 17078839 habitants. " * 20)
    texte = nettoyer_document([page])
    assert "96520767" not in texte and "90334476" not in texte
    assert "17078839" in texte and "2012-2013" in texte


def test_pseudonymisation_des_chemins():
    """Les noms de dossiers d'étudiants ne sortent pas du dataset ; la structure (même thèse) est conservée."""
    df = pd.DataFrame({"source_file": ["THESE/Medecine/1430 Awa Diallo/partie1.doc",
                                       "THESE/Medecine/1430 Awa Diallo/partie2.doc",
                                       "DEPOT/memoire Moussa.pdf", "DEPOT/autre.pdf"],
                       "text": ["a", "b", "c", "d"]})
    p = export.pseudonymiser(df, "sel")
    tout = " ".join(p["source_file"]) + " ".join(p["source_dir"]) + " ".join(p["parent_dir"])
    assert "Diallo" not in tout and "Moussa" not in tout
    assert p["source_file"].str.startswith("THESE/Medecine/dossier_").sum() == 2
    assert p.loc[0, "source_dir"] == p.loc[1, "source_dir"] and p.loc[0, "source_file"] != p.loc[1, "source_file"]
    assert p.loc[2, "source_dir"] == "DEPOT" and p.loc[2, "source_file"].endswith(".pdf")
    assert export.pseudonymiser(df, "sel")["source_file"].tolist() == p["source_file"].tolist()   # stable
    assert export.pseudonymiser(df, "autre")["source_file"].tolist() != p["source_file"].tolist()


def test_extraction_vide_ne_vide_pas_le_cache(tmp_path):
    entree, vide, cache = tmp_path / "entree", tmp_path / "vide", tmp_path / "cache"
    entree.mkdir()
    vide.mkdir()
    (entree / "memoire.txt").write_text(document(10, "memoire"), encoding="utf-8")
    (vide / "LISEZMOI.txt").write_text("Dataset exporté.", encoding="utf-8")
    cfg = charger_config()
    segments, _ = pipeline.ingerer(entree, cfg, cache)
    assert segments
    with pytest.raises(pipeline.AucunSegment):
        pipeline.ingerer(vide, cfg, cache)
    assert len(pipeline.charger_cache(cache)[0]) == len(segments)
    pipeline.ingerer(entree, cfg, cache)
    assert (cache / "segments.jsonl.bak").stat().st_size > 0


def test_tirets_uniformises_et_audites():
    from constructeur import audit
    from constructeur.nettoyage import uniformiser_tirets
    assert uniformiser_tirets("Le paludisme – maladie grave – tue.") == "Le paludisme, maladie grave, tue."
    assert uniformiser_tirets("Entre 1990–2000, les cas \u2014 surtout ruraux \u2014 ont baissé.") == \
        "Entre 1990-2000, les cas, surtout ruraux, ont baissé."
    assert uniformiser_tirets("Il a dit - en effet - que oui, peut-être.") == "Il a dit, en effet, que oui, peut-être."
    assert uniformiser_tirets("le Nord-Est et l'arc-en-ciel") == "le Nord-Est et l'arc-en-ciel"
    assert round(audit.indices("Un – deux \u2014 trois - quatre")["tirets"], 1) == 42.9   # 3 tirets, 7 jetons
    seg = SimpleNamespace(pair_id="p", source_file="a/b.pdf", chunk_index=0, text="Un texte – humain.",
                          extraction_method="natif")
    gen = pipeline.Generation("p", "ok", "Un texte \u2014 IA.", "faux:modele", "Faux", "formel", 3)
    df = export.construire([seg], {"p": gen})
    assert not df["text"].str.contains("[\u2013\u2014]").any()
    assert export.construire([seg], {"p": gen}, tirets_uniformes=False)["text"].str.contains("\u2013").any()


def test_decoupage_ne_depasse_jamais_le_maximum():
    p = lambda n: " ".join(["mot"] * (n - 1)) + "."  # noqa: E731
    phrases = lambda k, n: " ".join(f"Phrase {i} " + " ".join(["mot"] * (n - 3)) + "." for i in range(k))  # noqa: E731
    for texte in ("\n\n".join([p(150), p(300), p(250)]), "\n\n".join([p(150), phrases(10, 30), p(250)])):
        assert all(200 <= compter_mots(s) <= 400 for s in decouper(texte, 200, 400))
    seuls = [compter_mots(s) for s in decouper("\n\n".join([p(150), phrases(10, 30)]), 200, 400)]
    assert len(seuls) == 1 and 350 < seuls[0] <= 400   # le court paragraphe est complété phrase par phrase


def test_plan_depuis_echantillon():
    claude = generateurs.Generateur("Claude", "anthropic", "m")
    ollama = generateurs.Generateur("Llama (local, Ollama)", "ollama", "m")
    ech = [{"pair_id": "a", "generateur": "claude", "prompt_type": "formel"},
           {"pair_id": "b", "generateur": "Llama (local, Ollama)", "prompt_type": "fidele"},
           {"pair_id": "c", "generateur": "gpt", "prompt_type": "formel"}]
    assert pipeline.plan_depuis_echantillon(ech, [claude, ollama]) == {
        "a": ("Claude", "formel"), "b": ("Llama (local, Ollama)", "fidele")}
    fictif = generateurs.GenerateurFictif()
    assert set(pipeline.plan_depuis_echantillon(ech, [fictif])) == {"a", "b", "c"}


# --- Sélecteur de dossier de l'étape 1 -------------------------------------------------------------------------------

def test_explorateur_point_de_depart_et_sous_dossiers(tmp_path):
    from interface.explorateur import point_de_depart, sous_dossiers

    (tmp_path / "Thèses").mkdir()
    (tmp_path / "archives").mkdir()
    (tmp_path / ".cache").mkdir()
    (tmp_path / "note.txt").write_text("x", encoding="utf-8")
    assert sous_dossiers(tmp_path) == [tmp_path / "archives", tmp_path / "Thèses"]       # fichiers et cachés exclus
    assert tmp_path / ".cache" in sous_dossiers(tmp_path, caches=True)
    assert sous_dossiers(tmp_path / "absent") == []                                       # aucun plantage
    assert point_de_depart(str(tmp_path / "archives")) == (tmp_path / "archives").resolve()
    assert point_de_depart(str(tmp_path / "archives" / "pas" / "encore")) == (tmp_path / "archives").resolve()
    assert point_de_depart("") == Path.home()


def _page_corpus():
    import streamlit as st

    from interface import etape_corpus
    etape_corpus.afficher(st.session_state.cfg)


def test_bouton_parcourir_remplit_le_champ_qui_reste_modifiable(tmp_path, monkeypatch):
    from streamlit.testing.v1 import AppTest

    from interface import etape_corpus
    enregistres = []
    monkeypatch.setattr(etape_corpus, "sauver_reglages", lambda cfg: enregistres.append(cfg["dossier_source"]))
    (tmp_path / "corpus" / "master").mkdir(parents=True)
    (tmp_path / "corpus" / "doctorat").mkdir()

    at = AppTest.from_function(_page_corpus, default_timeout=30)
    at.session_state["cfg"] = {**charger_config(reglages=None), "dossier_source": str(tmp_path)}
    at.run()
    assert at.text_input[0].value == str(tmp_path)

    parcourir = next(b for b in at.button if b.label == "Parcourir…")
    parcourir.click().run()
    noms = [b.label for b in at.button]
    assert "corpus" in noms and "Choisir ce dossier" in noms

    next(b for b in at.button if b.label == "corpus").click().run()           # on descend dans « corpus »
    assert {"doctorat", "master"} <= {b.label for b in at.button}
    next(b for b in at.button if b.label == "master").click().run()
    next(b for b in at.button if b.label == "Dossier parent").click().run()    # puis on remonte
    next(b for b in at.button if b.label == "Choisir ce dossier").click().run()

    attendu = str((tmp_path / "corpus").resolve())
    assert at.text_input[0].value == attendu
    assert at.session_state["cfg"]["dossier_source"] == attendu and enregistres[-1] == attendu
    assert "Choisir ce dossier" not in [b.label for b in at.button]           # la fenêtre est refermée

    at.text_input[0].input(str(tmp_path / "corpus" / "master")).run()         # saisie manuelle toujours possible
    assert at.session_state["cfg"]["dossier_source"] == str(tmp_path / "corpus" / "master")


# --- Étape 2 avec un petit corpus ------------------------------------------------------------------------------------

def test_bornes_taille_echantillon_toujours_coherentes():
    from interface.etape_echantillon import bornes_taille

    for n_docs in range(0, 30):
        for souhaitee in (0, 1, 5, 10, 400, None):
            mini, maxi, valeur, pas = bornes_taille(n_docs, souhaitee)
            assert 1 <= mini <= valeur <= maxi and pas >= 1
    assert bornes_taille(7, 400) == (7, 7, 7, 1)          # le cas de la capture : min 10 > max 7 auparavant
    assert bornes_taille(500, 400) == (10, 500, 400, 10)  # cas normal inchangé


def _page_echantillon():
    import streamlit as st

    from interface import etape_echantillon
    etape_echantillon.afficher(st.session_state.cfg)


@pytest.mark.parametrize("n_docs", [1, 7, 10, 25])
def test_etape_echantillon_ne_plante_pas_avec_peu_de_documents(monkeypatch, n_docs):
    from streamlit.testing.v1 import AppTest

    from interface import etape_echantillon
    segments = [SimpleNamespace(source_file=f"doc_{i}.docx", pair_id=f"p{i}") for i in range(n_docs)]
    monkeypatch.setattr(etape_echantillon, "cache", lambda: (segments, [], {}, []))
    monkeypatch.setattr(etape_echantillon, "echantillon_courant", lambda: [])

    at = AppTest.from_function(_page_echantillon, default_timeout=30)
    at.session_state["cfg"] = {**charger_config(reglages=None), "dossier_source": "/home/utilisateur/Téléchargements"}
    at.run()
    assert not at.exception
    assert at.number_input[0].value == min(400, n_docs)
    assert bool(at.warning) == (n_docs < 10)
    if n_docs < 10:
        assert f"Seulement {n_docs} document(s)" in at.warning[0].value
