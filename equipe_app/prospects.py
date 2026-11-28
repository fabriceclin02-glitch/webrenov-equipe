"""Où trouver des prospects : import d'un fichier CSV, ajout à la main, ou recherche dans OpenStreetMap.

Une seule règle : on n'utilise que des adresses email PUBLIÉES. Aucune adresse n'est devinée.
"""
import csv, io, json, re, unicodedata, urllib.parse, urllib.request

from . import base
from .courrier import contexte_ssl

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")
MESSAGERIES = {"gmail.com", "googlemail.com", "orange.fr", "wanadoo.fr", "sfr.fr", "neuf.fr", "free.fr", "laposte.net", "hotmail.fr",
               "hotmail.com", "outlook.fr", "outlook.com", "live.fr", "live.com", "yahoo.fr", "yahoo.com", "aliceadsl.fr", "aol.com",
               "bbox.fr", "club-internet.fr", "icloud.com", "msn.com", "numericable.fr", "nordnet.fr", "gmx.fr", "protonmail.com",
               "proton.me", "skynet.be", "telenet.be", "bluewin.ch", "videotron.ca"}
INTERDITS = ("noreply", "no-reply", "donotreply", "example", "exemple", "monadresse", "votre@", "votremail", "votreadresse",
             "wordpress", "sentry", "wixpress", "webmaster", "postmaster", "abuse", "privacy", "rgpd", "dpo@", "test@", "domaine")
HEBERGEMENTS = ("gîte", "location de vacances", "chambres d'hôtes", "camping", "hôtel")
COLONNES = {"nom": ("nom", "name", "entreprise", "raison sociale", "etablissement"), "email": ("email", "e-mail", "mail", "courriel"),
            "secteur": ("secteur", "metier", "activite", "categorie", "category"), "ville": ("ville", "commune", "city"),
            "adresse": ("adresse", "address"), "telephone": ("telephone", "tel", "phone"),
            "website": ("website", "site", "site web", "url"), "description": ("description", "presentation"),
            "source": ("source", "origine")}
OSM_SECTEURS = {"restaurant": "restaurant", "cafe": "brasserie", "bar": "brasserie", "fast_food": "restauration rapide", "pharmacy": "pharmacie",
                "bakery": "boulangerie", "hairdresser": "coiffeur", "florist": "fleuriste", "car_repair": "garage automobile", "beauty": "institut de beauté",
                "plumber": "plombier", "electrician": "electricien", "carpenter": "menuisier", "painter": "peintre en bâtiment", "roofer": "couvreur",
                "mason": "maçon", "hotel": "hôtel", "camp_site": "camping", "guest_house": "chambres d'hôtes", "chalet": "gîte", "farm": "producteur"}


def plat(t: str) -> str:
    t = unicodedata.normalize("NFD", (t or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c)).strip()


def _domaine(valeur: str) -> str:
    hote = valeur.split("@")[-1] if "@" in valeur and "//" not in valeur else (urllib.parse.urlparse(valeur).netloc or valeur)
    hote = hote.lower().split(":")[0].split("/")[0]
    return ".".join(hote.removeprefix("www.").split(".")[-2:])


def email_valide(adresse: str, website: str = "") -> bool:
    """Adresse plausible de l'entreprise elle-même : messagerie courante ou domaine de son site."""
    a = (adresse or "").strip().lower()
    if not EMAIL_RE.fullmatch(a) or any(m in a for m in INTERDITS) or a.endswith((".png", ".jpg", ".svg", ".webp", ".css", ".js")):
        return False
    return a.split("@")[1] in MESSAGERIES or (bool(website) and _domaine(a) == _domaine(website))


def adresse_ok(p: dict) -> bool:
    """Une adresse fournie par l'utilisateur ou publiée dans une fiche est acceptée même sur un domaine propre."""
    a = (p.get("email") or "").strip().lower()
    if not EMAIL_RE.fullmatch(a) or any(m in a for m in INTERDITS):
        return False
    return email_valide(a, p.get("website") or "") or "adresse publiée" in (p.get("notes") or "")


def ajouter(p: dict, source: str) -> bool:
    """Vrai si la fiche est nouvelle."""
    p = {k: str(v or "").strip()[:1500] for k, v in p.items()}
    if not p.get("nom") or not EMAIL_RE.fullmatch(p.get("email", "")):
        return False
    if base.un("SELECT 1 FROM prospects WHERE LOWER(email)=LOWER(?)", (p["email"],)):
        return False
    base.executer("INSERT OR IGNORE INTO prospects (nom, adresse, ville, telephone, website, email, secteur, description, source, notes, date_cree) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                  (p["nom"], p.get("adresse"), p.get("ville"), p.get("telephone"), p.get("website"), p["email"].lower(),
                   (p.get("secteur") or "artisan").lower(), p.get("description"), p.get("source") or source,
                   "adresse publiée (" + source + ")", base.maintenant()))
    return True


def importer_csv(texte: str) -> dict:
    texte = texte.lstrip("﻿")
    premiere = texte.split("\n", 1)[0]
    sep = max(";,\t", key=premiere.count)
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=sep)
    noms = {plat(c): c for c in (lecteur.fieldnames or []) if c}
    carte = {champ: next((noms[s] for s in synonymes if s in noms), None) for champ, synonymes in COLONNES.items()}
    if not carte["nom"] or not carte["email"]:
        raise ValueError("le fichier doit avoir au moins les colonnes « nom » et « email »")
    ajoutes = lus = 0
    for ligne in lecteur:
        lus += 1
        ajoutes += ajouter({k: ligne.get(v) if v else "" for k, v in carte.items()}, "import CSV")
    return {"lus": lus, "ajoutes": ajoutes}


def chercher_osm(ville: str, maximum: int = 60) -> dict:
    """Entreprises d'une commune qui publient une adresse email dans OpenStreetMap et n'y indiquent pas de site."""
    ville = re.sub(r'["\\\[\]\n\r]', "", ville).strip()
    if not ville:
        raise ValueError("indiquez une commune")
    filtres = "".join(f'nwr(area.zone)["name"]["{cle}"][!"website"][!"contact:website"];' for cle in ("email", "contact:email"))
    requete = f'[out:json][timeout:90];area["boundary"="administrative"]["name"="{ville}"]->.zone;({filtres});out tags {int(maximum) * 3};'
    req = urllib.request.Request("https://overpass-api.de/api/interpreter", data=urllib.parse.urlencode({"data": requete}).encode(),
                                 headers={"User-Agent": "WebRenovEquipe/1.0"})
    with urllib.request.urlopen(req, timeout=120, context=contexte_ssl()) as r:
        elements = json.load(r).get("elements", [])
    ajoutes = lus = 0
    for el in elements:
        t = el.get("tags", {})
        genre = next((t[k] for k in ("craft", "shop", "amenity", "tourism") if t.get(k)), "")
        if genre not in OSM_SECTEURS or ajoutes >= maximum:
            continue
        lus += 1
        rue = " ".join(x for x in (t.get("addr:housenumber"), t.get("addr:street")) if x)
        ajoutes += ajouter({"nom": t["name"], "email": (t.get("email") or t.get("contact:email", "")).split(";")[0],
                            "secteur": OSM_SECTEURS[genre], "ville": t.get("addr:city") or ville,
                            "adresse": " ".join(x for x in (rue, t.get("addr:postcode"), t.get("addr:city")) if x),
                            "telephone": t.get("phone") or t.get("contact:phone", ""), "source": "OpenStreetMap"}, "OpenStreetMap")
    return {"lus": lus, "ajoutes": ajoutes}
