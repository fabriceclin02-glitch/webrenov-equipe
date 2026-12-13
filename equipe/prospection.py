"""Prospection par maquettes : un projet par entreprise, l'audit complet de son site actuel et le mail complet.

Margaux (cheffe d'équipe) orchestre : Inès fait l'audit, Léo fournit la maquette, Margaux prépare le mail,
Paul l'envoie seulement quand le propriétaire clique sur « Envoyer » et confirme."""
import datetime as dt, html as H, json, re, threading, time, urllib.parse
from pathlib import Path
from .base import db, journal, maintenant, lire_json, config, est_bloque

DONNEES = Path(__file__).with_name("donnees")
TARIF_SITE, TARIF_ABONNEMENT = "299,90 €", "59,90 € par mois"
ETATS = ("à auditer", "audité", "mail prêt", "envoyé", "répondu", "écarté")

GROUPES = {"Beauté et coiffure": "Santé, bien-être, beauté", "Santé": "Santé, bien-être, beauté",
           "Auto et moto": "Garages", "Artisans et bâtiment": "Artisans du bâtiment",
           "Sport, loisirs et associations": "Événementiel et associations", "Commune": "Entrepreneurs et services",
           "Commerces et restauration": None}
CLES = {"resto": "Restaurants et cafés", "bar": "Restaurants et cafés", "gite": "Gîtes et hébergements", "autoecole": "Entrepreneurs et services"}

GRAVITES = {"critique": (15, "#dc2626", "À corriger d'urgence"), "important": (7, "#ea580c", "Important"),
            "conseil": (3, "#2563eb", "Amélioration conseillée")}

def schema(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS maquettes(slug TEXT PRIMARY KEY, campagne TEXT, nom TEXT, secteur TEXT, groupe TEXT,
      adresse TEXT, ville TEXT, telephone TEXT, maquette TEXT, image TEXT, projet INTEGER, site TEXT, email TEXT,
      audit TEXT, audit_le TEXT, note INTEGER, etat TEXT DEFAULT 'à auditer', envoye_le TEXT, sujet TEXT, notes TEXT, cree TEXT);
    """)
    return con

def base():
    return schema(db())

def tarifs(c=None):
    c = c or config()
    return (c.get("tarifs", "site", fallback="").strip() or TARIF_SITE,
            c.get("tarifs", "abonnement", fallback="").strip() or TARIF_ABONNEMENT)

# ---------------------------------------------------------------- catalogue et import
def catalogues():
    """Les campagnes livrées avec le logiciel (une par commune prospectée)."""
    L = []
    for f in sorted(DONNEES.glob("maquettes_*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        L.append({"id": f.stem.removeprefix("maquettes_"), "campagne": d["campagne"], "ville": d.get("ville", ""),
                  "nombre": len(d["maquettes"]), "source": d.get("source", "")})
    return L

def importer(campagne="flize", avec_projets=True):
    """Ajoute chaque maquette de la campagne : une fiche de prospection et un projet par entreprise. Rien n'est écrasé."""
    from . import projets
    f = DONNEES / f"maquettes_{re.sub(r'[^a-z0-9_-]', '', campagne)}.json"
    if not f.exists():
        raise ValueError("campagne inconnue")
    d = json.loads(f.read_text(encoding="utf-8"))
    ville = d.get("ville", "")
    con = base(); nouveaux = 0
    deja = {r["slug"] for r in con.execute("SELECT slug FROM maquettes")}
    con.close()
    st, ab = tarifs()
    for m in d["maquettes"]:
        if m["slug"] in deja:
            continue
        n = None
        if avec_projets:
            secteur = CLES.get(m.get("secteur")) or GROUPES.get(m.get("groupe")) or projets.secteur_de(f"{m['nom']} {m.get('secteur', '')}")
            n = projets.creer_projet(m["nom"], secteur, client={"nom": m["nom"], "adresse": f"{m.get('adresse', '')}, {ville}".strip(", "),
                                     "telephone": m.get("telephone", "")},
                                     notes=f"Campagne {d['campagne']}. Maquette : {m['maquette']}", budget=f"{st} puis {ab}", avec_agents=False, silencieux=True)
        con = base()
        con.execute("INSERT INTO maquettes(slug,campagne,nom,secteur,groupe,adresse,ville,telephone,maquette,image,projet,cree) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (m["slug"], d["campagne"], m["nom"], m.get("secteur", ""), m.get("groupe", ""), m.get("adresse", ""), ville,
                     m.get("telephone", ""), m["maquette"], m.get("image", ""), n, maintenant().isoformat(timespec="seconds")))
        con.commit(); con.close(); nouveaux += 1
    if nouveaux:
        journal("margaux", f"Campagne {d['campagne']} : {nouveaux} maquettes ajoutées, un projet par entreprise.", action="projet")
    return {"nouveaux": nouveaux, "deja": len(deja & {m['slug'] for m in d['maquettes']}), "total": len(d["maquettes"])}

