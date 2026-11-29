"""Inès, la vérificatrice : lit le site, trouve l'e-mail publié par l'entreprise et de vrais défauts."""
import datetime as dt, json, re, urllib.parse
import requests
from bs4 import BeautifulSoup
from .base import db, journal, est_bloque, internet_ok
from .prospecteur import UA

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[a-z]{2,}")
TEL = re.compile(r"(?:\+33\s?|0)[1-9](?:[\s.-]?\d{2}){4}")
CP = re.compile(r"\b(0[1-9]|[1-8]\d|9[0-5])\d{3}\s+([A-ZÉÈa-zéèêëàâîïôöûüç' -]{2,40})")
FAUX = ("example", "exemple", "domain", "wix", "sentry", "wordpress", "votre", "email@", "nom@", "@2x", ".png", ".jpg")

FAMILLES = {
    "solaire": ["photovolta", "panneaux solaires", "solaire", "onduleur"],
    "electricite": ["électric", "electric", "domotique", "tableau électrique", "irve", "borne"],
    "chauffage": ["chauffag", "plomb", "pompe à chaleur", "chaudière", "sanitaire", "climatisation"],
    "menuiserie": ["menuis", "fenêtre", "volet", "portail", "fermeture", "store", "porte de garage"],
    "couverture": ["couverture", "couvreur", "toiture", "zinguerie", "charpente", "gouttière"],
    "maconnerie": ["maçon", "maconn", "gros œuvre", "terrassement", "façade", "isolation"],
}

def famille_par_mots(texte):
    t = texte.lower()
    scores = {f: sum(t.count(m) for m in mots) for f, mots in FAMILLES.items()}
    f, s = max(scores.items(), key=lambda x: x[1])
    return f if s >= 2 else "autre"       # un seul mot isolé (« façade », « store ») ne fait pas un métier

TITRES_VIDES = re.compile(r"^(home|homepage|accueil|bienvenue|welcome|index|page d.accueil|site officiel|contact|mon site|untitled)\b", re.I)

def nom_entreprise(soup, titre, domaine):
    """Le nom affiché par le site ; jamais « Home » ou « Accueil »."""
    og = soup.find("meta", attrs={"property": "og:site_name"})
    for c in ([og.get("content", "")] if og else []) + re.split(r"\s+[|\-–—:]\s+", titre):
        c = c.strip()[:60]
        if len(c) > 2 and not TITRES_VIDES.match(c):
            return c
    return domaine.split(".")[0].replace("-", " ").title()

def famille_par_ia(texte):
    """Demande à l'IA locale ; réponse acceptée seulement si elle est dans la liste."""
    from .ia import demander
    rep = demander("Tu classes des entreprises du bâtiment. Réponds par un seul mot.",
                   [{"role": "user", "content": "Catégories : " + ", ".join(list(FAMILLES) + ["autre"])
                     + ". Quelle catégorie pour ce site ?\n\n" + texte[:2500]}], 10)
    if not rep:
        return None
    mot = rep.strip().lower().split()[0].strip(".,«»\"'") if rep.strip() else ""
    return mot if mot in list(FAMILLES) + ["autre"] else None

def lire(url):
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    r.encoding = r.apparent_encoding or r.encoding
    return r.text, r.url

def defauts_du_site(html, url, soup):
    d = []
    texte = soup.get_text(" ", strip=True)
    an = dt.date.today().year
    m = re.findall(r"(?:©|copyright)\s*(?:&copy;)?\s*(?:\d{4}\s*[-–]\s*)?((?:19|20)\d{2})", texte, re.I)
    if m:
        y = max(int(x) for x in m)
        if y <= an - 3:
            d.append(f"le pied de page affiche encore « © {y} »")
    if not soup.find("meta", attrs={"name": re.compile("viewport", re.I)}):
        d.append("la page n'est pas adaptée aux téléphones (aucun réglage d'affichage mobile)")
    if re.search(r"lorem ipsum", texte, re.I):
        d.append("du texte de remplissage « Lorem ipsum » est encore visible")
    for faux in ("Learn more", "Read more", "Your title", "Sample Page", "Hello world"):
        if re.search(rf"\b{faux}\b", texte):
            d.append(f"un texte en anglais laissé par défaut (« {faux} ») apparaît sur la page")
            break
    if "plus.google.com" in html:
        d.append("un lien renvoie encore vers Google+, un service fermé")
    if url.startswith("http://"):
        d.append("le site n'est pas sécurisé (adresse en http, sans cadenas)")
    if not soup.select('a[href^="tel:"]'):
        d.append("aucun bouton d'appel direct depuis un téléphone")
    if not re.search(r"devis|contact", texte, re.I):
        d.append("aucune demande de devis en ligne")
    return d[:4]

