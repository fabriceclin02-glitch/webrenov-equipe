"""Les projets par secteur, les agents créés sur mesure et les tâches « à faire / fait »."""
import json, re, unicodedata
from .base import db, journal, maintenant, lire_json

def _a(nom, role, mission, couleur, visage):
    return dict(nom=nom, role=role, mission=mission, couleur=couleur, visage=visage)

# secteur -> (mots repères, ce que l'équipe prépare, agents conseillés, type de logiciel)
SECTEURS = {
 "Artisans du bâtiment": ("artisan électricien plombier couvreur menuisier maçon peintre chauffagiste",
    ["Simulateur de devis", "Assistant urgence", "Galerie de chantiers", "Relance des devis non signés"],
    [_a("Bastien", "Chiffreur", "Je prépare les devis et je suis ceux qui ne sont pas signés.", "#14b8a6", 5),
     _a("Lou", "Photographe de chantiers", "Je prépare la galerie des chantiers.", "#a855f7", 4)], "artisan"),
 "Achat-vente d'occasion": ("occasion dépôt-vente depot-vente rachat brocante cash",
    ["Logiciel de stock et de rachats", "Annonces des arrivages", "Étiquettes et prix"],
    [_a("Malik", "Gestionnaire de stock", "Je tiens le stock, les rachats et les ventes.", "#06b6d4", 2),
     _a("Jade", "Rédactrice d'annonces", "Je rédige les annonces des articles.", "#10b981", 1)], "achat-vente"),
 "Location": ("location loueur louer matériel véhicule",
    ["Logiciel de parc et réservations", "Suivi des retours", "Suivi des cautions"],
    [_a("Sami", "Responsable des réservations", "Je suis les réservations, les retours et les cautions.", "#3b82f6", 5)], "location"),
 "Agences immobilières": ("immobilier immobilière agence-immo mandat",
    ["Logiciel biens et mandats", "Suivi des acquéreurs", "Planning des visites"],
    [_a("Clara", "Assistante transaction", "Je suis les biens, les acquéreurs et les visites.", "#d946ef", 4)], "immobilier"),
 "Restaurants et cafés": ("restaurant pizzeria brasserie café cafe bistrot snack friterie traiteur",
    ["Logiciel réservations et menu", "Menu en ligne et QR code", "Commande à emporter", "Posts du plat du jour"],
    [_a("Rosa", "Maître d'hôtel", "Je suis les réservations et le menu.", "#0ea5e9", 4),
     _a("Enzo", "Community manager", "Je prépare les visuels pour les réseaux.", "#eab308", 6)], "restaurant"),
 "Commerces de proximité": ("commerce boutique boulangerie fleuriste épicerie librairie",
    ["Vitrine en ligne", "Visuels des nouveautés", "Cartes de fidélité"],
    [_a("Nora", "Animatrice commerciale", "Je prépare les offres et les visuels.", "#f43f5e", 1)], "achat-vente"),
 "Garages": ("garage carrosserie mécanique mecanique auto pneus",
    ["Prise de rendez-vous", "Devis et factures", "Rappels d'entretien"],
    [_a("Yanis", "Réceptionnaire", "Je prépare les rendez-vous et les devis.", "#64748b", 0)], "artisan"),
 "Gîtes et hébergements": ("gîte gite hôtel hotel camping chambres hébergement",
    ["Calendrier des disponibilités", "Livret d'accueil", "Visuels de saison"],
    [_a("Élise", "Hôtesse", "Je suis les disponibilités et l'accueil.", "#84cc16", 6)], "location"),
 "Santé, bien-être, beauté": ("coiffeur coiffure institut beauté beaute massage bien-être santé",
    ["Prise de rendez-vous", "Carte des prestations", "Cartes cadeaux"],
    [_a("Maya", "Assistante de rendez-vous", "Je prépare les rendez-vous et la carte des prestations.", "#fb7185", 1)], "artisan"),
 "Événementiel et associations": ("événement evenement association mariage dj festival club",
    ["Affiches et flyers", "Inscriptions", "Visuels d'annonce"],
    [_a("Tom", "Organisateur", "Je prépare les affiches et les annonces.", "#f97316", 5)], "location"),
 "Entrepreneurs et services": ("entreprise service consultant indépendant independant",
    ["Devis et factures", "Carte de visite", "Page de présentation"],
    [_a("Zoé", "Assistante de direction", "Je prépare les documents de l'entreprise.", "#6366f1", 4)], "artisan"),
}

def plat(t):
    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if not unicodedata.combining(c))

