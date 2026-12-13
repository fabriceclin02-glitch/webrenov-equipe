"""Le pont entre les applications : Clipia X10, le tableau de bord des applications et WebRénov Équipe.

Une autre application ouverte sur CE même ordinateur peut, avec le jeton de liaison, lire l'état de l'équipe,
écrire à un agent, créer un projet ou un agent. Le jeton est créé ici (Réglages), gardé au coffre et comparé
en temps constant. Aucune action ne touche au PC (souris, clavier) par le pont : celles-là restent dans le tableau de bord."""
import hmac, re, secrets
from . import coffre

ORIGINES = ("https://fabriceclin02-glitch.github.io",)
LOCALES = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d{1,5})?$")


def lire() -> dict:
    return dict(coffre.lire().get("pont") or {})


def creer_jeton() -> str:
    """Un nouveau jeton remplace l'ancien : les applications reliées avec l'ancien sont déconnectées."""
    j = "wr_" + secrets.token_urlsafe(24)
    coffre.garder("pont", {"jeton": j})
    return j


def couper():
    coffre.oublier("pont")


def vue() -> dict:
    j = lire().get("jeton", "")
    return {"actif": bool(j), "debut": j[:7] + "…" if j else "", "origines": list(ORIGINES) + ["http://localhost"]}


def jeton_ok(entete: str) -> bool:
    j = lire().get("jeton", "")
    m = re.fullmatch(r"Bearer\s+(\S+)", (entete or "").strip())
    return bool(j and m and hmac.compare_digest(m.group(1).encode(), j.encode()))


def origine_ok(o: str) -> bool:
    return bool(o) and (o in ORIGINES or bool(LOCALES.match(o)))
