"""Catalogue des fournisseurs de modèles de langage utilisables pour générer la classe IA.

Les offres gratuites changent souvent (modèles retirés, quotas révisés) : les identifiants de modèles indiqués ici
ne sont que des suggestions. L'interface interroge chaque fournisseur (`lister_modeles`) pour proposer les modèles
réellement disponibles avec la clé de l'utilisateur, et `tester` vérifie la clé par un appel minimal.

Tous les fournisseurs sauf Claude exposent l'interface « Chat Completions » d'OpenAI : un seul client suffit,
seule l'adresse change. Claude passe par le SDK officiel `anthropic`.
"""
import os
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class Fournisseur:
    id: str
    nom: str
    offre: str            # gratuit | essai | payant | local
    url_base: str | None  # None : SDK propre (Claude) ou adresse par défaut du SDK (OpenAI)
    variable_cle: str | None
    modele_suggere: str
    rpm: int              # requêtes par minute à ne pas dépasser (quota gratuit prudent ; 0 = pas de limite)
    obtenir_cle: str      # page où créer une clé
    quotas: str           # résumé des quotas, à vérifier sur la console du fournisseur
    donnees: str          # ce que le fournisseur peut faire des textes envoyés
    filtre_modeles: str = ""   # sous-chaîne attendue dans les identifiants proposés (ex. « :free »)


CATALOGUE: dict[str, Fournisseur] = {f.id: f for f in [
    Fournisseur(
        "gemini", "Google Gemini", "gratuit", "https://generativelanguage.googleapis.com/v1beta/openai/",
        "GEMINI_API_KEY", "gemini-2.5-flash", 10, "https://aistudio.google.com/apikey",
        "Niveau gratuit sans carte bancaire ; quotas par modèle et par jour, visibles dans Google AI Studio.",
        "Niveau gratuit : Google peut utiliser les contenus envoyés pour améliorer ses services."),
    Fournisseur(
        "groq", "Groq", "gratuit", "https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b", 30,
        "https://console.groq.com/keys",
        "Gratuit sans carte : environ 30 requêtes/min et 1 000/jour par modèle (page « Limits » de la console). "
        "Certains modèles Llama ont été retirés en 2026 : choisissez dans la liste.",
        "Consultez la politique de confidentialité de Groq avant d'envoyer des documents."),
    Fournisseur(
        "openrouter", "OpenRouter (modèles « :free »)", "gratuit", "https://openrouter.ai/api/v1", "OPENROUTER_API_KEY",
        "openai/gpt-oss-120b:free", 20, "https://openrouter.ai/keys",
        "Modèles suffixés « :free » : 20 requêtes/min, 50/jour (1 000/jour après un achat unique de 10 $ de crédit).",
        "Passerelle vers de nombreux hébergeurs : certains modèles gratuits conservent les requêtes "
        "(voir les réglages de confidentialité du compte).", ":free"),
    Fournisseur(
        "mistral", "Mistral AI (La Plateforme)", "gratuit", "https://api.mistral.ai/v1", "MISTRAL_API_KEY",
        "mistral-small-latest", 50, "https://console.mistral.ai/api-keys",
        "Mode gratuit par défaut (vérification du téléphone) ; environ 1 requête/s.",
        "Mode gratuit : les requêtes peuvent servir à l'entraînement, ce qui est désactivable dans la console "
        "(Admin > Privacy)."),
    Fournisseur(
        "huggingface", "Hugging Face (Inference Providers)", "essai", "https://router.huggingface.co/v1", "HF_TOKEN",
        "openai/gpt-oss-120b", 30, "https://huggingface.co/settings/tokens",
        "Petit crédit mensuel offert, puis paiement à l'usage ; requêtes routées vers des hébergeurs partenaires.",
        "Dépend de l'hébergeur choisi par le routeur."),
    Fournisseur(
        "ollama", "Ollama (local, sur ce PC)", "local", "http://localhost:11434/v1", None, "llama3.2:3b", 0,
        "https://ollama.com/download",
        "Illimité et gratuit, mais lent sur processeur (plusieurs minutes par texte).",
        "Rien ne quitte l'ordinateur : solution recommandée pour des documents confidentiels."),
    Fournisseur(
        "anthropic", "Claude (Anthropic)", "payant", None, "ANTHROPIC_API_KEY", "claude-haiku-5-5", 50,
        "https://console.anthropic.com/settings/keys",
        "Paiement à l'usage ; Haiku est le moins coûteux, Opus le plus capable.",
        "Selon les conditions d'Anthropic, les données de l'API ne servent pas à l'entraînement par défaut."),
    Fournisseur(
        "openai", "OpenAI", "payant", None, "OPENAI_API_KEY", "gpt-4o-mini", 60, "https://platform.openai.com/api-keys",
        "Paiement à l'usage.", "Selon les conditions d'OpenAI, les données de l'API ne servent pas à l'entraînement par défaut."),
]}

