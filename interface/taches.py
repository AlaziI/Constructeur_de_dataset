"""Tâches longues (extraction du corpus, génération) exécutées en arrière-plan.

Streamlit relance le script à chaque clic : une boucle de calcul dans le script serait interrompue.
On lance donc chaque tâche dans un fil d'exécution, enregistré dans un registre commun au serveur
(st.cache_resource) : la tâche continue si l'on change d'écran ou si l'on recharge la page, et l'interface
en affiche l'avancement toutes les secondes (st.fragment). Le travail fait est de toute façon enregistré au fil
de l'eau sur le disque (cache par fichier, generations.jsonl) : une tâche interrompue reprend où elle s'était arrêtée.
"""
import threading
import time
import traceback
from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

import streamlit as st


@dataclass
class Tache:
    nom: str
    arret: threading.Event = field(default_factory=threading.Event)
    fraction: float = 0.0
    message: str = "Démarrage…"
    journal: deque = field(default_factory=lambda: deque(maxlen=300))
    debut: float = field(default_factory=time.time)
    fin: float | None = None
    erreur: str | None = None
    resultat: Any = None
    fil: threading.Thread | None = None

    @property
    def active(self) -> bool:
        return self.fil is not None and self.fil.is_alive()

    def progression(self, fraction: float, message: str):
        if fraction:
            self.fraction = min(max(fraction, 0.0), 1.0)
        self.message = message
        self.journal.append(f"{time.strftime('%H:%M:%S')}  {message}")

    def duree(self) -> float:
        return (self.fin or time.time()) - self.debut

    def restant(self) -> float | None:
        """Estimation du temps restant (s) à partir de l'avancement."""
        if self.fraction <= 0.02 or not self.active:
            return None
        return self.duree() * (1 - self.fraction) / self.fraction


@st.cache_resource
def _registre() -> dict[str, Tache]:
    return {}


def obtenir(nom: str) -> Tache | None:
    return _registre().get(nom)


def lancer(nom: str, fonction: Callable[[Tache], Any]) -> Tache:
    """Lance `fonction(tache)` en arrière-plan, sauf si une tâche du même nom est déjà en cours."""
    ancienne = obtenir(nom)
    if ancienne and ancienne.active:
        return ancienne
    tache = Tache(nom)

    def executer():
        try:
            tache.resultat = fonction(tache)
            if not tache.arret.is_set():
                tache.fraction = 1.0
        except Exception as e:   # l'erreur est affichée dans l'interface, sans faire tomber le serveur
            tache.erreur = f"{type(e).__name__} : {e}"
            tache.journal.append(traceback.format_exc(limit=3))
        finally:
            tache.fin = time.time()

    tache.fil = threading.Thread(target=executer, name=nom, daemon=True)
    _registre()[nom] = tache
    tache.fil.start()
    return tache


def oublier(nom: str):
    t = obtenir(nom)
    if t and not t.active:
        _registre().pop(nom, None)


def duree_lisible(secondes: float | None) -> str:
    if secondes is None:
        return "n.d."
    secondes = int(secondes)
    if secondes < 60:
        return f"{secondes} s"
    if secondes < 3600:
        return f"{secondes // 60} min {secondes % 60:02d} s"
    return f"{secondes // 3600} h {secondes % 3600 // 60:02d} min"
