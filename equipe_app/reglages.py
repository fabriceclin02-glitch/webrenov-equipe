"""Réglages saisis par l'utilisateur au premier lancement, rangés sur SA machine et nulle part ailleurs.

Secrets (mot de passe de messagerie, jeton de publication) : chiffrés par Windows (DPAPI, lié à la session) ;
sur macOS et Linux, gardés dans un fichier lisible par le seul utilisateur (droits 600), sans chiffrement.
"""
import base64, json, os, sys, threading

SECRETS = ("mail_mdp", "github_jeton")
DEFAUTS = {
    "nom_agence": "", "signature": "", "telephone": "", "ville_agence": "",
    "prix_creation": "", "prix_mensuel": "", "lien_paiement": "",
    "mail_adresse": "", "mail_mdp": "",
    "smtp_hote": "smtp.gmail.com", "smtp_port": 465, "imap_hote": "imap.gmail.com", "imap_port": 993,
    "publication": "github", "github_depot": "", "github_jeton": "", "dossier_site": "", "adresse_site": "",
    "par_jour": 10, "plafond_messages": 40, "heure_debut": 8, "heure_fin": 20,
    "relances_max": 3, "relances_ecart_jours": 3, "pause_minutes": 10,
    "mode_reel": False, "reponses_auto": False, "equipe_active": False,
    "acces_telephone": False, "code_telephone": "",
}
BORNES = {"par_jour": (1, 30), "plafond_messages": (1, 140), "heure_debut": (0, 23), "heure_fin": (1, 24),
          "relances_max": (0, 8), "relances_ecart_jours": (1, 30), "pause_minutes": (5, 240),
          "smtp_port": (1, 65535), "imap_port": (1, 65535)}
_verrou = threading.RLock()


def dossier_donnees() -> str:
    d = os.environ.get("WEBRENOV_DONNEES")
    if not d:
        if sys.platform == "win32":
            d = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "WebRenovEquipe")
        elif sys.platform == "darwin":
            d = os.path.expanduser("~/Library/Application Support/WebRenovEquipe")
        else:
            d = os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "webrenov-equipe")
    os.makedirs(d, mode=0o700, exist_ok=True)
    return d


def _dpapi(donnees: bytes, chiffrer: bool) -> bytes:
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("n", wintypes.DWORD), ("p", ctypes.POINTER(ctypes.c_char))]
    tampon = ctypes.create_string_buffer(donnees, len(donnees))
    entree, sortie = Blob(len(donnees), tampon), Blob()
    fonction = ctypes.windll.crypt32.CryptProtectData if chiffrer else ctypes.windll.crypt32.CryptUnprotectData
    if not fonction(ctypes.byref(entree), None, None, None, None, 0, ctypes.byref(sortie)):
        raise OSError("chiffrement Windows impossible")
    try:
        return ctypes.string_at(sortie.p, sortie.n)
    finally:
        ctypes.windll.kernel32.LocalFree(sortie.p)


def _proteger(valeur: str) -> str:
    if valeur and sys.platform == "win32":
        return "dpapi:" + base64.b64encode(_dpapi(valeur.encode("utf-8"), True)).decode()
    return valeur


def _reveler(valeur: str) -> str:
    if valeur.startswith("dpapi:"):
        try:
            return _dpapi(base64.b64decode(valeur[6:]), False).decode("utf-8")
        except OSError:
            return ""
    return valeur


def _chemin() -> str:
    return os.path.join(dossier_donnees(), "reglages.json")


def lire() -> dict:
    with _verrou:
        r = dict(DEFAUTS)
        try:
            with open(_chemin(), encoding="utf-8") as f:
                r.update(json.load(f))
        except (OSError, ValueError):
            pass
        for k in SECRETS:
            r[k] = _reveler(r.get(k) or "")
        return r


def ecrire(changements: dict) -> dict:
    """N'accepte que les réglages connus. Un secret laissé vide garde sa valeur précédente."""
    with _verrou:
        r = lire()
        for k, v in changements.items():
            if k not in DEFAUTS or (k in SECRETS and not v):
                continue
            defaut = DEFAUTS[k]
            if isinstance(defaut, bool):
                v = bool(v)
            elif isinstance(defaut, int):
                try:
                    v = int(v)
                except (TypeError, ValueError):
                    v = defaut
                mini, maxi = BORNES.get(k, (v, v))
                v = max(mini, min(maxi, v))
            else:
                v = str(v).replace("\r", "").replace("\n", " ").strip()
            r[k] = v
        disque = {k: (_proteger(v) if k in SECRETS else v) for k, v in r.items()}
        provisoire = _chemin() + ".tmp"
        with open(os.open(provisoire, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump(disque, f, ensure_ascii=False, indent=1)
        os.replace(provisoire, _chemin())
        return r


def publics() -> dict:
    """Les réglages tels qu'on peut les montrer à l'écran : jamais la valeur d'un secret."""
    r = lire()
    for k in SECRETS:
        r[k + "_present"] = bool(r.pop(k))
    return r


def manques(r: dict = None) -> list:
    """Ce qu'il reste à remplir avant que l'équipe puisse travailler."""
    r = r or lire()
    besoin = [("nom_agence", "le nom de votre agence"), ("signature", "votre nom (signature)"), ("telephone", "votre téléphone"),
              ("mail_adresse", "votre adresse email"), ("mail_mdp", "le mot de passe d'application de votre messagerie")]
    if r["publication"] == "github":
        besoin += [("github_depot", "le dépôt GitHub des maquettes"), ("github_jeton", "le jeton GitHub")]
    else:
        besoin += [("dossier_site", "le dossier de votre site"), ("adresse_site", "l'adresse publique de ce dossier")]
    return [libelle for k, libelle in besoin if not r.get(k)]
