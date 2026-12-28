# Constructeur de dataset francophone Humain vs IA

Outil qui transforme un répertoire de **production universitaire authentique** (thèses, mémoires, rapports) en un
dataset équilibré pour entraîner et évaluer un détecteur de textes générés par IA **en français**.

Chaque document est nettoyé et découpé en segments de 200 à 400 mots (classe 0, humain). Pour un échantillon
équilibré de ces segments, des modèles de langage rédigent un texte équivalent sur le même sujet (classe 1, IA),
en alternant **plusieurs fournisseurs** (dont quatre gratuits) et **cinq styles de consigne**, pour que le détecteur
apprenne le style « IA » en général et non les tics d'un seul générateur.

L'outil a été mis au point sur le corpus réel de l'Université Abdou Moumouni (5 483 fichiers, 12 Go) : chacun de ses
réglages par défaut répond à un problème rencontré sur ce corpus (voir « Leçons du corpus réel »).

Il a été réalisé dans le cadre d'un mémoire de Master 2 Informatique Fondamentale et Appliquée de l'Université Abdou
Moumouni de Niamey. Le détecteur entraîné avec ce type de dataset est dans un autre dépôt :
[Modele_bilingue_de_detection_ia](https://github.com/AlaziI/Modele_bilingue_de_detection_ia).

> **Installer l'outil sur une autre machine ou l'héberger en ligne** : suivre le guide détaillé
> [MISE_EN_PLACE.md](MISE_EN_PLACE.md) (prérequis, installation pas à pas, clés d'API, serveur, dépannage).

**Ce dépôt ne contient que le code.** Le corpus de l'université, les textes extraits, les datasets produits et les clés
d'API n'y sont pas, et `.gitignore` empêche de les y ajouter par erreur. Chacun utilise ses propres documents.

## Installation (Ubuntu)

En une commande, sur Ubuntu 24.04 ou plus récent :

```bash
git clone https://github.com/AlaziI/Constructeur_de_dataset.git
cd Constructeur_de_dataset
./installer.sh
```

Le script installe les paquets système manquants, l'environnement Python et les bibliothèques, crée le fichier `.env`
et lance les tests. Options : `--avec-ocr` (PDF scannés), `--avec-ollama` (génération en local, sans clé),
`--sans-systeme`, `--sans-tests`, `--aide`.

Ou étape par étape, avec Python 3.12 ou plus récent (testé avec Python 3.14) :

```bash
sudo apt install git python3 python3-venv poppler-utils               # PDF (pdftotext)
sudo apt install libreoffice-writer-nogui libreoffice-impress-nogui   # .doc, .ppt, .rtf, .odt
sudo apt install tesseract-ocr tesseract-ocr-fra                      # facultatif : OCR
git clone https://github.com/AlaziI/Constructeur_de_dataset.git
cd Constructeur_de_dataset
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m pytest -q tests                                   # vérifier l'installation
```

## Parcours en six étapes

```bash
./lancer.sh        # puis ouvrir http://127.0.0.1:8501
```

L'interface reprend l'identité visuelle du détecteur (thème sombre, logo de l'UAM) :

| Étape | Rôle |
|---|---|
| **1 · Corpus** | Dossier source (parcours récursif), formats détectés, extraction en arrière-plan avec suivi en direct, bilan (segments, fichiers exclus, doublons, textes corrompus). |
| **2 · Échantillon** | Tirage équilibré : un segment par document, quotas par discipline, générateurs × styles à parts égales. |
| **3 · Fournisseurs IA** | Clés (enregistrées dans `.env`), liste des modèles disponibles, test, activation ; offre et conditions sur les données affichées pour chacun. |
| **4 · Génération** | Fournisseurs en parallèle, quotas respectés, arrêt et reprise sans perte ; génération manuelle via un assistant web gratuit. |
| **5 · Contrôle qualité** | Audit des raccourcis (AUC des indices de forme), lecture des paires côte à côte, statistiques. |
| **6 · Export** | Découpage train/validation/test par thèse, CSV `texte, provenance`, format complet, Parquet, Hugging Face, audit. |

Les tâches longues (extraction, génération) continuent si l'on change d'écran ou recharge la page ; tout est
enregistré au fil de l'eau, une interruption ne fait rien perdre.

## Fournisseurs d'IA

| Fournisseur | Offre | Variable (`.env`) | Obtenir une clé |
|---|---|---|---|
| Google Gemini | **gratuit**, sans carte | `GEMINI_API_KEY` | https://aistudio.google.com/apikey |
| Groq | **gratuit**, sans carte (≈ 30 req/min, 1 000/jour par modèle) | `GROQ_API_KEY` | https://console.groq.com/keys |
| OpenRouter, modèles « :free » | **gratuit** (20 req/min, 50/jour ; 1 000/jour après 10 $ de crédit) | `OPENROUTER_API_KEY` | https://openrouter.ai/keys |
| Mistral AI | **gratuit** (mode gratuit par défaut) | `MISTRAL_API_KEY` | https://console.mistral.ai/api-keys |
| Hugging Face | crédit d'essai mensuel | `HF_TOKEN` | https://huggingface.co/settings/tokens |
| Ollama (Llama en local) | **gratuit, illimité**, lent sur processeur | aucune | https://ollama.com/download |
| Claude (Anthropic) | payant | `ANTHROPIC_API_KEY` | https://console.anthropic.com/settings/keys |
| OpenAI | payant | `OPENAI_API_KEY` | https://platform.openai.com/api-keys |

Les quotas indiqués datent d'octobre 2026 et changent souvent : la console de chaque fournisseur fait foi. Les
identifiants de modèles aussi (Groq a retiré plusieurs modèles Llama en 2026) : l'écran 3 interroge le
fournisseur et propose les modèles réellement disponibles avec votre clé.

**Quotas gratuits.** Chaque générateur espace ses requêtes selon le débit autorisé, attend puis réessaie après une
erreur 429 (« trop de requêtes »), et s'arrête proprement quand le quota du jour est épuisé : ses segments ne sont pas
marqués en échec et reprennent au lancement suivant. Les fournisseurs travaillent en parallèle : avec quatre clés
gratuites, les quotas s'additionnent. Ordre de grandeur : 400 segments en une à deux journées de quotas gratuits.

**Sans aucune clé.** Ollama fonctionne sur l'ordinateur (installation : [MISE_EN_PLACE.md](MISE_EN_PLACE.md), A.7), et l'écran 4 propose une **génération manuelle** : copier la consigne dans un assistant web gratuit
(ChatGPT, Gemini, Le Chat, Claude.ai), coller sa réponse ; elle subit les mêmes contrôles et l'assistant utilisé est
enregistré dans le dataset.

## Confidentialité

Sauf avec Ollama ou en **mode confidentiel** (seuls des mots-clés calculés localement sont envoyés), des extraits
des documents sont transmis au fournisseur choisi. **Certaines offres gratuites peuvent réutiliser ces données** :
Google sur le niveau gratuit de Gemini ; Mistral en mode gratuit, sauf désactivation dans la console
(Admin > Privacy) ; sur OpenRouter, selon l'hébergeur du modèle. Avant de générer :

- obtenez l'accord de l'université pour ce transfert ;
- désactivez l'utilisation des données dans la console du fournisseur quand c'est possible ;
- pour des documents sensibles, utilisez Ollama ou le mode confidentiel.

Les courriels, numéros de téléphone, noms de jury, dédicaces, remerciements et serments sont retirés automatiquement,
mais pas tous les noms propres. À l'export, les noms des dossiers et des fichiers (souvent ceux des auteurs) sont
remplacés par des pseudonymes stables (`pseudonymiser = true` dans `config.toml`) ; seuls la collection, la discipline
et l'année de dépôt restent lisibles. L'interface n'est accessible que depuis l'ordinateur (`127.0.0.1`), n'envoie aucune
statistique d'usage et ne charge aucune ressource depuis Internet. Les clés sont dans `.env`, lisible par
vous seul et jamais enregistré dans Git.

## Leçons du corpus réel (choix méthodologiques à reprendre dans le mémoire)

| Problème rencontré sur le corpus de l'UAM | Réponse de l'outil |
|---|---|
| pypdf coupait les mots (« utili sateur ») : un indice « humain » artificiel | lecture des PDF par `pdftotext` |
| Une expression régulière bloquait l'extraction des heures sur une thèse | réécriture en temps linéaire ; cache par fichier et reprise |
| PDF scannés : erreurs d'OCR absentes des textes IA (raccourci) | OCR désactivé par défaut ; PDF scannés ignorés |
| Couches de texte cachées corrompues (caractères asiatiques, mots collés), colonnes entremêlées, journaux Windows | filtre de qualité à 4 critères mesurables (12 % des segments écartés) |
| Dédicaces, remerciements, liste des enseignants dans le corps des thèses (noms propres) | filtre des pages liminaires par marqueurs |
| Fichiers séparés « Dédicace.doc », « PAGE DE GARDE.doc », « Entete04.doc » | exclusion d'après le nom de fichier |
| Même thèse déposée dans plusieurs dossiers ou en plusieurs versions | dédoublonnage des segments |
| Thèse découpée en plusieurs fichiers dans un dossier d'étudiant | découpage train/test par dossier de thèse (aucune fuite) |
| Médecine ≈ 70 % du corpus | échantillon stratifié : un segment par document, quotas en racine carrée |
| Les IA arrondissent les chiffres et suppriment parenthèses et sigles : la forme trahissait la provenance (AUC 0,94) | style de consigne « fidèle » et audit des raccourcis à chaque export |
| Copie d'un système Windows dans un dossier d'étudiant (licences lues comme des mémoires) | dossiers système (`Program Files`, `WINDOWS`…) et fichiers `eula`/`readme` exclus |
| Serment d'Hippocrate et remerciements collés au corps des thèses, numéros de téléphone | marqueurs liminaires étendus ; téléphones à 8 chiffres reconnus d'après leur contexte |
| Noms des auteurs dans les noms de dossiers et de fichiers | pseudonymisation des chemins à l'export |
| Ollama arrêté par manque de mémoire, requêtes coupées, quotas gratuits | redémarrage automatique, attente du serveur, limiteur de débit, arrêt propre sur quota |

Autres principes : même normalisation pour les deux classes ; longueur demandée égale à celle du segment humain, et
réponse hors tolérance (60 à 150 %) rejetée puis redemandée ; segments et réponses non français écartés ; classes
équilibrées (un segment humain n'est exporté qu'avec sa version IA) ; tirages reproductibles (graine 42).

**L'audit des raccourcis** (écran 5, et section de la fiche du dataset) mesure l'AUC d'une régression logistique qui
ne voit que des indices de forme. Tout détecteur entraîné sur ce dataset doit être comparé à cette « ligne de base
superficielle » : un détecteur n'apporte quelque chose que s'il fait nettement mieux qu'elle.

## Architecture

```
Constructeur_de_dataset/
├── app.py                  interface (6 étapes) ; interface/ : un module par étape, style, tâches d'arrière-plan
├── generer_dataset.py      pipeline en ligne de commande (--sans-ocr, --sans-images, --processus 2…)
├── echantillonner.py       tirage de l'échantillon en ligne de commande
├── generation_manuelle.py  lots de consignes et import de réponses rédigées hors de l'outil
├── installer.sh            prépare la machine en une commande
├── lancer.sh               lance l'interface (accessible uniquement depuis cette machine)
├── config.toml             valeurs par défaut ; les choix faits dans l'interface vont dans donnees/reglages.json
├── static/                 polices et logo (servis localement)
├── constructeur/
│   ├── extraction.py       PDF, Word (.docx, .doc), PowerPoint, RTF, ODT, texte, images ; parcours récursif
│   ├── nettoyage.py        pages liminaires, bibliographie, citations, formules ; filtre de qualité
│   ├── decoupage.py, langue.py
│   ├── pipeline.py         ingestion (cache par fichier, parallèle), génération (un fil par fournisseur)
│   ├── fournisseurs.py     catalogue des fournisseurs, liste des modèles, test de clé
│   ├── generateurs.py      clients, limiteur de débit, quotas
│   ├── prompts.py          5 styles de consigne + mode confidentiel
│   ├── echantillon.py      échantillon stratifié et remplacement ciblé
│   ├── audit.py            audit des raccourcis
│   └── export.py           ensembles par thèse, CSV, Parquet, Hugging Face, fiche, métadonnées
├── tests/                  49 tests, sans appel payant ni document extérieur
└── donnees/                cache/, sortie/, reglages.json jamais enregistrés dans Git
```

## Fichiers produits (`donnees/sortie/`)

| Fichier | Contenu |
|---|---|
| `dataset_simple.csv` | une ligne par texte : `texte`, `provenance` (humain / ia) |
| `dataset_francophone_ia_humain.csv` / `.parquet` | toutes les colonnes, dont `split` |
| `hf/train.parquet`, `hf/validation.parquet`, `hf/test.parquet`, `hf/README.md` | format Hugging Face, avec la fiche du dataset et l'audit |
| `metadonnees.json` | statistiques, contrôles, audit des raccourcis, configuration utilisée |

Colonnes : `text`, `label` (0 = humain, 1 = IA), `source_file`, `source_dir`, `parent_dir`, `dir_level_1`,
`dir_level_2`, `dir_depth`, `generator_model` (modèle réellement utilisé), `prompt_type`, `char_count`, `word_count`,
`pair_id` (relie un segment humain à sa version IA), `chunk_index`, `extraction_method`, `split`.

## En ligne de commande

```bash
.venv/bin/python generer_dataset.py --etapes ingestion --sans-ocr --sans-images --processus 2 \
                 --entree /chemin/du/corpus
.venv/bin/python echantillonner.py --taille 400 --generateurs Gemini Groq OpenRouter Mistral
.venv/bin/python generer_dataset.py --etapes export
.venv/bin/python generer_dataset.py --fictif      # test complet sans API ni coût (documents dans donnees/entree/)
```

## Tests

```bash
.venv/bin/python -m pytest -q tests
```

## Crédits

Le logo de l'Université Abdou Moumouni (`static/logo-uam.png`, `static/favicon-uam.png`) appartient à l'université et
n'est utilisé ici que dans le cadre de ce mémoire. Les polices Inter et JetBrains Mono (`static/`) sont distribuées
sous licence libre SIL Open Font License.
