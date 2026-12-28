#!/usr/bin/env bash
# Prépare une machine pour le constructeur de dataset, de A à Z, en une commande.
#
#   ./installer.sh                 installation complète (paquets système, Python, fichier .env, tests)
#   ./installer.sh --avec-ocr      ajoute la lecture des PDF scannés et des images (Tesseract)
#   ./installer.sh --avec-ollama   ajoute Ollama et son modèle : génération en local, sans clé (environ 5 Go)
#   ./installer.sh --sans-systeme  ne touche pas aux paquets système (pas de sudo) : vérifie seulement leur présence
#   ./installer.sh --sans-tests    saute les tests finaux
#   ./installer.sh --aide          affiche cette aide
#
# Le script peut être relancé sans risque : ce qui est déjà en place est conservé, vos clés et vos données aussi.
# Prévu pour Ubuntu 24.04 ou plus récent (et Debian 13 ou plus récent). Ensuite : ./lancer.sh
set -euo pipefail
cd "$(dirname "$0")"

# --- Options ---
AVEC_OCR=0; AVEC_OLLAMA=0; SYSTEME=1; TESTS=1
for arg in "$@"; do
  case "$arg" in
    --avec-ocr) AVEC_OCR=1 ;;
    --avec-ollama) AVEC_OLLAMA=1 ;;
    --sans-systeme) SYSTEME=0 ;;
    --sans-tests) TESTS=0 ;;
    -h|--aide|--help) sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "✗ Option inconnue « $arg » (voir ./installer.sh --aide)" >&2; exit 1 ;;
  esac
done

PYTHON_MIN="3.12"      # versions figées de requirements.txt : Python 3.12 ou plus récent

ETAPE=0
etape() { ETAPE=$((ETAPE + 1)); echo; echo "[$ETAPE/5] $*"; }
info() { echo "  → $*"; }
ok() { echo "  ✓ $*"; }
attention() { echo "  ! $*"; }
erreur() { echo; echo "✗ $*" >&2; exit 1; }
echec() { echo; echo "✗ Échec à l'étape $ETAPE (ligne $1). Corrigez le problème ci-dessus puis relancez ./installer.sh" >&2; }
trap 'echec $LINENO' ERR

present() { command -v "$1" >/dev/null 2>&1; }
paquet_installe() { dpkg-query -W -f='${Status}\n' "$1" 2>/dev/null | grep -q "ok installed"; }

# Python >= 3.12 disponible sur la machine : le plus récent d'abord
trouver_python() {
  local cmd
  for cmd in python3.14 python3.13 python3.12 python3; do
    if present "$cmd" && "$cmd" -c "import sys; sys.exit(sys.version_info < (3, 12))" 2>/dev/null; then
      echo "$cmd"; return 0
    fi
  done
  return 1
}

echo "Installation du constructeur de dataset dans : $PWD"
[ -f requirements.txt ] && [ -f app.py ] && [ -d constructeur ] || erreur "Le dépôt cloné est incomplet (requirements.txt, app.py ou constructeur/ manque)."

# ---------------------------------------------------------------------------------------------
etape "Paquets système"
manquants=()
present git || manquants+=(git)
present ss || manquants+=(iproute2)
present python3 || manquants+=(python3)
present pdftotext || manquants+=(poppler-utils)
if present dpkg-query; then
  paquet_installe python3-venv || manquants+=(python3-venv)
  # La version complète de LibreOffice convient aussi bien que la version sans interface (« nogui »)
  for module in writer impress; do
    paquet_installe "libreoffice-$module" || paquet_installe "libreoffice-$module-nogui" || manquants+=("libreoffice-$module-nogui")
  done
  if [ "$AVEC_OCR" = 1 ]; then
    paquet_installe tesseract-ocr || manquants+=(tesseract-ocr)
    paquet_installe tesseract-ocr-fra || manquants+=(tesseract-ocr-fra)
  fi
fi
if [ "$AVEC_OLLAMA" = 1 ]; then present curl || manquants+=(curl); fi

