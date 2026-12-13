"""La machine de chaque agent : l'adresse https de son poste (machine virtuelle : Codespaces, AWS, autre serveur).

Le tableau de bord affiche cette adresse dans le petit écran de l'agent et l'ouvre en grand au clic. L'adresse peut contenir
un jeton de vue (…/view?t=…) : elle est gardée au coffre et ne sort que vers la page du tableau de bord, sur cet ordinateur."""
import re
from . import coffre


def lire() -> dict:
    return dict(coffre.lire().get("postes") or {})


def definir(agent: str, adresse: str):
    agent = str(agent or "").strip()[:40]
    if not re.fullmatch(r"[a-z0-9_-]+", agent):
        raise ValueError("agent inconnu")
    adresse = str(adresse or "").strip()[:500]
    P = lire()
    if not adresse:
        P.pop(agent, None)
    else:
        if not re.fullmatch(r"https://[^\s\"'<>]+", adresse):
            raise ValueError("adresse attendue : https://… (la vue du poste de l'agent)")
        P[agent] = adresse
    coffre.garder("postes", P)


def vue() -> dict:
    """Pour le tableau de bord : la machine de chaque agent, et celle des agents AWS si elle est reliée."""
    aws = coffre.lire().get("aws") or {}
    return {"postes": lire(), "aws": (aws.get("adresse", "") + "/agents") if aws.get("adresse") else ""}
