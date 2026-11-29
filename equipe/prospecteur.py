"""Hugo, le prospecteur : trouve des sites d'entreprises locales à vérifier."""
import json, random, re, time, urllib.parse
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

SATURE = (429, 502, 503, 504)       # le serveur gratuit d'OpenStreetMap est plein ou demande de ralentir
ATTENTES = (15, 45)                 # secondes avant chaque nouvel essai, de plus en plus longues comme il le demande
DUREE_MEMOIRE = 30 * 86400          # la liste d'une commune est gardée 30 jours : une seule demande par commune et par mois
PAUSE_SATURE = 20 * 60              # encore saturé après les essais : on le laisse tranquille 20 minutes

class OsmSature(Exception):
    """Le serveur n'a pas la place de répondre : rien n'est cassé, il faut revenir plus tard."""

def _memoire():
    from .base import DATA
    try:
        return json.loads((DATA / "osm_memoire.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}

def _noter(cle, valeur):
    from .base import DATA
    m = _memoire(); m[cle] = valeur
    (DATA / "osm_memoire.json").write_text(json.dumps(m, ensure_ascii=False), encoding="utf-8")

def _cle(zone, departement=False):
    return ("departement:" if departement else "ville:") + zone.strip().lower()

def en_memoire(zone, departement=False):
    e = _memoire().get(_cle(zone, departement))
    duree = DUREE_MEMOIRE if e and e["liens"] else 86400          # une liste vide peut venir d'un serveur débordé : on la redemande le lendemain
    return e if e and time.time() - e["le"] < duree else None

def _overpass(requete):
    for attente in (0,) + ATTENTES:
        time.sleep(attente)
        r = requests.post("https://overpass-api.de/api/interpreter", data={"data": requete}, headers={"User-Agent": "WebRenovEquipe/1.0"}, timeout=90)
        if r.status_code not in SATURE:
            r.raise_for_status()
            j = r.json()
            if j.get("elements") or "runtime error" not in str(j.get("remark", "")):
                return j
    _noter("pause", time.time() + PAUSE_SATURE)
    raise OsmSature(r.status_code)

# les métiers pour lesquels Léo sait faire une maquette juste
METIERS_OSM = ("electrician|plumber|hvac|carpenter|joiner|window_construction|door_construction|roofer|mason|builder|stonemason|"
               "plasterer|painter|tiler|insulation|glaziery|metal_construction|solar_panel_installer|floorer|chimney_sweeper")

def sites_osm(ville, departement=False):
    """Sites d'artisans du bâtiment d'une commune ou d'un département, tels que publiés dans OpenStreetMap (hors enseignes de chaîne)."""
    ville = re.sub(r'["\\\[\]\n\r]', "", ville).strip()
    e = en_memoire(ville, departement)
    if e:
        liens = list(e["liens"])
    else:
        if time.time() < _memoire().get("pause", 0):
            raise OsmSature("pause")
        filtres = "".join(f'nwr(area.z)["craft"~"{METIERS_OSM}"]["{cle}"][!"brand"];' for cle in ("website", "contact:website"))
        niveau = "6" if departement else "8"
        requete = f'[out:json][timeout:60];area["boundary"="administrative"]["admin_level"="{niveau}"]["name"="{ville}"]->.z;({filtres});out tags 800;'
        liens = []
        for el in _overpass(requete).get("elements", []):
            t = el.get("tags", {})
            u = (t.get("website") or t.get("contact:website") or "").split(";")[0].strip()
            if u and not u.startswith("http"):
                u = "http://" + u
            if u and not any(x in u.lower() for x in EXCLUS) and u not in liens:
                liens.append(u)
        _noter(_cle(ville, departement), {"le": time.time(), "liens": liens})
    random.shuffle(liens)
    return liens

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

def tourner(reglages=None, max_nouveaux=25, lieu=None):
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
    departements = [d.strip() for d in c.get("recherche", "departements", fallback="").split(",") if d.strip()]
    zones = [lieu] if lieu else ([(d, True) for d in departements] or [(v, False) for v in villes])
    if lieu:
        villes = [lieu[0]]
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
    # d'abord les zones déjà en mémoire (aucune demande au serveur), puis au plus 3 nouvelles demandes
    ordre = sorted(random.sample(zones, len(zones)), key=lambda z: not en_memoire(*z))
    demandes, sature = 0, None
    for ville, departement in ordre:
        if n >= max_nouveaux:
            break
        if not en_memoire(ville, departement):
            if sature or demandes >= 3:
                continue
            demandes += 1
        try:
            for u in sites_osm(ville, departement):
                if n < max_nouveaux and ajouter(con, u, f"OpenStreetMap, {ville}"):
                    n += 1
        except OsmSature as e:
            sature = e.args[0]
        except requests.HTTPError as e:
            journal("Hugo", f"OpenStreetMap a refusé la demande pour {ville} (erreur {e.response.status_code}).", action="attente")
        except Exception as e:
            journal("Hugo", f"OpenStreetMap ne répond pas pour {ville} : {type(e).__name__}", action="attente")
    if sature and n < max_nouveaux:
        code = "" if sature == "pause" else f" (erreur {sature})"
        journal("Hugo", f"Le serveur gratuit d'OpenStreetMap est saturé{code} : rien n'est cassé chez toi. Je le laisse souffler 20 minutes puis je réessaie à un prochain cycle.", action="attente")
    journal("Hugo", f"{n} nouveau(x) site(s) à vérifier.")
    return n
