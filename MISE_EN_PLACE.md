# Mise en place du constructeur de dataset

Ce guide explique, étape par étape, comment installer et faire fonctionner le constructeur de dataset sur une autre
machine, à partir d'un clone de ce dépôt :

- **partie A** : installation locale, sur un ordinateur personnel (l'usage prévu et recommandé) ;
- **partie B** : hébergement sur un serveur, pour y accéder à distance.

Les commandes sont données pour **Ubuntu 24.04 ou plus récent**. Les particularités de Windows et de macOS sont
indiquées en A.10. Pour la présentation de l'outil et de la méthode, voir le [README](README.md).

## Sommaire

- [Vue d'ensemble](#vue-densemble)
- [Installation automatique en une commande](#installation-automatique-en-une-commande-installersh)
- [Partie A : installation locale](#partie-a--installation-locale)
  - A.1 Configuration matérielle
  - A.2 Logiciels système
  - A.3 Récupérer le dépôt
  - A.4 Environnement Python
  - A.5 Vérifier l'installation (tests)
  - A.6 Lancer l'interface
  - A.7 Configurer les fournisseurs d'IA (clés d'API, Ollama)
  - A.8 Construire un premier dataset
  - A.9 En ligne de commande
  - A.10 Windows et macOS
- [Partie B : hébergement sur un serveur](#partie-b--hébergement-sur-un-serveur)
  - B.1 À lire avant de commencer
  - B.2 Choisir et préparer le serveur
  - B.3 Installer l'outil
  - B.4 Lancer l'interface comme service (systemd)
  - B.5 Accès par tunnel SSH (recommandé)
  - B.6 Accès par une adresse web : Nginx, mot de passe et HTTPS
  - B.7 Pare-feu
  - B.8 Mettre à jour, sauvegarder
  - B.9 Variante : plateforme d'hébergement (PaaS)
- [Configuration](#configuration)
- [Dépannage](#dépannage)

---

## Vue d'ensemble

L'outil est un seul programme Python : une interface web faite avec Streamlit (`app.py`), qui s'appuie sur le module
`constructeur/`. Il n'y a ni base de données ni interface à compiler.

```
documents humains ──> extraction, nettoyage ──> échantillon ──> génération par IA ──> contrôle ──> export
(PDF, Word...)        (sur votre machine)                       (API en ligne ou        (CSV, Parquet,
                                                                 Ollama en local)        Hugging Face)
```

Tout ce que l'outil lit ou produit reste dans des emplacements **ignorés par Git** :

| Emplacement | Contenu |
|---|---|
| `.env` | vos clés d'API |
| `donnees/entree/` | dossier source par défaut (vous pouvez en choisir un autre dans l'interface) |
| `donnees/cache/` | textes extraits, échantillon, versions IA : c'est ce qui permet de reprendre un travail interrompu |
| `donnees/reglages.json` | choix faits dans l'interface |
| `donnees/sortie/` | dataset exporté |

---

## Installation automatique en une commande (installer.sh)

Le script `installer.sh` exécute à votre place les étapes A.2, A.4 et A.5, et prépare A.7, sur Ubuntu 24.04 ou plus
récent (ou Debian 13 ou plus récent) :

```bash
git clone https://github.com/AlaziI/Constructeur_de_dataset.git
```

```bash
cd Constructeur_de_dataset
```

```bash
./installer.sh
```

```bash
./lancer.sh
```

Si `git` n'est pas encore installé : `sudo apt install git`.

| Étape | Action | Section du guide |
|---|---|---|
| 1 | installe les paquets système qui manquent ; `sudo` demande votre mot de passe seulement s'il manque quelque chose | A.2 |
| 2 | vérifie Python (3.12 ou plus récent) et les outils de lecture des documents | A.2 |
| 3 | crée l'environnement Python `.venv`, installe `requirements.txt` et vérifie que tout se charge | A.4 |
| 4 | crée le fichier `.env` sans clé s'il n'existe pas et, avec `--avec-ollama`, installe Ollama et son modèle | A.7 |
| 5 | lance les tests automatiques | A.5 |

| Option | Effet |
|---|---|
| `--avec-ocr` | ajoute la lecture des PDF scannés et des images (`tesseract-ocr`, `tesseract-ocr-fra`) ; l'OCR reste à activer à l'écran 1 |
| `--avec-ollama` | installe Ollama avec son script officiel et télécharge le modèle prévu par `config.toml` (environ 5 Go) |
| `--sans-systeme` | n'installe aucun paquet système (pas de `sudo`) : signale seulement ce qui manque |
| `--sans-tests` | saute les tests finaux |
| `--aide` | affiche l'aide |

Le script peut être relancé autant de fois que nécessaire : un fichier `.env` existant et le dossier `donnees/` ne sont
jamais modifiés ; un environnement `.venv` trop ancien ou cassé est recréé. Il reste ensuite à ajouter au moins un
fournisseur d'IA (A.7), puis à construire un premier dataset (A.8).

Pour comprendre chaque étape ou faire l'installation à la main, suivre la partie A.

---

## Partie A : installation locale

### A.1 Configuration matérielle

| Ressource | Minimum | Recommandé |
|---|---|---|
| Processeur | 2 cœurs, 64 bits | 4 cœurs |
| Mémoire vive | 4 Go | 8 Go (plusieurs fichiers lus en parallèle, ou modèle Ollama) |
| Disque | 2 Go libres | 10 Go avec LibreOffice et un modèle Ollama |

L'environnement Python occupe environ 750 Mo. Une carte graphique n'est pas nécessaire ; elle accélère seulement
Ollama.

### A.2 Logiciels système

```bash
sudo apt update
```

```bash
sudo apt install -y git python3 python3-venv poppler-utils libreoffice-writer-nogui libreoffice-impress-nogui
```

| Paquet | Obligatoire | Rôle |
|---|---|---|
| `git` | oui | cloner le dépôt |
| `python3`, `python3-venv` | oui | faire tourner l'outil |
| `poppler-utils` | fortement recommandé | lecture des PDF (`pdftotext`) ; sans lui, `pypdf` prend le relais mais coupe parfois les mots, ce qui fausse le dataset |
| `libreoffice-writer-nogui` | pour `.doc`, `.rtf`, `.odt` | conversion des anciens formats ; sans lui, ces fichiers sont signalés « non lus » |
| `libreoffice-impress-nogui` | pour `.ppt` | conversion des anciens diaporamas |

Les formats `.docx`, `.pptx`, `.txt` et `.md` sont lus sans outil supplémentaire. Pour les `.doc` seulement, `antiword`
(`sudo apt install antiword`) est une solution plus légère que LibreOffice.

**Facultatif : OCR** (PDF scannés et images), désactivé par défaut car les erreurs de lecture deviennent un indice
« humain » pour le détecteur :

```bash
sudo apt install -y tesseract-ocr tesseract-ocr-fra
```

**Vérifier la version de Python** : il faut **Python 3.12 ou plus récent** (outil testé avec Python 3.14).

```bash
python3 --version
```

Sur un système plus ancien (Ubuntu 22.04 fournit Python 3.10), installer une version récente, par exemple avec le
dépôt `deadsnakes` (`sudo add-apt-repository ppa:deadsnakes/ppa`, puis `sudo apt install python3.12 python3.12-venv`),
et remplacer `python3` par `python3.12` en A.4.

### A.3 Récupérer le dépôt

```bash
git clone https://github.com/AlaziI/Constructeur_de_dataset.git
```

```bash
cd Constructeur_de_dataset
```

Toutes les commandes suivantes se lancent depuis ce dossier.

### A.4 Environnement Python

On installe les bibliothèques dans un **environnement virtuel** : un dossier `.venv/` propre au projet. Le script
`lancer.sh` s'attend à le trouver à la racine du dépôt.

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install --upgrade pip
```

```bash
.venv/bin/pip install -r requirements.txt
```

Il n'est pas nécessaire d'« activer » l'environnement : les commandes de ce guide appellent directement
`.venv/bin/python`.

### A.5 Vérifier l'installation (tests)

```bash
.venv/bin/python -m pytest -q tests
```

Résultat attendu : `49 passed` (environ 30 secondes), ou `48 passed, 1 skipped` si Tesseract n'est pas installé. Les
tests n'appellent aucune API, ne coûtent rien et fabriquent eux-mêmes leurs documents.

### A.6 Lancer l'interface

```bash
./lancer.sh
```

Ouvrir ensuite http://127.0.0.1:8501 dans un navigateur. **Ctrl+C** dans le terminal arrête l'outil.

Le message « Pas de fichier .env » est normal après une installation à la main : il disparaît une fois une clé
enregistrée (A.7).

**Sans le script**, ou pour choisir un autre port :

```bash
.venv/bin/python -m streamlit run app.py --server.port 8502
```

Lancer la commande depuis la racine du dépôt : c'est là que Streamlit lit `.streamlit/config.toml` (adresse, port,
thème, polices).

### A.7 Configurer les fournisseurs d'IA (clés d'API, Ollama)

Il faut **au moins un** fournisseur pour produire les textes IA. Plusieurs valent mieux : le détecteur apprend alors
le style « IA » en général, pas celui d'un seul modèle.

**Méthode 1 : dans l'interface (la plus simple).** Écran « 3 · Fournisseurs IA » : cliquer sur « Obtenir une clé »,
créer la clé sur le site du fournisseur, la coller, « Enregistrer la clé », puis « Lister les modèles disponibles » et
« Tester ». La clé est écrite dans `.env`, lisible par vous seul.

**Méthode 2 : à la main.**

```bash
cp .env.example .env && chmod 600 .env
```

Ouvrir `.env` et compléter les lignes utiles, par exemple `GROQ_API_KEY=votre_cle`, puis relancer l'outil.

| Variable | Fournisseur | Offre | Créer une clé |
|---|---|---|---|
| `GEMINI_API_KEY` | Google Gemini | gratuite | https://aistudio.google.com/apikey |
| `GROQ_API_KEY` | Groq | gratuite | https://console.groq.com/keys |
| `OPENROUTER_API_KEY` | OpenRouter (modèles « :free ») | gratuite | https://openrouter.ai/keys |
| `MISTRAL_API_KEY` | Mistral AI | gratuite | https://console.mistral.ai/api-keys |
| `HF_TOKEN` | Hugging Face | crédit d'essai | https://huggingface.co/settings/tokens |
| `ANTHROPIC_API_KEY` | Claude (Anthropic) | payante | https://console.anthropic.com/settings/keys |
| `OPENAI_API_KEY` | OpenAI | payante | https://platform.openai.com/api-keys |

Les offres, quotas et noms de modèles changent souvent : la console de chaque fournisseur fait foi.

**Règles de sécurité :**

- ne jamais écrire une clé dans `config.toml`, dans le code ou dans un message de commit ;
- ne jamais ajouter `.env` à Git (`.gitignore` l'exclut déjà ; ne pas utiliser `git add -f`) ;
- si une clé a été publiée, même quelques minutes, la **révoquer** sur le site du fournisseur et en créer une autre :
  la supprimer du dépôt ne suffit pas, elle reste dans l'historique.

**Sans clé : Ollama, sur votre machine.** Gratuit, illimité, et aucun texte ne quitte l'ordinateur ; en contrepartie,
plusieurs minutes par texte sur un processeur ordinaire. Installer Ollama depuis https://ollama.com/download, puis
télécharger un modèle :

```bash
ollama pull llama3
```

C'est le modèle prévu par `config.toml` (`llama3:latest`, environ 5 Go ; 8 Go de mémoire au minimum). Sur une machine
plus modeste, prendre `ollama pull llama3.2:3b` (environ 2 Go) et écrire `llama3.2:3b` dans le champ « Modèle » de la
carte Ollama, écran 3.

**Sans clé ni Ollama : génération manuelle.** L'écran 4 affiche chaque consigne à copier dans un assistant web
(ChatGPT, Gemini, Le Chat...) et un champ pour coller la réponse.

### A.8 Construire un premier dataset

Préparer un dossier de documents rédigés par des humains, en français. Les sous-dossiers sont parcourus ; un premier
niveau par discipline (`corpus/Chimie/`, `corpus/Geographie/`...) permet d'équilibrer l'échantillon. Pour un
simple essai, prévoir au moins une dizaine de documents de plusieurs pages.

1. **Corpus** : indiquer le dossier source, puis « Extraire et découper ».
2. **Fournisseurs IA** (écran 3) : à régler avant l'échantillon, qui se répartit entre les fournisseurs prêts.
3. **Échantillon** (écran 2) : choisir la taille, les générateurs et les styles, puis « Tirer l'échantillon ».
4. **Génération** : commencer par une dizaine de segments pour vérifier la qualité, puis traiter le reste. On peut
   arrêter et reprendre à tout moment.
5. **Contrôle qualité** : lire quelques paires et consulter l'audit des raccourcis (au moins 10 paires).
6. **Export** : « Écrire tous les formats ». Les fichiers sont dans `donnees/sortie/`, et téléchargeables en zip.

**Confidentialité.** Sauf avec Ollama ou en mode confidentiel (écran 4), des extraits de vos documents sont envoyés au
fournisseur choisi. Vérifier que vous en avez le droit, et obtenir l'accord de l'établissement avant d'envoyer ou de
publier des travaux d'étudiants, y compris un dataset construit à partir d'eux.

### A.9 En ligne de commande

Les mêmes étapes sans interface :

```bash
.venv/bin/python generer_dataset.py --etapes ingestion --sans-images --processus 2 --entree /chemin/du/corpus
```

```bash
.venv/bin/python echantillonner.py --taille 400 --generateurs Gemini Groq OpenRouter Mistral
```

```bash
.venv/bin/python generer_dataset.py --etapes generation --limite 20
```

```bash
.venv/bin/python generer_dataset.py --etapes export
```

- Les noms donnés à `--generateurs` sont ceux de `config.toml` (champ `nom`). Mettre entre guillemets ceux qui
  contiennent des espaces : `"Llama 3 8B (local, Ollama)"`.
- `--limite 20` ne génère que 20 textes ; relancer sans limite pour finir. Les textes déjà faits ne sont pas refaits.
- Sans échantillon, la génération porte sur **tous** les segments extraits, ce qui peut coûter cher : tirer d'abord un
  échantillon.
- `--help` après chaque commande affiche toutes les options.

**Essai complet sans clé ni coût**, avec un générateur fictif (il mélange les phrases : le résultat ne sert qu'à
vérifier que tout fonctionne). Placer quelques documents dans `donnees/entree/`, puis :

```bash
.venv/bin/python generer_dataset.py --fictif --cache /tmp/essai_cache --sortie /tmp/essai_sortie
```

Avec peu de documents, des avertissements sur un ensemble vide sont normaux.

### A.10 Windows et macOS

**Windows.** Utiliser **WSL 2** (sous-système Linux de Windows) : dans PowerShell en administrateur,
`wsl --install -d Ubuntu-24.04`, redémarrer, ouvrir le terminal « Ubuntu », puis suivre ce guide à partir de A.2. Les
fichiers de Windows sont visibles dans `/mnt/c/Users/...`. Sans WSL, l'outil n'a pas été testé et la conversion par
LibreOffice risque de ne pas fonctionner.

**macOS** (non testé). Avec Homebrew (https://brew.sh) :

```bash
brew install git python@3.12 poppler
```

```bash
brew install --cask libreoffice
```

Suivre ensuite le guide à partir de A.3, avec `python3.12 -m venv .venv`. `lancer.sh` utilise la commande Linux `ss`
pour vérifier le port : sous macOS, préférer la commande directe `.venv/bin/python -m streamlit run app.py`.

---

## Partie B : hébergement sur un serveur

### B.1 À lire avant de commencer

Cet outil a été conçu pour **une personne, sur sa propre machine**. En ligne, il faut en tenir compte :

- **Il n'a pas de page de connexion.** Toute personne qui atteint l'interface peut lire les documents, parcourir les
  dossiers du serveur, déposer des fichiers et dépenser les quotas de vos clés d'API. **Ne jamais l'exposer sur
  Internet sans mot de passe.**
- **Il n'a qu'un seul espace de travail.** Tous les visiteurs partagent le même corpus, le même échantillon et le même
  export.
- **Les documents quittent votre ordinateur** pour le serveur : vérifier que vous en avez le droit.

Deux accès sont décrits : le **tunnel SSH** (B.5), le plus simple et le plus sûr pour une seule personne, et une
**adresse web protégée** par mot de passe et HTTPS (B.6), pour une petite équipe.

```
Tunnel :  votre navigateur ──SSH──> serveur ──> Streamlit sur 127.0.0.1:8501
Web    :  navigateur ──HTTPS──> Nginx (mot de passe) ──> Streamlit sur 127.0.0.1:8501
```

### B.2 Choisir et préparer le serveur

Un serveur virtuel (VPS) sous Ubuntu 24.04 LTS convient :

| Ressource | Minimum | Recommandé |
|---|---|---|
| Processeur | 1 vCPU | 2 vCPU |
| Mémoire | 2 Go | 4 Go (8 Go ou plus avec Ollama sur le serveur) |
| Disque | 10 Go | 20 Go, plus la taille du corpus |

L'interface seule occupe environ 300 Mo de mémoire ; la lecture d'un gros corpus et LibreOffice en demandent davantage.

Se connecter au serveur (`ssh utilisateur@adresse_ip`), puis :

```bash
sudo apt update && sudo apt upgrade -y
```

```bash
sudo apt install -y git python3 python3-venv poppler-utils libreoffice-writer-nogui libreoffice-impress-nogui
```

Créer un compte dédié, sans droits d'administration :

```bash
sudo adduser --system --group --home /opt/constructeur constructeur
```

### B.3 Installer l'outil

```bash
sudo -u constructeur -H git clone https://github.com/AlaziI/Constructeur_de_dataset.git /opt/constructeur/app
```

```bash
sudo -u constructeur -H bash -c 'cd /opt/constructeur/app && python3 -m venv .venv && .venv/bin/pip install --upgrade pip && .venv/bin/pip install -r requirements.txt'
```

```bash
sudo -u constructeur -H bash -c 'cd /opt/constructeur/app && .venv/bin/python -m pytest -q tests'
```

Placer les clés d'API dans `.env` (ou les saisir plus tard dans l'interface) :

```bash
sudo -u constructeur -H bash -c 'cd /opt/constructeur/app && cp .env.example .env && chmod 600 .env'
```

```bash
sudo nano /opt/constructeur/app/.env
```

Envoyer le corpus, **depuis votre ordinateur** :

```bash
rsync -av /chemin/du/corpus/ utilisateur@adresse_ip:/tmp/corpus/
```

puis, **sur le serveur**, le ranger dans le dossier d'entrée du compte dédié :

```bash
sudo rsync -a --chown=constructeur:constructeur /tmp/corpus/ /opt/constructeur/app/donnees/entree/ && rm -r /tmp/corpus
```

### B.4 Lancer l'interface comme service (systemd)

```bash
sudo nano /etc/systemd/system/constructeur.service
```

```ini
[Unit]
Description=Constructeur de dataset (Streamlit)
After=network.target

[Service]
Type=simple
User=constructeur
Group=constructeur
WorkingDirectory=/opt/constructeur/app
Environment=HOME=/opt/constructeur
ExecStart=/opt/constructeur/app/.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501
Restart=always
RestartSec=5
# Durcissement : le service ne peut écrire que dans son dossier et ne voit pas les dossiers personnels
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths=/opt/constructeur
ProtectHome=true

[Install]
WantedBy=multi-user.target
```

- `WorkingDirectory` est indispensable : Streamlit y lit `.streamlit/config.toml`.
- `--server.address 127.0.0.1` : l'interface n'est pas joignable directement depuis Internet. **Ne pas la remplacer par
  `0.0.0.0`.**
- `HOME` : LibreOffice et Streamlit ont besoin d'un dossier personnel valide.

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now constructeur
```

Vérifier (la seconde commande doit répondre `ok`) :

```bash
sudo systemctl status constructeur
```

```bash
curl -s http://127.0.0.1:8501/_stcore/health
```

Les journaux :

```bash
sudo journalctl -u constructeur -f
```

### B.5 Accès par tunnel SSH (recommandé)

Rien d'autre à installer : ni nom de domaine, ni Nginx, ni certificat. **Sur votre ordinateur** :

```bash
ssh -N -L 8501:127.0.0.1:8501 utilisateur@adresse_ip
```

Laisser ce terminal ouvert et aller sur http://localhost:8501. Seules les personnes qui ont un accès SSH au serveur
peuvent utiliser l'outil. Si le port 8501 est déjà pris sur votre ordinateur : `-L 8600:127.0.0.1:8501`, puis
http://localhost:8600.

### B.6 Accès par une adresse web : Nginx, mot de passe et HTTPS

Il faut un nom de domaine dont l'enregistrement DNS `A` pointe vers le serveur. Remplacer partout
`constructeur.exemple.org` par le vôtre.

```bash
sudo apt install -y nginx apache2-utils certbot python3-certbot-nginx
```

**Créer le mot de passe** (la commande le demande ; `alice` est un exemple de nom d'utilisateur) :

```bash
sudo htpasswd -c /etc/nginx/constructeur.htpasswd alice
```

Pour ajouter une autre personne, relancer la commande **sans** `-c`, qui recréerait le fichier.

```bash
sudo nano /etc/nginx/sites-available/constructeur
```

```nginx
server {
    listen 80;
    server_name constructeur.exemple.org;

    # Même limite que maxUploadSize dans .streamlit/config.toml
    client_max_body_size 500m;

    auth_basic "Constructeur de dataset";
    auth_basic_user_file /etc/nginx/constructeur.htpasswd;

    location / {
        proxy_pass http://127.0.0.1:8501;
        proxy_http_version 1.1;

        # Streamlit communique par WebSocket : sans ces lignes, la page reste vide
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        # Streamlit refuse (403) une connexion dont l'hôte ne correspond pas à l'adresse du site
        proxy_set_header Host $host;

        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # La connexion reste ouverte pendant toute la visite
        proxy_read_timeout 86400s;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/constructeur /etc/nginx/sites-enabled/
```

```bash
sudo nginx -t && sudo systemctl reload nginx
```

Activer le HTTPS **avant** de se connecter pour la première fois : en HTTP simple, le mot de passe et les clés
saisies dans l'interface circulent en clair.

```bash
sudo certbot --nginx -d constructeur.exemple.org
```

Vérifier que l'accès sans mot de passe est refusé (réponse attendue : `401`) :

```bash
curl -s -o /dev/null -w "%{http_code}\n" https://constructeur.exemple.org/
```

### B.7 Pare-feu

**Autoriser SSH avant d'activer le pare-feu**, sinon la connexion au serveur sera coupée :

```bash
sudo ufw allow OpenSSH
```

Seulement avec l'accès web (B.6) :

```bash
sudo ufw allow "Nginx Full"
```

```bash
sudo ufw enable
```

Le port 8501 reste fermé.

### B.8 Mettre à jour, sauvegarder

Attendre la fin d'une extraction ou d'une génération en cours (sinon elle est interrompue ; elle reprendra au prochain
lancement), puis :

```bash
sudo -u constructeur -H bash -c 'cd /opt/constructeur/app && git pull && .venv/bin/pip install -r requirements.txt'
```

```bash
sudo systemctl restart constructeur
```

`git pull` ne touche ni à `.env` ni à `donnees/`. Pour sauvegarder le travail (les versions IA coûtent du temps ou de
l'argent), copier `donnees/` :

```bash
sudo tar czf /root/constructeur_donnees.tar.gz -C /opt/constructeur/app donnees
```

Garder cette archive privée : elle contient le texte des documents. Elle contient aussi
`donnees/cache/sel_pseudonymes.txt`, le secret qui garde les mêmes pseudonymes d'un export à l'autre.

### B.9 Variante : plateforme d'hébergement (PaaS)

L'outil peut tourner sur une plateforme qui exécute des applications Python avec WebSocket, mais ce n'est pas
recommandé pour des documents confidentiels. Réglages à reporter :

| Réglage | Valeur |
|---|---|
| Version de Python | 3.12 ou plus récente |
| Construction | `pip install -r requirements.txt` |
| Démarrage | `python -m streamlit run app.py --server.address 0.0.0.0 --server.port $PORT` |
| Mémoire | 1 Go au minimum, 2 Go conseillés |
| Vérification de santé | `/_stcore/health` |
| Clés d'API | variables d'environnement secrètes de la plateforme (mêmes noms qu'en A.7) |

Conditions à respecter :

- **activer une authentification** devant l'application (proposée par la plateforme ou par un service placé devant) :
  ici, l'adresse `0.0.0.0` la rend publique ;
- **prévoir un disque persistant** monté sur `donnees/`, sinon tout est perdu à chaque redémarrage ;
- `pdftotext` et LibreOffice sont rarement installés : il faut une plateforme qui accepte des paquets système ou une
  image Docker ;
- Ollama n'y est généralement pas utilisable.

---

## Configuration

### Clés d'API

Ce sont les variables du tableau A.7. Aucune n'est obligatoire. Elles sont lues dans l'environnement du système, puis
dans `.env`. **Si une variable existe aux deux endroits, celle du système l'emporte** au démarrage.

### Réglages de l'outil

`config.toml` contient les valeurs par défaut, commentées une par une : taille des segments, nettoyage, taille de
l'échantillon, styles de consigne, longueur acceptée, générateurs, proportions de l'export.

Les choix faits dans l'interface sont enregistrés dans `donnees/reglages.json` et **l'emportent sur `config.toml`**.
Pour revenir aux valeurs par défaut, arrêter l'outil puis supprimer ce fichier :

```bash
rm donnees/reglages.json
```

### Ajouter un générateur

Ajouter un bloc dans `config.toml`. Pour un service compatible avec l'interface d'OpenAI et absent du catalogue :

```toml
[[generateurs]]
nom = "Mon service"
fournisseur = "compatible_openai"
modele = "nom-du-modele"
url_base = "https://api.exemple.org/v1"
variable_cle = "MON_SERVICE_API_KEY"   # nom de la variable, jamais la clé elle-même
actif = true
```

puis mettre `MON_SERVICE_API_KEY=...` dans `.env`. Ce type de générateur n'a pas de carte dans l'écran 3 : il s'active
par `actif` dans `config.toml`.

**Ollama sur une autre machine** : ajouter `url_base = "http://adresse:11434/v1"` au bloc Ollama de `config.toml`. Les
boutons « Lister » et « Tester » de l'écran 3 continuent, eux, d'interroger la machine locale.

### Réglages de l'interface web

Ils sont dans `.streamlit/config.toml`. Chacun peut être remplacé par une option ou par une variable
d'environnement :

| Réglage | Défaut | Option | Variable |
|---|---|---|---|
| Port | `8501` | `--server.port 8502` | `STREAMLIT_SERVER_PORT` |
| Adresse d'écoute | `127.0.0.1` | `--server.address ...` | `STREAMLIT_SERVER_ADDRESS` |
| Taille maximale d'un fichier déposé (Mo) | `500` | `--server.maxUploadSize 200` | `STREAMLIT_SERVER_MAX_UPLOAD_SIZE` |

`lancer.sh` vérifie toujours le port 8501 : pour un autre port, utiliser la commande directe (A.6).

---

## Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| `lancer.sh` : « Environnement Python absent » | `.venv/` n'existe pas à la racine du dépôt | lancer `./installer.sh`, ou refaire A.4 |
| `installer.sh` s'arrête à une étape | cause affichée juste au-dessus du message | la corriger puis relancer `./installer.sh` : il reprend sans rien perdre |
| `lancer.sh` : « Le port 8501 est déjà utilisé » | l'outil tourne déjà | ouvrir http://127.0.0.1:8501, ou arrêter le processus indiqué |
| `./lancer.sh: Permission non accordée` | droit d'exécution perdu | `chmod +x lancer.sh`, ou `bash lancer.sh` |
| `pip install` ne trouve pas une version | Python trop ancien | installer Python 3.12 ou plus récent (A.2) et recréer `.venv` |
| `ensurepip is not available` en créant `.venv` | paquet `python3-venv` absent | `sudo apt install python3-venv` |
| Logo absent, thème clair | outil lancé depuis un autre dossier | lancer depuis la racine du dépôt |
| « Ce dossier n'existe pas » (écran 1) | chemin source erroné | utiliser « Parcourir… » |
| Fichiers `.doc`, `.ppt`, `.rtf`, `.odt` « non lus » | LibreOffice absent | installer les paquets de A.2, puis relancer l'outil et l'extraction |
| « PDF scanné ignoré » | le PDF ne contient que des images | comportement voulu ; pour les lire, installer Tesseract et activer l'OCR (écran 1) |
| Mots coupés dans les textes issus de PDF | `pdftotext` absent | `sudo apt install poppler-utils`, supprimer `donnees/cache/fichiers/` et relancer l'extraction |
| « Aucun segment trouvé » | mauvais dossier, documents trop courts (moins de 150 mots après nettoyage) ou non français | vérifier le dossier source et le détail par fichier (écran 1) ; le travail précédent est conservé |
| Extraction arrêtée par manque de mémoire | trop de fichiers lus en parallèle | réduire « Fichiers lus en parallèle » à 1 (écran 1) |
| « Aucun fournisseur n'est prêt » | aucune clé, ou interrupteur « Utiliser » désactivé | A.7 |
| « Clé refusée (401) » | clé erronée ou révoquée | en créer une nouvelle |
| Une clé modifiée dans `.env` n'est pas prise en compte | outil non relancé, ou variable du même nom définie dans le système | relancer l'outil ; vérifier que `printenv GROQ_API_KEY` n'affiche rien (adapter le nom) |
| « Modèle introuvable (404) » | modèle retiré par le fournisseur | « Lister les modèles disponibles », puis en choisir un autre |
| « Quota atteint (429) », fournisseur arrêté | quota gratuit épuisé | relancer plus tard : la génération reprend où elle en était |
| « Service injoignable » | pas d'Internet, ou Ollama arrêté | vérifier la connexion, ou lancer `ollama serve` |
| Ollama : « Modèle introuvable » | modèle non téléchargé | `ollama pull llama3` (ou le modèle indiqué à l'écran 3) |
| « Longueur hors tolérance » fréquente | modèle trop petit pour respecter la consigne | choisir un modèle plus grand, ou élargir `tolerance_longueur` dans `config.toml` |
| Une modification de `config.toml` est sans effet | `donnees/reglages.json` l'emporte | voir « Réglages de l'outil » |
| Export : « L'ensemble « validation » est vide » | trop peu de documents | ajouter des documents : un même document n'est jamais partagé entre ensembles |
| En ligne : page vide ou « Connecting » sans fin | WebSocket bloqué | vérifier les lignes `Upgrade`, `Connection` et `Host` de Nginx (B.6) |
| En ligne : `502 Bad Gateway` | le service est arrêté | `sudo systemctl status constructeur`, puis `sudo journalctl -u constructeur -n 50` |
| En ligne : `413 Request Entity Too Large` | limite de Nginx | augmenter `client_max_body_size` |
| En ligne : `Permission denied` ou `Read-only file system` | écriture hors de `/opt/constructeur` | garder le corpus et les données dans ce dossier (B.3, B.4) |
