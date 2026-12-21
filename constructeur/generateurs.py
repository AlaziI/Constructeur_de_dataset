"""Connexion aux modèles génératifs (voir fournisseurs.py pour le catalogue).

- Claude : SDK officiel `anthropic`.
- Tous les autres (Gemini, Groq, OpenRouter, Mistral, Hugging Face, OpenAI, Ollama en local…) : SDK `openai`,
  car ils exposent la même interface « Chat Completions » ; seule l'adresse change.
- « fictif » : générateur hors ligne pour tester le pipeline sans clé ni coût. Ses textes ne sont PAS des
  textes d'IA : l'export les refuse par défaut.

Les offres gratuites imposent des quotas : chaque générateur espace ses requêtes (`rpm`), réessaie après
une erreur 429 en respectant le délai demandé, et lève `QuotaEpuise` quand le quota du jour est consommé,
pour que le pipeline arrête ce générateur sans marquer d'échec les segments restants.

Chaque appel renvoie le texte ET le modèle qui l'a réellement produit (enregistré dans `generator_model`).
"""
import os
import random
import re
import threading
import time
from dataclasses import dataclass

from .fournisseurs import CATALOGUE, cle as cle_fournisseur, message_erreur


class ErreurGeneration(Exception):
    pass


class Refus(ErreurGeneration):
    """Le modèle a refusé de répondre (filtre de sécurité)."""


class QuotaEpuise(ErreurGeneration):
    """Quota journalier ou crédit épuisé : le générateur s'arrête, les segments restants seront repris plus tard."""


@dataclass
class Reponse:
    texte: str
    modele: str


class Limiteur:
    """Espace les requêtes d'un générateur pour rester sous `rpm` requêtes par minute (sûr entre fils)."""

    def __init__(self, rpm: int):
        self.intervalle = 60 / rpm if rpm else 0
        self.prochain = 0.0
        self.verrou = threading.Lock()

    def attendre(self):
        if not self.intervalle:
            return
        with self.verrou:
            maintenant = time.monotonic()
            attente = self.prochain - maintenant
            self.prochain = max(maintenant, self.prochain) + self.intervalle
        if attente > 0:
            time.sleep(attente)


QUOTA_JOUR = re.compile(r"per.?day|daily|RPD|quota exceeded|insufficient|credit|billing|exhausted", re.I)


class Generateur:
    def __init__(self, nom: str, fournisseur: str, modele: str, rpm: int = 0):
        self.nom, self.fournisseur, self.modele = nom, fournisseur, modele
        self.limiteur = Limiteur(rpm)

    @property
    def etiquette(self) -> str:
        return f"{self.fournisseur}:{self.modele}"

    def generer(self, systeme: str, consigne: str) -> Reponse:
        raise NotImplementedError

    def _avec_quota(self, appel, essais: int = 6):
        """Appel avec respect du débit, nouvel essai après une erreur 429 et détection du quota journalier."""
        for k in range(essais):
            self.limiteur.attendre()
            try:
                return appel()
            except Exception as e:
                nom, texte = type(e).__name__, str(e)
                statut = getattr(e, "status_code", None)
                if statut == 402 or (("RateLimit" in nom or statut == 429) and QUOTA_JOUR.search(texte)):
                    raise QuotaEpuise(f"Quota épuisé chez {self.nom} : {message_erreur(e)}") from e
                if ("RateLimit" in nom or statut == 429) and k < essais - 1:
                    entetes = getattr(getattr(e, "response", None), "headers", {}) or {}
                    try:
                        delai = float(entetes.get("retry-after", 0))
                    except ValueError:
                        delai = 0
                    time.sleep(max(delai, min(2 ** k * 5, 120)))   # 5 s, 10 s, 20 s… au plus 2 min
                    continue
                raise


