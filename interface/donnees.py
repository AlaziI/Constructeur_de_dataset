"""Chargement des données du cache, mis en mémoire tant que les fichiers ne changent pas."""
from pathlib import Path

import streamlit as st

from constructeur import echantillon, pipeline
from constructeur.config import DOSSIER_CACHE


def _signature(*noms) -> tuple:
    return tuple((DOSSIER_CACHE / n).stat().st_mtime_ns if (DOSSIER_CACHE / n).exists() else 0 for n in noms)


@st.cache_data(show_spinner=False, max_entries=2)
def _charger(signature: tuple):
    segments, rapports, valides, toutes = pipeline.charger_cache(DOSSIER_CACHE)
    return segments, rapports, valides, toutes


def cache():
    """(segments, rapports, versions IA valides par pair_id, toutes les tentatives)."""
    return _charger(_signature("segments.jsonl", "rapport_ingestion.jsonl", "generations.jsonl"))


@st.cache_data(show_spinner=False, max_entries=2)
def _echantillon(signature: tuple):
    return echantillon.lire(DOSSIER_CACHE)


def echantillon_courant() -> list[dict]:
    return _echantillon(_signature(echantillon.NOM))


def vider():
    _charger.clear()
    _echantillon.clear()


def dossier_par_defaut(cfg: dict) -> Path:
    from constructeur.config import DOSSIER_ENTREE
    return Path(cfg.get("dossier_source") or DOSSIER_ENTREE)
