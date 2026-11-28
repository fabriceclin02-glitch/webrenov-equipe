"""L'abonnement : 30 jours gratuits à l'installation, puis 9,90 € ou 19,90 € par mois.

Le paiement n'est pas encore relié. Après les 30 jours, les envois s'arrêtent (le reste du logiciel continue). Le propriétaire du
logiciel ([formule] proprietaire = oui dans son config.ini privé) n'a pas de limite de durée et choisit sa formule.
"""
import datetime as dt, json
from .base import DATA, config

DUREE_ESSAI = 30
# clé : (nom affiché, envois par jour au plus, minutes minimum entre deux envois, prix affiché)
FORMULES = {"standard": ("10 envois par jour", 10, 20, "9,90 € par mois"),
            "illimite": ("Envois illimités", 400, 3, "19,90 € par mois")}     # 400 : sous le plafond que Gmail impose lui-même

def proprietaire(c=None):
    return (c or config()).get("formule", "proprietaire", fallback="").strip().lower() == "oui"

def active(c=None):
    k = (c or config()).get("formule", "niveau", fallback="standard")
    return k if k in FORMULES else "standard"

def jours_d_essai_restants(aujourdhui=None):
    """L'essai commence au premier lancement."""
    aujourdhui = aujourdhui or dt.date.today()
    f = DATA / "essai.json"
    try:
        debut = dt.date.fromisoformat(json.loads(f.read_text(encoding="utf-8"))["debut"])
    except (OSError, ValueError, KeyError):
        debut = aujourdhui
        f.write_text(json.dumps({"debut": debut.isoformat()}), encoding="utf-8")
    return max(0, DUREE_ESSAI - (aujourdhui - debut).days)

def ouvert(c=None, aujourdhui=None):
    return proprietaire(c) or jours_d_essai_restants(aujourdhui) > 0

def limites(c=None):
    """(envois par jour, minutes entre deux envois) : la formule, abaissée si l'utilisateur le souhaite ; 0 après l'essai."""
    c = c or config()
    _, plafond, ecart, _ = FORMULES[active(c)]
    def nombre(cle, defaut):
        try:
            return int(c.get("regles", cle, fallback="") or defaut)
        except ValueError:
            return defaut
    return (max(1, min(plafond, nombre("max_par_jour", plafond))) if ouvert(c) else 0), max(ecart, nombre("ecart_minutes", ecart))

def vue(c=None):
    c = c or config()
    jour, ecart = limites(c)
    return {"active": active(c), "proprietaire": proprietaire(c), "par_jour": jour, "ecart": ecart,
            "essai_restant": jours_d_essai_restants(), "duree_essai": DUREE_ESSAI,
            "liste": [{"cle": k, "nom": v[0], "prix": v[3]} for k, v in FORMULES.items()]}