def verifier(con, p):
    url = p["url"]
    try:
        html, final = lire(url)
    except Exception as e:
        return "rejete", f"site illisible ({e.__class__.__name__})"
    soup = BeautifulSoup(html, "html.parser")
    pages = [soup]
    for a in soup.select("a[href]"):
        h = a["href"]
        if re.search(r"contact|mentions|propos", h, re.I) and not h.startswith(("mailto:", "tel:")):
            try:
                pages.append(BeautifulSoup(lire(urllib.parse.urljoin(final, h))[0], "html.parser"))
            except Exception:
                pass
            if len(pages) >= 3:
                break
    dom = urllib.parse.urlparse(final).netloc.lower().removeprefix("www.")
    emails = []
    for s in pages:
        for a in s.select('a[href^="mailto:"]'):
            emails.append(a["href"][7:].split("?")[0].strip())
        emails += EMAIL.findall(s.get_text(" "))
    emails = [e.lower().strip(".") for e in emails if not any(x in e.lower() for x in FAUX)]
    emails = sorted(set(emails), key=lambda e: (dom not in e, e))   # e-mail du domaine en premier
    if not emails:
        return "rejete", "aucun e-mail publié sur le site"
    email = emails[0]
    if est_bloque(con, email):
        return "rejete", f"{email} déjà contacté ou à ne pas contacter"
    defauts = defauts_du_site(html, final, soup)
    if not defauts:
        return "rejete", "aucun défaut réel trouvé"
    texte = " ".join(s.get_text(" ", strip=True) for s in pages)
    tels = TEL.findall(texte)
    cp = CP.search(texte)
    titre = (soup.title.get_text(strip=True) if soup.title else dom)
    nom = nom_entreprise(soup, titre, dom)
    services = []
    for h in soup.select("h2, h3, nav a"):
        t = h.get_text(" ", strip=True)
        if 3 < len(t) < 45 and t.lower() not in ("accueil", "contact", "menu", "nous contacter") and t not in services:
            services.append(t)
    fam = famille_par_mots(texte)          # compté sur les mots du site : la petite IA locale se trompait de métier
    if fam == "autre":
        return "rejete", "pas un métier du bâtiment : la maquette ne lui conviendrait pas"
    infos = {"titre": titre, "services": services[:8], "intro": texte[:600]}
    con.execute("""UPDATE prospects SET nom=?, email=?, tel=?, ville=?, famille=?, infos=?, defauts=?, etat='verifie', raison=NULL
                   WHERE url=?""", (nom, email, tels[0] if tels else "", (cp.group(2).strip().title() if cp else ""),
                   fam, json.dumps(infos, ensure_ascii=False), json.dumps(defauts, ensure_ascii=False), url))
    con.commit()
    return "verifie", f"{nom} · {email} · {len(defauts)} défaut(s)"

def tourner(max_sites=25):
    con = db()
    if not internet_ok():
        journal("Inès", "Pas d'Internet : vérifications en attente.")
        return 0
    ok = 0
    for p in con.execute("SELECT * FROM prospects WHERE etat='trouve' LIMIT ?", (max_sites,)).fetchall():
        etat, raison = verifier(con, p)
        if etat == "rejete":
            con.execute("UPDATE prospects SET etat='rejete', raison=? WHERE url=?", (raison, p["url"])); con.commit()
        else:
            ok += 1
        journal("Inès", f"{p['domaine']} : {'retenu' if etat=='verifie' else 'écarté'} — {raison}", p["url"], "verification")
    return ok
