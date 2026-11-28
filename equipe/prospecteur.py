"""Hugo, le prospecteur : trouve des sites d'entreprises locales à vérifier."""
import random, re, urllib.parse
import requests
from bs4 import BeautifulSoup
from .base import config, db, journal, internet_ok

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) WebRenovEquipe/1.0"}
EXCLUS = ("pagesjaunes", "facebook", "instagram", "linkedin", "societe.com", "pappers", "manageo",
          "infogreffe", "google", "yelp", "tripadvisor", "starofservice", "habitatpresto", "hellowatt",
          "travaux.com", "qualibat", "qualifelec", "annuaire", "kompass", "verif.com", "leboncoin",
          "wikipedia", "youtube", "mappy", "cylex", "118712", "118000", "duckduckgo", "bing", "houzz",
          "ootravaux", "quotatis", "batiweb", "lefigaro", "lunion", "ardennais", "francebleu", "gouv.fr")

class RechercheBloquee(Exception):
    """Le moteur demande de prouver qu'on est une personne : on ne contourne pas, on change de source."""

def sites_osm(ville, n=40):
    """Sites d'artisans, de commerces et de restaurants d'une commune, tels que publiés dans OpenStreetMap (hors enseignes de chaîne)."""
    ville = re.sub(r'["\\\[\]\n\r]', "", ville).strip()
    filtres = "".join(f'nwr(area.z)[{genre}]["{cle}"][!"brand"];' for genre in ('"craft"', '"shop"', '"amenity"="restaurant"', '"tourism"="guest_house"')
                      for cle in ("website", "contact:website"))
    requete = f'[out:json][timeout:60];area["boundary"="administrative"]["admin_level"="8"]["name"="{ville}"]->.z;({filtres});out tags 200;'
    r = requests.post("https://overpass-api.de/api/interpreter", data={"data": requete}, headers={"User-Agent": "WebRenovEquipe/1.0"}, timeout=90)
    r.raise_for_status()
    liens = []
    for el in r.json().get("elements", []):
        t = el.get("tags", {})
        u = (t.get("website") or t.get("contact:website") or "").split(";")[0].strip()
        if u and not u.startswith("http"):
            u = "http://" + u
        if u and not any(x in u.lower() for x in EXCLUS) and u not in liens:
            liens.append(u)
    random.shuffle(liens)
    return liens[:n]

def rechercher(requete, n=10):
    r = requests.post("https://html.duckduckgo.com/html/", data={"q": requete, "kl": "fr-fr"},
                      headers=UA, timeout=20)
    if r.status_code == 202 or "anomaly" in r.text[:20000].lower():
        raise RechercheBloquee()
    s = BeautifulSoup(r.text, "html.parser")
    liens = []
    for a in s.select("a.result__a"):
        h = a.get("href", "")
        if "uddg=" in h:
            h = urllib.parse.unquote(urllib.parse.parse_qs(urllib.parse.urlparse(h).query).get("uddg", [""])[0])
        if h.startswith("http") and not any(x in h for x in EXCLUS):
            liens.append(h)
    return liens[:n]

def racine(url):
    p = urllib.parse.urlparse(url)
    return f"{p.scheme}://{p.netloc}/", p.netloc.lower().removeprefix("www.")

def ajouter(con, url, source="recherche"):
    url, dom = racine(url)
    if con.execute("SELECT 1 FROM prospects WHERE domaine=?", (dom,)).fetchone():
        return False
    con.execute("INSERT INTO prospects(url,domaine,etat,raison) VALUES(?,?, 'trouve', ?)", (url, dom, source))
    con.commit()
    journal("Hugo", f"Site trouvé : {dom} ({source}).", url, "trouve")
    return True

def tourner(reglages=None, max_nouveaux=6):
    """Ajoute de nouveaux sites candidats. Fichier data/a_traiter.txt (une adresse par ligne) prioritaire."""
    con = db(); c = config(); n = 0
    from .base import DATA
    f = DATA / "a_traiter.txt"
    if f.exists():
        for l in f.read_text(encoding="utf-8").splitlines():
            if l.strip().startswith("http") and ajouter(con, l.strip(), "liste manuelle"):
                n += 1
        f.write_text("", encoding="utf-8")
    if n:
        journal("Hugo", f"{n} site(s) ajouté(s) depuis ta liste.")
    if not internet_ok():
        journal("Hugo", "Pas d'Internet : je reprendrai la recherche plus tard.")
        return n
    r = reglages or {}
    metiers = [m.strip() for m in (r.get("metiers") or c.get("recherche", "metiers")).split(",") if m.strip()]
    villes = [v.strip() for v in (r.get("villes") or c.get("recherche", "villes")).split(",") if v.strip()]
    essais, bloquee = 0, False
    while not bloquee and n < max_nouveaux and essais < 4:
        essais += 1
        q = f"{random.choice(metiers)} {random.choice(villes)} site officiel contact"
        try:
            for u in rechercher(q):
                if ajouter(con, u):
                    n += 1
        except RechercheBloquee:
            bloquee = True
            journal("Hugo", "Le moteur de recherche demande une vérification anti-robot : je passe par OpenStreetMap.", action="attente")
        except Exception as e:
            journal("Hugo", f"Recherche « {q} » impossible : {e}")
    if n < max_nouveaux:
        for ville in random.sample(villes, min(3, len(villes))):
            try:
                for u in sites_osm(ville):
                    if n < max_nouveaux and ajouter(con, u, f"OpenStreetMap, {ville}"):
                        n += 1
            except Exception as e:
                journal("Hugo", f"OpenStreetMap ne répond pas pour {ville} : {type(e).__name__}", action="attente")
            if n >= max_nouveaux:
                break
    journal("Hugo", f"{n} nouveau(x) site(s) à vérifier.")
    return n