# Anciennes définitions de config.toml (« compatible_openai » avec url_base explicite) : toujours acceptées
ALIAS = {"compatible_openai": None}
OFFRES = {"gratuit": "Gratuit", "essai": "Crédit d'essai", "payant": "Payant", "local": "Local"}


def fournisseur(id_: str) -> Fournisseur | None:
    return CATALOGUE.get(id_)


def cle(f: Fournisseur) -> str | None:
    if f.id == "ollama":
        return "ollama"   # Ollama n'exige pas de clé, mais le SDK en attend une
    return os.environ.get(f.variable_cle or "") or None


def _client_openai(f: Fournisseur, timeout: float = 30):
    from openai import OpenAI
    return OpenAI(api_key=cle(f), base_url=f.url_base, max_retries=1, timeout=timeout)


def lister_modeles(f: Fournisseur) -> list[str]:
    """Modèles disponibles avec la clé de l'utilisateur (triés ; filtrés pour OpenRouter sur « :free »)."""
    if f.id == "anthropic":
        import anthropic
        return sorted(m.id for m in anthropic.Anthropic(api_key=cle(f), max_retries=1).models.list(limit=100))
    ids = sorted({m.id for m in _client_openai(f).models.list()})
    if f.filtre_modeles:
        ids = [i for i in ids if f.filtre_modeles in i] or ids
    if f.id == "gemini":   # l'adresse compatible renvoie « models/gemini-… »
        ids = [i.removeprefix("models/") for i in ids if "gemini" in i and "embedding" not in i]
    return ids


def tester(f: Fournisseur, modele: str) -> tuple[bool, str]:
    """Appel minimal pour vérifier la clé et le modèle. Renvoie (succès, message lisible)."""
    t0 = time.perf_counter()
    try:
        if f.id == "anthropic":
            import anthropic
            r = anthropic.Anthropic(api_key=cle(f), max_retries=0).messages.create(
                model=modele, max_tokens=16, messages=[{"role": "user", "content": "Réponds seulement : OK"}])
            texte = "".join(b.text for b in r.content if b.type == "text")
        else:
            r = _client_openai(f, timeout=120 if f.id == "ollama" else 30).chat.completions.create(
                model=modele, max_tokens=16, messages=[{"role": "user", "content": "Réponds seulement : OK"}])
            texte = r.choices[0].message.content or ""
        return True, f"Réponse en {time.perf_counter() - t0:.1f} s : « {texte.strip()[:40]} »"
    except Exception as e:   # message d'erreur du fournisseur, rendu lisible
        return False, message_erreur(e)


def message_erreur(e: Exception) -> str:
    nom, texte = type(e).__name__, str(e)
    if "Authentication" in nom or "401" in texte:
        return "Clé refusée (401) : vérifiez-la ou créez-en une nouvelle."
    if "NotFound" in nom or "404" in texte:
        return "Modèle introuvable (404) : choisissez un modèle dans la liste du fournisseur."
    if "RateLimit" in nom or "429" in texte:
        return "Quota atteint (429) : attendez quelques minutes, ou le lendemain pour un quota journalier."
    if "PermissionDenied" in nom or "403" in texte:
        return "Accès refusé (403) : ce modèle n'est pas ouvert à votre compte ou à votre pays."
    if "Connection" in nom:
        return "Service injoignable : vérifiez la connexion Internet (ou qu'Ollama est lancé)."
    return f"{nom} : {texte[:200]}"
