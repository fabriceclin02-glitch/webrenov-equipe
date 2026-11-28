"""Le « cerveau » de Clipia : un modèle gratuit choisi par l'utilisateur.

  - sur son ordinateur avec Ollama (fonctionne sans Internet une fois le modèle téléchargé) ;
  - ou un service en ligne compatible OpenAI, avec SA clé (rangée dans le coffre, envoyée à ce seul service) ;
  - ou aucun : Clipia et les agents comprennent alors les ordres courants.
Rien de payant n'est activé par le logiciel.
"""
import json, threading
import requests
from . import coffre
from .base import config

OLLAMA = "http://localhost:11434"
# modèles gratuits proposés : (nom Ollama, taille à télécharger, pour quel ordinateur)
MODELES = [("qwen2.5:0.5b", "0,4 Go", "très petit ordinateur, réponses simples"), ("qwen2.5:1.5b", "1 Go", "petit ordinateur (conseillé avec 6 à 8 Go de mémoire)"),
           ("llama3.2:1b", "1,3 Go", "petit ordinateur"), ("qwen2.5:3b", "1,9 Go", "8 Go de mémoire ou plus, meilleur français"),
           ("llama3.2:3b", "2 Go", "8 Go de mémoire ou plus")]
EN_LIGNE = {"adresse": "https://api.groq.com/openai/v1", "modele": "llama-3.1-8b-instant"}
_telechargement = {"modele": "", "etat": "", "pourcent": 0}

def _adresses():
    """(adresse, modèle, clé) à essayer. La clé n'accompagne que l'adresse pour laquelle elle a été saisie."""
    c = config()
    a = c.get("ia", "adresse", fallback="").strip().rstrip("/")
    m = c.get("ia", "modele", fallback="").strip()
    if c.get("ia", "mode", fallback="auto") == "aucun":
        return []
    secret = coffre.lire().get("ia") or {}
    out = []
    if a:
        out.append((a, m, secret.get("cle", "") if secret.get("adresse") == a else ""))
    if not a.startswith(OLLAMA) and c.get("ia", "mode", fallback="auto") != "enligne":
        out.append((OLLAMA + "/v1", "", ""))
    return out

def _entetes(cle):
    return {"Authorization": "Bearer " + cle} if cle else {}

def disponible():
    for a, m, cle in _adresses():
        try:
            r = requests.get(a + "/models", headers=_entetes(cle), timeout=4)
            if r.ok:
                ids = [x.get("id") for x in r.json().get("data", [])]
                if m in ids or (not ids and m):
                    return a, m, cle
                if ids:
                    return a, ids[0], cle
        except (requests.RequestException, ValueError):
            pass
    return None

def demander(systeme, messages, max_tokens=300, delai=180):
    """La réponse du modèle, ou None si aucun modèle n'est disponible."""
    d = disponible()
    if not d:
        return None
    a, m, cle = d
    try:
        r = requests.post(a + "/chat/completions", headers=_entetes(cle), timeout=delai, json={
            "model": m, "max_tokens": max_tokens, "temperature": 0.4,
            "messages": [{"role": "system", "content": systeme}] + messages})
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"].strip() or None
    except (requests.RequestException, KeyError, IndexError, ValueError):
        return None

# ─── Le choix fait à l'installation ──────────────────────────────────────────

def modeles_installes():
    try:
        return [m["name"] for m in requests.get(OLLAMA + "/api/tags", timeout=4).json().get("models", [])]
    except (requests.RequestException, ValueError, KeyError):
        return None                                  # Ollama absent ou arrêté

def vue():
    c = config(); installes = modeles_installes(); d = disponible()
    return {"mode": c.get("ia", "mode", fallback="auto"), "adresse": c.get("ia", "adresse", fallback=""), "modele": c.get("ia", "modele", fallback=""),
            "ollama": installes is not None, "installes": installes or [], "proposes": [{"nom": n, "taille": t, "usage": u} for n, t, u in MODELES],
            "en_ligne": EN_LIGNE, "cle_enregistree": bool(coffre.lire().get("ia")), "actif": {"modele": d[1], "local": d[0].startswith(OLLAMA)} if d else None,
            "telechargement": dict(_telechargement)}

def telecharger(nom):
    """Demande à Ollama de télécharger un des modèles proposés (déclenché par un clic de l'utilisateur)."""
    if nom not in [m[0] for m in MODELES]:
        raise ValueError("modèle non proposé")
    if modeles_installes() is None:
        raise ValueError("installez d'abord Ollama (gratuit, ollama.com), puis revenez ici")
    if _telechargement["etat"] == "en cours":
        raise ValueError("un téléchargement est déjà en cours")
    _telechargement.update(modele=nom, etat="en cours", pourcent=0)

    def travail():
        try:
            with requests.post(OLLAMA + "/api/pull", json={"model": nom, "stream": True}, stream=True, timeout=3600) as r:
                r.raise_for_status()
                for ligne in r.iter_lines():
                    j = json.loads(ligne or b"{}")
                    if j.get("error"):
                        raise ValueError(j["error"])
                    if j.get("total"):
                        _telechargement["pourcent"] = int(100 * j.get("completed", 0) / j["total"])
            _telechargement.update(etat="terminé", pourcent=100)
        except (requests.RequestException, ValueError) as e:
            _telechargement.update(etat="échec : " + str(e)[:150])
    threading.Thread(target=travail, daemon=True).start()

def tester():
    rep = demander("Tu es Clipia. Réponds en français, en une phrase courte.", [{"role": "user", "content": "Dis bonjour et dis que tu es prête."}], 60, 240)
    return {"ok": bool(rep), "message": rep or "aucun modèle n'a répondu : vérifiez qu'Ollama est lancé et qu'un modèle est installé, ou votre clé"}