def secteur_de(texte):
    mots = set(re.findall(r"[a-z0-9\-]+", plat(texte)))
    for nom, (reperes, *_ ) in SECTEURS.items():
        if mots & set(plat(reperes).split()):
            return nom
    return "Entrepreneurs et services"

def schema(con):
    con.executescript("""
    CREATE TABLE IF NOT EXISTS projets(id INTEGER PRIMARY KEY, nom TEXT, secteur TEXT, etat TEXT DEFAULT 'en cours',
      agents TEXT, cree TEXT);
    CREATE TABLE IF NOT EXISTS agents_perso(id TEXT PRIMARY KEY, nom TEXT, role TEXT, mission TEXT, couleur TEXT, visage INTEGER, projet INTEGER);
    CREATE TABLE IF NOT EXISTS missions(id INTEGER PRIMARY KEY, agent TEXT, texte TEXT, etat TEXT DEFAULT 'a_faire',
      resultat TEXT, fichier TEXT, projet INTEGER, cree TEXT, fait_le TEXT);
    """)
    colonnes = {r[1] for r in con.execute("PRAGMA table_info(projets)")}
    for nom, genre in (("client", "TEXT"), ("notes", "TEXT"), ("budget", "TEXT"), ("maj", "TEXT")):
        if nom not in colonnes:
            con.execute(f"ALTER TABLE projets ADD COLUMN {nom} {genre}")
    return con

CHAMPS_CLIENT = ("nom", "contact", "email", "telephone", "adresse", "siret")
ETATS_PROJET = ("en cours", "en pause", "terminé", "archivé")

def _client(c):
    """Les informations de l'entreprise cliente : toutes facultatives."""
    return {k: str((c or {}).get(k) or "").strip()[:200] for k in CHAMPS_CLIENT}

def modifier_projet(n, champs):
    con = base_projets()
    p = con.execute("SELECT * FROM projets WHERE id=?", (n,)).fetchone()
    if not p:
        con.close(); raise ValueError("projet introuvable")
    nouveaux = {}
    if "nom" in champs and str(champs["nom"]).strip():
        nouveaux["nom"] = str(champs["nom"]).strip()[:80]
    if champs.get("etat") is not None:
        if champs["etat"] not in ETATS_PROJET:
            con.close(); raise ValueError("état inconnu")
        nouveaux["etat"] = champs["etat"]
    if "client" in champs:
        nouveaux["client"] = json.dumps(_client(champs["client"]), ensure_ascii=False)
    for k in ("notes", "budget"):
        if k in champs:
            nouveaux[k] = str(champs[k] or "").strip()[:4000]
    if nouveaux:
        nouveaux["maj"] = maintenant().isoformat(timespec="seconds")
        con.execute(f"UPDATE projets SET {', '.join(k + '=?' for k in nouveaux)} WHERE id=?", (*nouveaux.values(), n)); con.commit()
        journal("atlas", f"Projet « {nouveaux.get('nom', p['nom'])} » mis à jour{' : ' + nouveaux['etat'] if 'etat' in nouveaux else ''}.", action="reglage")
    con.close()

def base_projets():
    return schema(db())

def ident(nom):
    return re.sub(r"[^a-z0-9]+", "-", plat(nom)).strip("-")[:24] or "agent"

def agents_perso():
    con = base_projets()
    try:
        return {r["id"]: dict(nom=r["nom"], role=r["role"], mission=r["mission"], couleur=r["couleur"], visage=r["visage"],
                              reglages=dict(actif=True)) for r in con.execute("SELECT * FROM agents_perso ORDER BY rowid")}
    finally:
        con.close()

def creer_agent(nom, role, mission="", couleur="#8b5cf6", visage=0, projet=None, reserves=()):
    nom, role = (nom or "").strip()[:30], (role or "").strip()[:60]
    if not nom or not role:
        raise ValueError("il faut au moins un nom et un métier")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", couleur or ""):
        couleur = "#8b5cf6"
    k = ident(nom)
    con = base_projets()
    if k in reserves:
        raise ValueError("ce nom est déjà pris par un agent de base")
    if not con.execute("SELECT 1 FROM agents_perso WHERE id=?", (k,)).fetchone():
        con.execute("INSERT INTO agents_perso VALUES(?,?,?,?,?,?,?)",
                    (k, nom, role, (mission or f"Je m'occupe de : {role}.")[:300], couleur, int(visage) % 7, projet))
        con.commit()
        journal("atlas", f"Nouvel agent : {nom}, {role}.", action="projet")
    con.close()
    return k