if [ ${#manquants[@]} -eq 0 ]; then
  ok "Tous les paquets système sont déjà installés."
elif [ "$SYSTEME" = 0 ]; then
  attention "Paquets manquants (non installés, option --sans-systeme) : ${manquants[*]}"
elif present apt-get; then
  info "Installation de : ${manquants[*]} (votre mot de passe peut être demandé)"
  SUDO=""; [ "$(id -u)" -eq 0 ] || SUDO="sudo"
  $SUDO apt-get update -qq
  $SUDO apt-get install -y -qq "${manquants[@]}"
  ok "Paquets système installés."
else
  attention "apt-get introuvable (système autre qu'Ubuntu ou Debian). Installez vous-même : ${manquants[*]}"
  attention "Voir MISE_EN_PLACE.md, section A.10 (Windows et macOS)."
fi

# ---------------------------------------------------------------------------------------------
etape "Version de Python et outils de lecture des documents"
PY_SYS=$(trouver_python) || erreur "Python $PYTHON_MIN ou plus récent est introuvable (version présente : $(python3 --version 2>&1 || echo aucune)). Voir MISE_EN_PLACE.md, section A.2."
ok "Python : $("$PY_SYS" --version) ($(command -v "$PY_SYS"))"
if present pdftotext; then ok "PDF : pdftotext"
else attention "pdftotext absent : les PDF seront lus par pypdf, qui coupe parfois les mots (sudo apt install poppler-utils)"; fi
if present soffice || present libreoffice; then ok "Formats .doc, .ppt, .rtf, .odt : LibreOffice"
else attention "LibreOffice absent : les .doc, .ppt, .rtf et .odt ne seront pas lus (sudo apt install libreoffice-writer-nogui libreoffice-impress-nogui)"; fi
if present tesseract; then ok "OCR (facultatif) : Tesseract"
else info "OCR non installé (facultatif, option --avec-ocr) : les PDF scannés seront ignorés."; fi

# ---------------------------------------------------------------------------------------------
etape "Environnement Python (.venv) et dépendances"
PY=".venv/bin/python"
if [ -e .venv ] && ! "$PY" -c "import sys, pip; sys.exit(sys.version_info < (3, 12))" 2>/dev/null; then
  attention "L'environnement .venv existant est inutilisable ou trop ancien : il est recréé."
  rm -rf .venv
fi
if [ ! -x "$PY" ]; then
  info "Création de .venv avec $PY_SYS…"
  "$PY_SYS" -m venv .venv || erreur "Création de .venv impossible : installez le paquet venv de cette version (sudo apt install python3-venv, ou $PY_SYS-venv)."
fi
ok "Environnement : $("$PY" --version)"
info "Installation des bibliothèques de requirements.txt (quelques minutes la première fois)…"
"$PY" -m pip install --quiet --upgrade pip
"$PY" -m pip install --quiet -r requirements.txt
"$PY" -m pip check >/dev/null || attention "pip signale des dépendances incohérentes (voir « $PY -m pip check »)."
"$PY" -c "import streamlit, anthropic, openai, pandas, pyarrow, sklearn, docx, pptx, constructeur.pipeline, constructeur.export" \
  || erreur "Les bibliothèques ne se chargent pas : voir la section Dépannage de MISE_EN_PLACE.md."
ok "Bibliothèques installées et chargées."

# ---------------------------------------------------------------------------------------------
etape "Fournisseurs d'IA"
if [ -f .env ]; then
  ok "Fichier .env déjà présent : conservé tel quel."
else
  (umask 077 && cp .env.example .env)
  chmod 600 .env
  ok "Fichier .env créé, sans clé (lisible par vous seul, ignoré par Git)."
fi
if [ "$AVEC_OLLAMA" = 1 ]; then
  if present ollama; then
    ok "Ollama est déjà installé."
  elif [ "$SYSTEME" = 0 ]; then
    attention "Ollama absent (non installé, option --sans-systeme) : https://ollama.com/download"
  else
    info "Installation d'Ollama avec son script officiel (votre mot de passe peut être demandé)…"
    SCRIPT_OLLAMA=$(mktemp)
    curl -fsSL https://ollama.com/install.sh -o "$SCRIPT_OLLAMA"
    sh "$SCRIPT_OLLAMA"
    rm -f "$SCRIPT_OLLAMA"
    ok "Ollama installé."
  fi
  if present ollama; then
    # Modèle prévu par config.toml pour le générateur local
    MODELE=$("$PY" -c "import tomllib; print(next(g['modele'] for g in tomllib.load(open('config.toml', 'rb'))['generateurs'] if g['fournisseur'] == 'ollama'))")
    # Le service peut mettre quelques secondes à démarrer après l'installation
    for _ in $(seq 15); do ollama list >/dev/null 2>&1 && break; sleep 1; done
    if ! ollama list >/dev/null 2>&1; then
      attention "Ollama ne répond pas : lancez « ollama serve » dans un autre terminal, puis « ollama pull $MODELE »."
    elif ollama show "$MODELE" >/dev/null 2>&1; then
      ok "Modèle $MODELE déjà téléchargé."
    else
      info "Téléchargement du modèle $MODELE (plusieurs Go, reprise possible)…"
      ollama pull "$MODELE"
      ok "Modèle $MODELE téléchargé."
    fi
  fi
else
  info "Ollama ignoré (ajouter --avec-ollama pour générer les textes IA en local, sans clé)."
fi

# ---------------------------------------------------------------------------------------------
etape "Tests"
if [ "$TESTS" = 1 ]; then
  info "Exécution des tests (environ une minute, aucun appel payant)…"
  JOURNAL=$(mktemp)
  if ! "$PY" -m pytest -q tests >"$JOURNAL" 2>&1; then
    tail -25 "$JOURNAL"; rm -f "$JOURNAL"
    erreur "Des tests échouent (détail ci-dessus ; pour tout voir : $PY -m pytest tests)."
  fi
  ok "Tests réussis : $(grep -E "[0-9]+ passed" "$JOURNAL" | tail -1 | sed 's/=//g; s/^ *//')"
  rm -f "$JOURNAL"
else
  info "Ignorés (option --sans-tests)."
fi

trap - ERR
[ -x lancer.sh ] || chmod +x lancer.sh
echo
echo "✓ Installation terminée."
echo "  Lancer le constructeur :       ./lancer.sh   puis ouvrir http://127.0.0.1:8501"
echo "  Ajouter une clé d'API :        écran « 3 · Fournisseurs IA » (quatre fournisseurs gratuits)"
echo "  Guide détaillé et dépannage :  MISE_EN_PLACE.md"