class GenerateurClaude(Generateur):
    def __init__(self, nom, modele, variable_cle="ANTHROPIC_API_KEY", effort="medium", repli=True, rpm=50):
        super().__init__(nom, "anthropic", modele, rpm)
        import anthropic

        cle = os.environ.get(variable_cle)
        # Sans clé dans l'environnement, le SDK cherche d'autres identifiants (profil `ant auth login`…)
        self.client = anthropic.Anthropic(api_key=cle, max_retries=3) if cle else anthropic.Anthropic(max_retries=3)
        self.effort, self.repli = effort, repli

    def generer(self, systeme, consigne):
        options = dict(
            model=self.modele,
            max_tokens=16000,   # la réflexion du modèle compte dans ce plafond : on laisse de la marge
            system=systeme,
            messages=[{"role": "user", "content": consigne}],
            output_config={"effort": self.effort},
        )
        if self.repli:
            # Repli côté serveur : si le modèle refuse, l'API relance la requête sur un autre modèle
            appel = lambda: self.client.beta.messages.create(  # noqa: E731
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **options)
        else:
            appel = lambda: self.client.messages.create(**options)  # noqa: E731
        reponse = self._avec_quota(appel)
        if reponse.stop_reason == "refusal":
            categorie = getattr(reponse.stop_details, "category", None) if reponse.stop_details else None
            raise Refus(f"Refus du modèle (catégorie : {categorie})")
        texte = "".join(b.text for b in reponse.content if b.type == "text")
        if reponse.stop_reason == "max_tokens":
            raise ErreurGeneration("Réponse tronquée (max_tokens atteint)")
        return Reponse(texte, f"anthropic:{reponse.model}")


class GenerateurCompatibleOpenAI(Generateur):
    def __init__(self, nom, fournisseur, modele, variable_cle=None, url_base=None, temperature=0.8, rpm=0):
        super().__init__(nom, fournisseur, modele, rpm)
        from openai import OpenAI

        f = CATALOGUE.get(fournisseur)
        cle = os.environ.get(variable_cle) if variable_cle else (cle_fournisseur(f) if f else None)
        if fournisseur == "ollama":
            cle = cle or "ollama"
        if not cle:
            raise ErreurGeneration(f"Clé API absente : renseignez {variable_cle or (f and f.variable_cle)} "
                                   "(écran « Fournisseurs IA » ou fichier .env)")
        self.client = OpenAI(api_key=cle, base_url=url_base or (f.url_base if f else None), max_retries=2,
                             # Un modèle local sur processeur peut mettre plusieurs minutes par texte
                             timeout=1200 if fournisseur == "ollama" else 180)
        self.temperature = temperature

    def generer(self, systeme, consigne):
        reponse = self._avec_quota(lambda: self.client.chat.completions.create(
            model=self.modele,
            messages=[{"role": "system", "content": systeme}, {"role": "user", "content": consigne}],
            temperature=self.temperature,
        ))
        if not reponse.choices:
            raise ErreurGeneration("Réponse vide du fournisseur")
        choix = reponse.choices[0]
        if choix.finish_reason == "content_filter":
            raise Refus("Réponse bloquée par le filtre du fournisseur")
        if choix.finish_reason == "length":
            raise ErreurGeneration("Réponse tronquée (longueur maximale atteinte)")
        return Reponse(choix.message.content or "", f"{self.fournisseur}:{reponse.model or self.modele}")


class GenerateurFictif(Generateur):
    """Remélange les phrases de l'extrait : permet de tester tout le pipeline sans API. Jamais pour un vrai dataset."""

    def __init__(self, nom="Fictif (test)"):
        super().__init__(nom, "fictif", "test")

    def generer(self, systeme, consigne):
        extrait = consigne.split("Extrait :\n", 1)[-1]
        phrases = re.split(r"(?<=[.!?])\s+", extrait)
        random.Random(len(extrait)).shuffle(phrases)
        return Reponse(" ".join(phrases), "fictif:test")


def creer(definition: dict) -> Generateur:
    f = definition["fournisseur"]
    meta = CATALOGUE.get(f)
    rpm = definition.get("rpm", meta.rpm if meta else 0)
    if f == "anthropic":
        return GenerateurClaude(definition["nom"], definition["modele"], definition.get("variable_cle", "ANTHROPIC_API_KEY"),
                                definition.get("effort", "medium"), definition.get("repli", True), rpm)
    if f == "fictif":
        return GenerateurFictif()
    if meta or f == "compatible_openai":
        return GenerateurCompatibleOpenAI(definition["nom"], f, definition["modele"], definition.get("variable_cle"),
                                          definition.get("url_base"), definition.get("temperature", 0.8), rpm)
    raise ValueError(f"Fournisseur inconnu : {f}")


def cle_presente(definition: dict) -> bool:
    f = definition["fournisseur"]
    if f in {"ollama", "fictif"}:
        return True
    variable = definition.get("variable_cle") or (CATALOGUE[f].variable_cle if f in CATALOGUE else "")
    return bool(os.environ.get(variable or ""))