def creer_mission(agent, texte, projet=None):
    texte = (texte or "").strip()[:500]
    if not texte:
        raise ValueError("la tâche est vide")
    con = base_projets()
    n = con.execute("INSERT INTO missions(agent,texte,projet,cree) VALUES(?,?,?,?)",
                    (agent, texte, projet, maintenant().isoformat(timespec="seconds"))).lastrowid
    con.commit(); con.close()
    journal(agent, f"Nouvelle tâche à faire : {texte}", action="mission_recue")
    return n

def finir_mission(n, resultat="fait", fichier=None):
    con = base_projets()
    m = con.execute("SELECT * FROM missions WHERE id=?", (n,)).fetchone()
    if not m or m["etat"] == "fait":
        con.close(); return False
    con.execute("UPDATE missions SET etat='fait', resultat=?, fichier=?, fait_le=? WHERE id=?",
                (resultat, fichier, maintenant().isoformat(timespec="seconds"), n))
    con.commit(); con.close()
    journal(m["agent"], f"Tâche terminée : {m['texte']}", url=None, action="mission")
    return True

def supprimer_mission(n):
    con = base_projets(); con.execute("DELETE FROM missions WHERE id=? AND etat='a_faire'", (n,)); con.commit(); con.close()

def missions():
    con = base_projets()
    try:
        return [dict(r) for r in con.execute("SELECT * FROM missions ORDER BY (etat='fait'), id DESC LIMIT 400")]
    finally:
        con.close()

def creer_projet(nom, secteur=None, reserves=(), client=None, notes="", budget="", avec_agents=True, silencieux=False):
    """Un projet : ses agents conseillés rejoignent l'équipe et chaque livrable devient une tâche à faire."""
    nom = (nom or "").strip()[:80]
    nom = nom[:1].upper() + nom[1:]
    if not nom:
        raise ValueError("il faut un nom de projet")
    secteur = secteur if secteur in SECTEURS else secteur_de(nom)
    _, livrables, conseilles, _ = SECTEURS[secteur]
    con = base_projets()
    n = con.execute("INSERT INTO projets(nom,secteur,agents,cree,client,notes,budget) VALUES(?,?,?,?,?,?,?)",
                    (nom, secteur, "[]", maintenant().isoformat(timespec="seconds"), json.dumps(_client(client), ensure_ascii=False),
                     str(notes or "")[:4000], str(budget or "")[:200])).lastrowid
    con.commit(); con.close()
    if not avec_agents:
        if silencieux:          # import en nombre : un seul message au journal, écrit par l'appelant
            return n
        journal("atlas", f"Projet « {nom} » enregistré ({secteur}).", action="projet")
        return n
    ids = [creer_agent(a["nom"], a["role"], a["mission"], a["couleur"], a["visage"], n, reserves) for a in conseilles]
    con = base_projets(); con.execute("UPDATE projets SET agents=? WHERE id=?", (json.dumps(ids), n)); con.commit(); con.close()
    journal("atlas", f"Projet « {nom} » créé ({secteur}) avec {', '.join(a['nom'] for a in conseilles)}.", action="projet")
    for i, l in enumerate(livrables):
        creer_mission(ids[i % len(ids)], f"{l} — {nom}", n)
    return n

def ajouter_au_projet(projet, agent):
    con = base_projets()
    p = con.execute("SELECT agents FROM projets WHERE id=?", (projet,)).fetchone()
    if p:
        L = lire_json(p["agents"], [])
        if agent not in L:
            con.execute("UPDATE projets SET agents=? WHERE id=?", (json.dumps(L + [agent]), projet)); con.commit()
    con.close()

def projets():
    con = base_projets()
    try:
        out = []
        for r in con.execute("SELECT * FROM projets ORDER BY id DESC"):
            p = dict(r); p["agents"] = lire_json(p["agents"], []); p["client"] = _client(lire_json(p.get("client"), {})); p["livrables"] = SECTEURS.get(p["secteur"], ("", [], [], ""))[1]
            p["a_faire"] = con.execute("SELECT COUNT(*) FROM missions WHERE projet=? AND etat='a_faire'", (p["id"],)).fetchone()[0]
            p["faites"] = con.execute("SELECT COUNT(*) FROM missions WHERE projet=? AND etat='fait'", (p["id"],)).fetchone()[0]
            p["logiciel"] = SECTEURS.get(p["secteur"], ("", [], [], "artisan"))[3]
            out.append(p)
        return out
    finally:
        con.close()

def catalogue():
    return [{"nom": n, "automatise": v[1], "agents": [f"{a['nom']} · {a['role']}" for a in v[2]]} for n, v in SECTEURS.items()]