def _ligne(r):
    x = dict(r); x["audit"] = lire_json(x.get("audit"), None); return x

def liste():
    con = base()
    try:
        return [_ligne(r) for r in con.execute("SELECT * FROM maquettes ORDER BY campagne, groupe, nom")]
    finally:
        con.close()

def fiche(slug):
    con = base()
    try:
        r = con.execute("SELECT * FROM maquettes WHERE slug=?", (slug,)).fetchone()
        return _ligne(r) if r else None
    finally:
        con.close()

def modifier(slug, champs):
    """Le site actuel, l'adresse e-mail publiée par l'entreprise, les notes, l'état."""
    m = fiche(slug)
    if not m:
        raise ValueError("maquette introuvable")
    n = {}
    if "site" in champs:
        s = str(champs["site"] or "").strip()[:300]
        if s and not re.match(r"https?://", s):
            s = "https://" + s
        if s:
            u = urllib.parse.urlparse(s)
            if u.scheme not in ("http", "https") or not re.fullmatch(r"[A-Za-z0-9.-]+\.[A-Za-z0-9-]+(:\d{1,5})?", u.netloc) or re.search(r"\s", s):
                raise ValueError("adresse de site invalide")
        n["site"] = s
    if "email" in champs:
        e = str(champs["email"] or "").strip()[:200]
        if e and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}", e):
            raise ValueError("adresse e-mail invalide")
        n["email"] = e
    if "notes" in champs:
        n["notes"] = str(champs["notes"] or "")[:4000]
    if champs.get("etat") is not None:
        if champs["etat"] not in ETATS:
            raise ValueError("état inconnu")
        n["etat"] = champs["etat"]
    if n:
        con = base()
        con.execute(f"UPDATE maquettes SET {', '.join(k + '=?' for k in n)} WHERE slug=?", (*n.values(), slug)); con.commit(); con.close()
    return fiche(slug)

# ---------------------------------------------------------------- audit complet
def _p(points, gravite, theme, titre, conseil):
    points.append({"gravite": gravite, "theme": theme, "titre": titre, "conseil": conseil})

def _note(points):
    return max(0, 100 - sum(GRAVITES[p["gravite"]][0] for p in points))

def audit_sans_site(m):
    """Pas de site connu : on audite la présence en ligne, sans rien inventer."""
    P = []
    _p(P, "critique", "Présence en ligne", "Aucun site internet trouvé pour l'entreprise",
       "Les clients qui cherchent votre activité sur Google trouvent vos concurrents. Un site à votre nom vous rend visible.")
    if not m.get("telephone"):
        _p(P, "important", "Contact", "Aucun numéro de téléphone publié dans les annuaires consultés",
           "Afficher un numéro cliquable : la plupart des clients appellent depuis leur téléphone.")
    _p(P, "important", "Contact", "Pas de demande de devis ni de rendez-vous en ligne",
       "Un formulaire simple permet de recevoir des demandes même quand vous êtes occupé.")
    _p(P, "conseil", "Image", "Pas de logo ni de supports à votre image trouvés en ligne",
       "Logo, carte de visite et flyer cohérents : ils sont prêts dans la maquette.")
    # sans site, on est presque invisible : la note le dit
    return {"url": "", "sans_site": True, "points": P, "bons": [], "note": max(0, _note(P) - 45), "mesures": {},
            "le": maintenant().isoformat(timespec="seconds")}

