#!/usr/bin/env bash
# Lance l'interface du constructeur de dataset : http://localhost:8501 (Ctrl+C pour arrêter)
set -euo pipefail
cd "$(dirname "$0")"
PY="$PWD/.venv/bin/python"
[ -x "$PY" ] || { echo "✗ Environnement Python absent : voir « Installation » dans le README." >&2; exit 1; }
if ss -ltn "sport = :8501" | grep -q LISTEN; then
  pid=$(ss -ltnp "sport = :8501" 2>/dev/null | grep -o 'pid=[0-9]*' | head -1 | cut -d= -f2)
  echo "✗ Le port 8501 est déjà utilisé${pid:+ (processus $pid)} : l'interface tourne sans doute déjà dans un autre terminal." >&2
  echo "  Ouvrez http://127.0.0.1:8501, ou arrêtez l'ancienne instance (Ctrl+C dans son terminal${pid:+, ou : kill $pid}) puis relancez." >&2
  exit 1
fi
[ -f .env ] || echo "ℹ Pas de fichier .env : seuls Ollama (local) et le générateur fictif seront utilisables. Voir .env.example."
exec "$PY" -m streamlit run app.py
