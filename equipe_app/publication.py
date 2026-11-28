"""Mise en ligne des maquettes chez l'utilisateur : son dépôt GitHub Pages, ou un dossier synchronisé avec son hébergeur."""
import base64, hashlib, json, os, re, unicodedata, urllib.error, urllib.parse, urllib.request

from .courrier import contexte_ssl


def slug(texte: str) -> str:
    t = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:30].strip("-") or "site"


def adresse_maquette(p: dict) -> str:
    return slug(p["nom"]) + "-" + hashlib.sha1(f"{p['nom']}|{p.get('ville')}".encode("utf-8")).hexdigest()[:8]


def _github(r: dict, methode: str, chemin: str, corps: dict = None):
    req = urllib.request.Request("https://api.github.com" + chemin, method=methode,
                                 data=json.dumps(corps).encode() if corps else None,
                                 headers={"Authorization": "Bearer " + r["github_jeton"], "Accept": "application/vnd.github+json",
                                          "User-Agent": "WebRenovEquipe/1.0", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60, context=contexte_ssl()) as rep:
        return json.load(rep)


def _envoyer_github(r: dict, chemin: str, contenu: str):
    depot = r["github_depot"].strip().removeprefix("https://github.com/").strip("/").removesuffix(".git")
    if not re.fullmatch(r"[\w.\-]+/[\w.\-]+", depot):
        raise ValueError("dépôt GitHub attendu sous la forme compte/depot")
    url = f"/repos/{depot}/contents/{urllib.parse.quote(chemin)}"
    corps = {"message": "Maquette " + chemin, "content": base64.b64encode(contenu.encode("utf-8")).decode()}
    try:
        corps["sha"] = _github(r, "GET", url)["sha"]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    _github(r, "PUT", url, corps)


def _base_publique(r: dict) -> str:
    if r.get("adresse_site"):
        return r["adresse_site"].rstrip("/")
    compte, depot = r["github_depot"].strip().removeprefix("https://github.com/").strip("/").removesuffix(".git").split("/")[:2]
    return f"https://{compte.lower()}.github.io" + ("" if depot.lower() == f"{compte.lower()}.github.io" else "/" + depot)


def publier(p: dict, page: str, r: dict) -> str:
    """Met la page en ligne et renvoie son adresse publique."""
    nom = adresse_maquette(p)
    robots = "User-agent: *\nDisallow: /\n"
    if r["publication"] == "github":
        _envoyer_github(r, f"m/{nom}/index.html", page)
    else:
        cible = os.path.join(r["dossier_site"], "m", nom)
        os.makedirs(cible, exist_ok=True)
        with open(os.path.join(cible, "index.html"), "w", encoding="utf-8") as f:
            f.write(page)
        with open(os.path.join(r["dossier_site"], "m", "robots.txt"), "w", encoding="utf-8") as f:
            f.write(robots)
    return f"{_base_publique(r)}/m/{nom}/"


def lire_page(url: str) -> tuple:
    """(état, contenu) : 'ok', 'absent' ou 'erreur'."""
    if not url.startswith(("https://", "http://")):
        return "absent", ""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "WebRenovEquipe/1.0"})
        with urllib.request.urlopen(req, timeout=25, context=contexte_ssl()) as rep:
            return "ok", rep.read(3_000_000).decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as e:
        return ("absent" if e.code == 404 else "erreur"), ""
    except Exception:
        return "erreur", ""


def tester(r: dict) -> str:
    try:
        if r["publication"] == "github":
            depot = r["github_depot"].strip().removeprefix("https://github.com/").strip("/").removesuffix(".git")
            d = _github(r, "GET", f"/repos/{depot}")
            if not d.get("permissions", {}).get("push"):
                return "Le jeton n'a pas le droit d'écrire dans ce dépôt."
            if not d.get("has_pages"):
                return "Le dépôt est accessible, mais GitHub Pages n'y est pas activé (Settings → Pages)."
        else:
            if not os.path.isdir(r["dossier_site"]):
                return "Ce dossier n'existe pas."
            if not r["adresse_site"].startswith("https://"):
                return "L'adresse publique doit commencer par https://"
        return ""
    except Exception as e:
        return f"{type(e).__name__} {str(e)[:150]}"