def audit_complet(url, delai=15):
    """Lit le site et ses pages principales ; chaque défaut a une gravité, un thème et un conseil clair."""
    import requests
    from bs4 import BeautifulSoup
    from .prospecteur import UA
    P, bons, mes = [], [], {}
    t0 = time.monotonic()
    try:
        r = requests.get(url, headers=UA, timeout=delai, allow_redirects=True)
    except requests.exceptions.SSLError:
        _p(P, "critique", "Sécurité", "Le certificat de sécurité du site n'est pas valide",
           "Les navigateurs affichent « site dangereux » : renouveler le certificat (gratuit avec Let's Encrypt).")
        try:
            r = requests.get(url, headers=UA, timeout=delai, verify=False)
        except Exception as e:
            return {"url": url, "erreur": f"site illisible ({e.__class__.__name__})", "points": P, "bons": [], "note": _note(P), "mesures": {}}
    except Exception as e:
        _p(P, "critique", "Disponibilité", "Le site ne répond pas", "Un site injoignable fait perdre tous les contacts : vérifier l'hébergement et le nom de domaine.")
        return {"url": url, "erreur": f"site injoignable ({e.__class__.__name__})", "points": P, "bons": [], "note": _note(P), "mesures": {},
                "le": maintenant().isoformat(timespec="seconds")}
    mes["temps"] = round(time.monotonic() - t0, 2)
    mes["code"] = r.status_code
    mes["poids_ko"] = round(len(r.content) / 1024)
    final = r.url
    r.encoding = r.apparent_encoding or r.encoding
    html = r.text
    soup = BeautifulSoup(html, "html.parser")
    texte = soup.get_text(" ", strip=True)
    bas = html.lower()

    if r.status_code >= 400:
        _p(P, "critique", "Disponibilité", f"La page d'accueil renvoie une erreur {r.status_code}", "Remettre la page en ligne : les visiteurs voient une page d'erreur.")
    # sécurité
    if final.startswith("http://"):
        _p(P, "critique", "Sécurité", "Le site n'est pas sécurisé (http, sans cadenas)",
           "Passer le site en https : Chrome affiche « Non sécurisé » et Google le classe moins bien.")
    else:
        bons.append("Le site est en https (cadenas affiché)")
        mixte = [t.get("src") for t in soup.select("[src]") if str(t.get("src", "")).startswith("http://")]
        if mixte:
            _p(P, "important", "Sécurité", f"{len(mixte)} élément(s) chargé(s) sans sécurité sur une page https",
               "Ces images ou scripts en http cassent le cadenas : les charger en https.")
    if mes["temps"] > 3:
        _p(P, "important", "Rapidité", f"La page met {mes['temps']} s à répondre", "Au-delà de 3 secondes, une grande partie des visiteurs sur mobile repartent.")
    elif mes["temps"] < 1.2:
        bons.append(f"Réponse rapide ({mes['temps']} s)")
    if mes["poids_ko"] > 600:
        _p(P, "conseil", "Rapidité", f"Le code de la page d'accueil pèse {mes['poids_ko']} Ko", "Alléger la page (scripts, styles inutiles) pour l'afficher plus vite.")
    # mobile
    if not soup.find("meta", attrs={"name": re.compile("viewport", re.I)}):
        _p(P, "critique", "Mobile", "Le site n'est pas adapté aux téléphones",
           "Plus de la moitié des visites se font sur téléphone : texte minuscule, boutons difficiles à toucher.")
    else:
        bons.append("Réglage d'affichage mobile présent")
    # référencement
    titre = (soup.title.get_text(strip=True) if soup.title else "")
    mes["titre"] = titre[:120]
    if not titre:
        _p(P, "important", "Google", "La page n'a pas de titre", "Le titre est la ligne bleue affichée dans Google : y mettre le métier et la ville.")
    elif len(titre) < 15 or titre.lower() in ("accueil", "home", "index", "bienvenue"):
        _p(P, "important", "Google", f"Le titre de la page est trop vague (« {titre[:40]} »)", "Écrire le métier et la ville, par exemple « Plombier à Flize — Nom ».")
    elif len(titre) > 70:
        _p(P, "conseil", "Google", "Le titre de la page est trop long (coupé dans Google)", "Le garder sous 60 caractères.")
    desc = soup.find("meta", attrs={"name": re.compile("^description$", re.I)})
    if not desc or not (desc.get("content") or "").strip():
        _p(P, "important", "Google", "Aucune description pour Google", "Sans description, Google prend un morceau de texte au hasard sous le titre.")
    h1 = soup.find_all("h1")
    if not h1:
        _p(P, "conseil", "Google", "Aucun grand titre (h1) sur la page", "Un titre principal clair aide Google et les visiteurs.")
    elif len(h1) > 1:
        _p(P, "conseil", "Google", f"{len(h1)} grands titres (h1) sur la même page", "En garder un seul, qui dit ce que fait l'entreprise.")
    if not soup.find("script", attrs={"type": "application/ld+json"}):
        _p(P, "conseil", "Google", "Pas de fiche entreprise lisible par Google (données structurées)", "Adresse, horaires et téléphone balisés pour apparaître sur Google Maps et dans les résultats.")
    if not soup.find("meta", attrs={"property": "og:image"}):
        _p(P, "conseil", "Réseaux sociaux", "Pas d'image d'aperçu pour Facebook ou WhatsApp", "Quand on partage le site, aucune image n'apparaît.")
    if not soup.find("html", attrs={"lang": True}):
        _p(P, "conseil", "Accessibilité", "La langue de la page n'est pas indiquée", "Indispensable pour les lecteurs d'écran et la traduction.")
    imgs = soup.find_all("img")
    sans_alt = [i for i in imgs if not (i.get("alt") or "").strip()]
    if imgs and len(sans_alt) >= max(2, len(imgs) // 3):
        _p(P, "conseil", "Accessibilité", f"{len(sans_alt)} image(s) sur {len(imgs)} sans description", "Décrire les images aide Google Images et les personnes malvoyantes.")
    if not soup.find("link", rel=lambda v: v and "icon" in " ".join(v).lower()):
        _p(P, "conseil", "Image", "Pas d'icône de site (favicon)", "Le petit logo dans l'onglet rend le site reconnaissable.")
    # contenu daté ou laissé par défaut
    an = dt.date.today().year
    ans = re.findall(r"(?:©|copyright)\s*(?:&copy;)?\s*(?:\d{4}\s*[-–]\s*)?((?:19|20)\d{2})", texte, re.I)
    if ans and max(int(x) for x in ans) <= an - 3:
        _p(P, "important", "Image", f"Le pied de page affiche encore « © {max(int(x) for x in ans)} »", "Un site qui semble abandonné inquiète : mettre à jour.")
    if re.search(r"lorem ipsum", texte, re.I):
        _p(P, "critique", "Image", "Du faux texte « Lorem ipsum » est visible", "Ce texte de remplissage donne une image non professionnelle.")
    for faux in ("Learn more", "Read more", "Your title", "Sample Page", "Hello world", "Just another WordPress site"):
        if re.search(rf"\b{re.escape(faux)}\b", texte, re.I):
            _p(P, "important", "Image", f"Un texte en anglais laissé par défaut (« {faux} »)", "Le traduire ou le retirer.")
            break
    if "plus.google.com" in bas:
        _p(P, "conseil", "Image", "Un lien renvoie vers Google+, fermé depuis 2019", "Retirer ce lien.")
    if re.search(r"\.swf\b|application/x-shockwave-flash", bas):
        _p(P, "critique", "Technique", "Le site utilise Flash, qui ne fonctionne plus", "Ces parties du site sont invisibles sur tous les navigateurs actuels.")
    jq = re.search(r"jquery[.-]?(1\.\d+|2\.\d+)", bas)
    if jq:
        _p(P, "important", "Sécurité", f"Bibliothèque jQuery {jq.group(1)} très ancienne", "Ces versions ont des failles connues : mettre à jour.")
    gen = soup.find("meta", attrs={"name": re.compile("generator", re.I)})
    g = (gen.get("content") if gen else "") or ""
    mes["outil"] = g[:60]
    m = re.search(r"WordPress\s+(\d+)\.(\d+)", g)
    if m and int(m.group(1)) < 6:
        _p(P, "important", "Sécurité", f"WordPress {m.group(1)}.{m.group(2)} n'est plus à jour", "Les anciennes versions sont la première cible des pirates.")
    # contact et conversion
    if not soup.select('a[href^="tel:"]'):
        _p(P, "important", "Contact", "Pas de bouton d'appel direct depuis un téléphone", "Un numéro cliquable : le client appelle en un geste.")
    else:
        bons.append("Numéro de téléphone cliquable")
    if not soup.find("form") and not re.search(r"devis|rendez-vous|réserv", texte, re.I):
        _p(P, "important", "Contact", "Aucune demande de devis ou de rendez-vous en ligne", "Les demandes arrivent même le soir et le week-end.")
    if soup.select('a[href^="mailto:"]') and not soup.find("form"):
        _p(P, "conseil", "Contact", "L'adresse e-mail est affichée en clair, sans formulaire", "Elle attire les spams ; un formulaire est plus simple pour le client.")
    if not re.search(r"horaire|ouvert|lundi|mardi|du lun", texte, re.I):
        _p(P, "conseil", "Contact", "Les horaires d'ouverture ne sont pas affichés", "C'est l'une des informations les plus cherchées.")
    # obligations légales
    liens = [(a.get_text(" ", strip=True).lower(), a.get("href", "")) for a in soup.select("a[href]")]
    if not any(re.search(r"mentions", t + h, re.I) for t, h in liens):
        _p(P, "important", "Obligations légales", "Pas de page « mentions légales » trouvée", "Elle est obligatoire pour tout site professionnel en France (loi LCEN).")
    if not any(re.search(r"confidentialit|donn[ée]es personnelles|rgpd|privacy", t + h, re.I) for t, h in liens):
        _p(P, "conseil", "Obligations légales", "Pas de politique de confidentialité", "Obligatoire dès que le site recueille des données (formulaire, mesure d'audience).")
    if re.search(r"googletagmanager|google-analytics|gtag\(|fbq\(", bas) and not re.search(r"cookie", bas):
        _p(P, "important", "Obligations légales", "Mesure d'audience sans bandeau cookies", "La CNIL exige le consentement avant de déposer ces traceurs.")
    # fichiers pour les moteurs et liens cassés
    racine = "{0.scheme}://{0.netloc}".format(urllib.parse.urlparse(final))
    try:
        if requests.get(racine + "/sitemap.xml", headers=UA, timeout=8).status_code >= 400:
            _p(P, "conseil", "Google", "Pas de plan du site (sitemap.xml)", "Il aide Google à trouver toutes les pages.")
    except Exception:
        pass
    internes, vus = [], set()
    for t, h in liens:
        u = urllib.parse.urljoin(final, h).split("#")[0]
        if u.startswith(racine) and u != final and u not in vus and not re.search(r"\.(jpg|jpeg|png|pdf|zip|webp)$", u, re.I):
            vus.add(u); internes.append(u)
    casses = []
    for u in internes[:8]:
        try:
            if requests.get(u, headers=UA, timeout=8).status_code >= 400:
                casses.append(u)
        except Exception:
            casses.append(u)
    mes["liens_testes"] = min(8, len(internes))
    if casses:
        _p(P, "important", "Technique", f"{len(casses)} lien(s) interne(s) cassé(s)", "Ces pages mènent à une erreur : " + ", ".join(c.replace(racine, "") or "/" for c in casses[:3]))
    elif internes:
        bons.append(f"Aucun lien cassé parmi les {min(8, len(internes))} pages testées")
    ordre = {"critique": 0, "important": 1, "conseil": 2}
    P.sort(key=lambda p: ordre[p["gravite"]])
    return {"url": url, "final": final, "points": P, "bons": bons, "note": _note(P), "mesures": mes,
            "le": maintenant().isoformat(timespec="seconds")}

def auditer(slug):
    m = fiche(slug)
    if not m:
        raise ValueError("maquette introuvable")
    a = audit_complet(m["site"]) if m.get("site") else audit_sans_site(m)
    con = base()
    etat = m["etat"] if m["etat"] in ("envoyé", "répondu", "écarté") else "audité"
    con.execute("UPDATE maquettes SET audit=?, audit_le=?, note=?, etat=? WHERE slug=?",
                (json.dumps(a, ensure_ascii=False), a.get("le"), a["note"], etat, slug)); con.commit(); con.close()
    n = len(a["points"])
    journal("ines", f"Audit de {m['nom']} : {a['note']}/100, {n} point{'s' if n > 1 else ''} à corriger.", m.get("site") or m["maquette"], "audit")
    return fiche(slug)

_tous = {"en_cours": False, "fait": 0, "total": 0}
def auditer_tout(campagne=None):
    """Audite en arrière-plan toutes les fiches pas encore auditées."""
    if _tous["en_cours"]:
        return dict(_tous)
    L = [m["slug"] for m in liste() if not m["audit"] and (not campagne or m["campagne"] == campagne)]
    _tous.update(en_cours=True, fait=0, total=len(L))
    def tache():
        try:
            for s in L:
                try:
                    auditer(s)
                except Exception as e:
                    journal("ines", f"Audit impossible pour {s} ({e.__class__.__name__}).", action="erreur")
                _tous["fait"] += 1
        finally:
            _tous["en_cours"] = False
            journal("margaux", f"Audits terminés : {_tous['fait']} fiche(s).", action="audit")
    threading.Thread(target=tache, daemon=True).start()
    return dict(_tous)

def etat_audits():
    return dict(_tous)

# ---------------------------------------------------------------- le mail complet
STOP = "Si vous ne souhaitez pas recevoir d'autre message de ma part, répondez simplement STOP."

def _signature(c):
    i = {k: c.get("identite", k, fallback="").strip() for k in ("nom", "marque", "adresse", "telephone", "email")}
    return i

def composer(slug, c=None):
    """Sujet, version HTML (aperçu, liens, audit complet, tarifs) et version texte du mail pour une entreprise."""
    c = c or config()
    m = fiche(slug)
    if not m:
        raise ValueError("maquette introuvable")
    a = m["audit"] or (audit_complet(m["site"]) if m.get("site") else audit_sans_site(m))
    i = _signature(c)
    st, ab = tarifs(c)
    e = H.escape
    nom = m["nom"]
    sujet = f"{nom} : votre nouveau site est prêt à être vu (et l'audit de votre présence en ligne)"
    site = m.get("site") or ""
    intro = (f"J'ai analysé votre site actuel ({urllib.parse.urlparse(site).netloc or site}) et relevé {len(a['points'])} point(s) qui vous font perdre des clients."
             if site else "Je n'ai pas trouvé de site internet à votre nom : vos futurs clients trouvent donc vos concurrents avant vous.")
    lignes = "".join(
        f'<tr><td style="padding:8px 10px;border-bottom:1px solid #e5e7eb;vertical-align:top;white-space:nowrap">'
        f'<span style="display:inline-block;padding:2px 8px;border-radius:999px;background:{GRAVITES[p["gravite"]][1]};color:#fff;font-size:12px">{e(GRAVITES[p["gravite"]][2])}</span></td>'
        f'<td style="padding:8px 10px;border-bottom:1px solid #e5e7eb"><b>{e(p["titre"])}</b><br><span style="color:#4b5563;font-size:13px">{e(p["conseil"])}</span>'
        f'<br><span style="color:#9ca3af;font-size:12px">{e(p["theme"])}</span></td></tr>' for p in a["points"])
    bons = "".join(f"<li>{e(b)}</li>" for b in a.get("bons", []))
    couleur = "#16a34a" if a["note"] >= 75 else "#ea580c" if a["note"] >= 45 else "#dc2626"
    lien_site = f'<a href="{e(site)}" style="color:#4f46e5">{e(site)}</a>' if site else "<i>aucun site trouvé</i>"
    html = f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{e(sujet)}</title></head>
<body style="margin:0;background:#f3f4f6;font-family:Arial,Helvetica,sans-serif;color:#111827">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#f3f4f6;padding:20px 0"><tr><td align="center">
<table role="presentation" width="640" cellpadding="0" cellspacing="0" style="max-width:640px;width:100%;background:#ffffff;border-radius:14px;overflow:hidden">
<tr><td style="background:linear-gradient(135deg,#04060f,#1e1b4b 55%,#0e7490);padding:22px 26px;color:#fff">
<div style="font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:#67e8f9">{e(i['marque'] or 'WebRénov')}</div>
<div style="font-size:22px;font-weight:bold;margin-top:6px">{e(nom)}, votre nouveau site est prêt</div>
<div style="font-size:14px;color:#c7d2fe;margin-top:4px">Maquette, logo, carte de visite, flyer et audit complet de votre présence en ligne</div></td></tr>
<tr><td style="padding:22px 26px 6px;font-size:15px;line-height:1.55">
<p style="margin:0 0 12px">Bonjour,</p>
<p style="margin:0 0 12px">Je suis {e(i['nom'] or '…')}, {e(i['marque'] or 'WebRénov')}, à {e(m.get('ville') or '')}. {e(intro)}</p>
<p style="margin:0 0 12px">Plutôt que de vous l'expliquer, je vous ai préparé votre nouveau site. Cliquez sur l'image pour l'ouvrir :</p></td></tr>
<tr><td style="padding:0 26px"><a href="{e(m['maquette'])}"><img src="{e(m.get('image') or '')}" width="588" alt="Aperçu du nouveau site de {e(nom)}" style="display:block;width:100%;max-width:588px;border-radius:10px;border:1px solid #e5e7eb"></a></td></tr>
<tr><td style="padding:14px 26px 4px">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:14px">
<tr><td style="padding:6px 0;color:#6b7280;width:150px">Votre site actuel</td><td style="padding:6px 0">{lien_site}</td></tr>
<tr><td style="padding:6px 0;color:#6b7280">Votre nouveau site</td><td style="padding:6px 0"><a href="{e(m['maquette'])}" style="color:#4f46e5;font-weight:bold">{e(m['maquette'])}</a></td></tr></table>
<p style="text-align:center;margin:16px 0"><a href="{e(m['maquette'])}" style="display:inline-block;background:#4f46e5;color:#fff;text-decoration:none;padding:12px 22px;border-radius:10px;font-weight:bold">Voir mon nouveau site</a></p></td></tr>
<tr><td style="padding:6px 26px"><div style="font-size:18px;font-weight:bold;margin:8px 0">L'audit complet</div>
<div style="font-size:14px;color:#374151;margin-bottom:8px">Note globale : <b style="color:{couleur};font-size:18px">{a['note']}/100</b> · {len(a['points'])} point(s) à corriger</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="font-size:14px;border:1px solid #e5e7eb;border-radius:10px">{lignes or '<tr><td style="padding:10px">Aucun défaut relevé.</td></tr>'}</table>
{f'<div style="font-size:14px;margin-top:10px"><b>Ce qui va déjà bien :</b><ul style="margin:6px 0 0 18px;padding:0">{bons}</ul></div>' if bons else ''}
<p style="font-size:14px;margin:12px 0 0">Le nouveau site corrige tous ces points.</p></td></tr>
<tr><td style="padding:14px 26px"><div style="font-size:18px;font-weight:bold;margin:8px 0">Ce que vous recevez</div>
<ul style="margin:0 0 0 18px;padding:0;font-size:14px;line-height:1.6"><li>Un site à votre nom, pensé d'abord pour le téléphone, avec votre numéro toujours à portée de main</li>
<li>Un nouveau logo, une carte de visite et un flyer à vos couleurs</li><li>Une demande de devis ou de rendez-vous en ligne</li>
<li>Les obligations légales en règle (mentions légales, confidentialité)</li></ul></td></tr>
<tr><td style="padding:6px 26px 16px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef2ff;border-radius:12px"><tr>
<td style="padding:16px;text-align:center;width:50%"><div style="font-size:13px;color:#4338ca">Création du site</div><div style="font-size:26px;font-weight:bold;color:#1e1b4b">{e(st)}</div><div style="font-size:12px;color:#6b7280">une seule fois</div></td>
<td style="padding:16px;text-align:center;border-left:1px solid #c7d2fe"><div style="font-size:13px;color:#4338ca">Maintenance et mises à jour</div><div style="font-size:26px;font-weight:bold;color:#1e1b4b">{e(ab.replace(' par mois', ''))}</div><div style="font-size:12px;color:#6b7280">par mois</div></td></tr></table></td></tr>
<tr><td style="padding:0 26px 20px;font-size:15px;line-height:1.55">
<p style="margin:0 0 12px">Si vous voulez en parler, je suis joignable au {e(i['telephone'] or '…')}. Vous pouvez aussi simplement répondre à ce mail.</p>
<p style="margin:0">Bien cordialement,<br><b>{e(i['nom'] or '')}</b><br>{e(i['marque'] or '')}<br>{e(i['adresse'] or '')}<br>{e(i['telephone'] or '')}{' · ' + e(i['email']) if i['email'] else ''}</p></td></tr>
<tr><td style="padding:12px 26px;background:#f9fafb;font-size:12px;color:#6b7280">{e(STOP)}</td></tr>
</table></td></tr></table></body></html>"""
    texte = "\n".join([
        "Bonjour,", "",
        f"Je suis {i['nom']}, {i['marque']}, à {m.get('ville') or ''}. {intro}", "",
        f"Votre nouveau site est prêt à être vu : {m['maquette']}",
        f"Votre site actuel : {site or 'aucun site trouvé'}", "",
        f"L'audit complet : {a['note']}/100, {len(a['points'])} point(s) à corriger",
        *[f"- [{GRAVITES[p['gravite']][2]}] {p['titre']} : {p['conseil']}" for p in a["points"]], "",
        f"Création du site : {st}, une seule fois. Maintenance et mises à jour : {ab}.", "",
        f"Si vous voulez en parler, je suis joignable au {i['telephone']}.", "",
        "Bien cordialement,", i["nom"], i["marque"], i["adresse"], f"{i['telephone']} · {i['email']}", "", STOP])
    return sujet, html, texte

def preparer(slug):
    """Margaux prépare le mail : audit fait si besoin, sujet gardé, fiche « mail prêt »."""
    m = fiche(slug)
    if not m:
        raise ValueError("maquette introuvable")
    if not m["audit"]:
        m = auditer(slug)
    sujet, html, texte = composer(slug)
    con = base()
    etat = m["etat"] if m["etat"] in ("envoyé", "répondu", "écarté") else "mail prêt"
    con.execute("UPDATE maquettes SET sujet=?, etat=? WHERE slug=?", (sujet, etat, slug)); con.commit(); con.close()
    journal("margaux", f"Mail complet prêt pour {m['nom']} (aperçu, liens, audit {m['note'] if m['note'] is not None else ''}/100, tarifs).", m["maquette"], "mail")
    return {"sujet": sujet, "html": html, "texte": texte}

def envoyer(slug, confirme=False):
    """Paul envoie, seulement sur clic du propriétaire et confirmation. Jamais deux fois, jamais à une adresse bloquée."""
    from . import expediteur
    if not confirme:
        raise ValueError("confirmation manquante")
    m = fiche(slug)
    if not m or not m.get("email"):
        raise ValueError("il faut l'adresse e-mail de l'entreprise")
    if m["etat"] == "envoyé":
        raise ValueError("déjà envoyé le " + (m["envoye_le"] or ""))
    con = db()
    try:
        if est_bloque(con, m["email"]):
            raise ValueError("cette adresse a demandé à ne plus être contactée")
    finally:
        con.close()
    c = config()
    sujet, html, texte = composer(slug, c)
    expediteur.envoyer_message(c, m["email"], sujet, texte, html=html)
    con = base()
    con.execute("UPDATE maquettes SET etat='envoyé', envoye_le=?, sujet=? WHERE slug=?", (maintenant().isoformat(timespec="seconds"), sujet, slug))
    con.commit(); con.close()
    journal("paul", f"Mail complet envoyé à {m['nom']} ({m['email']}).", m["maquette"], "envoi")
    return fiche(slug)

def resume():
    L = liste()
    par = {}
    for m in L:
        par[m["etat"]] = par.get(m["etat"], 0) + 1
    return {"total": len(L), "etats": par, "audits": etat_audits(), "catalogues": catalogues()}
