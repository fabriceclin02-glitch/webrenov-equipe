"""Le coffre : mot de passe Gmail et clés de paiement, sur cet ordinateur seulement.
Chiffrés par Windows (DPAPI, lié à votre session) ; sur macOS et Linux, fichier lisible par vous seul (droits 600)."""
import base64, json, os, sys
from pathlib import Path


def _dpapi(octets, chiffrer):
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    tampon = ctypes.create_string_buffer(octets, len(octets))
    entree, sortie = Blob(len(octets), tampon), Blob()
    f = ctypes.windll.crypt32.CryptProtectData if chiffrer else ctypes.windll.crypt32.CryptUnprotectData
    if not f(ctypes.byref(entree), None, None, None, None, 0, ctypes.byref(sortie)):
        raise OSError("chiffrement Windows impossible")
    try:
        return ctypes.string_at(sortie.p, sortie.n)
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.p)


def fichier() -> Path:
    from .base import DATA
    return DATA / "connexions.json"


def lire() -> dict:
    f = fichier()
    if not f.exists():
        return {}
    brut = f.read_text(encoding="utf-8")
    try:
        if brut.startswith("dpapi:"):
            brut = _dpapi(base64.b64decode(brut[6:]), False).decode()
        return json.loads(brut)
    except (OSError, ValueError):
        return {}


def ecrire(d: dict):
    brut = json.dumps(d)
    if sys.platform == "win32":
        brut = "dpapi:" + base64.b64encode(_dpapi(brut.encode(), True)).decode()
    with open(os.open(fichier(), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        f.write(brut)


def garder(nom: str, valeur: dict):
    d = lire(); d[nom] = valeur; ecrire(d)


def oublier(nom: str):
    d = lire(); d.pop(nom, None); ecrire(d)
