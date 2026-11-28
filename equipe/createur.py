"""Léo, le créateur : fabrique la maquette interactive à partir du vrai contenu du site."""
import json, html as H
from .base import db, journal, config, DOSSIERS, slug, lire_json, RACINE

MOD = RACINE / "equipe" / "modeles" / "maquette.html"
def villes_voisines():
    return [v.strip() for v in config().get("recherche", "villes", fallback="").split(",") if v.strip()][:9]

F = {
 "electricite": dict(metier="Électricité", c1="#2563eb", c2="#fbbf24", accroche="L'électricité pour",
   mots=["votre maison", "vos travaux", "votre sécurité", "votre confort"],
   a=["Installation électrique", "Rénovation / mise aux normes", "Tableau électrique", "Éclairage", "Borne de recharge"],
   b=["Maison", "Appartement", "Local professionnel", "Neuf"],
   urg=[("Ça disjoncte", "Débranchez les appareils de la pièce concernée puis réarmez une seule fois. Si ça recommence, n'insistez pas."),
        ("Une prise chauffe", "Coupez le disjoncteur du circuit et n'utilisez plus la prise jusqu'à l'intervention."),
        ("Plus de courant", "Vérifiez le disjoncteur général et demandez à vos voisins s'ils ont du courant (panne réseau possible).")],
   sec="Ne démontez jamais un tableau ou une prise vous-même : coupez le courant et appelez un électricien."),
 "chauffage": dict(metier="Chauffage · Plomberie", c1="#ea580c", c2="#38bdf8", accroche="Le confort pour",
   mots=["votre maison", "votre salle de bain", "votre chauffage", "vos économies"],
   a=["Chauffage / chaudière", "Pompe à chaleur", "Salle de bain", "Plomberie", "Entretien"],
   b=["Remplacement", "Installation neuve", "Rénovation", "Entretien annuel"],
   urg=[("Fuite d'eau", "Fermez le robinet d'arrivée d'eau général et coupez l'électricité si l'eau approche d'une prise."),
        ("Plus d'eau chaude", "Vérifiez que l'appareil est sous tension et notez le code erreur affiché."),
        ("Radiateurs froids", "Vérifiez la pression de l'installation (souvent entre 1 et 2 bars) et notez le code erreur éventuel.")],
   sec="En cas d'odeur de gaz : ne touchez à aucun interrupteur, aérez, sortez et appelez le numéro d'urgence gaz."),
 "solaire": dict(metier="Photovoltaïque", c1="#16a34a", c2="#facc15", accroche="Votre toit produit",
   mots=["votre électricité", "vos économies", "une énergie propre"],
   a=["Panneaux photovoltaïques", "Batterie / stockage", "Borne de recharge", "Entretien / SAV"],
   b=["Maison", "Bâtiment professionnel", "Agricole", "Extension"],
   urg=[("Production à zéro", "Regardez l'écran de l'onduleur et notez le code ou le voyant allumé."),
        ("Onduleur éteint", "Vérifiez le disjoncteur dédié au photovoltaïque dans votre tableau."),
        ("Production en baisse", "Comparez avec le même mois l'an dernier : un encrassement ou une ombre nouvelle peut l'expliquer.")],
   sec="Ne montez pas sur le toit et n'ouvrez pas l'onduleur : les panneaux restent sous tension en plein jour."),
 "menuiserie": dict(metier="Menuiserie · Fermetures", c1="#b45309", c2="#fcd34d", accroche="Des ouvertures pour",
   mots=["votre maison", "votre isolation", "votre sécurité", "votre style"],
   a=["Fenêtres", "Portes", "Volets", "Portail / clôture", "Porte de garage", "Stores"],
   b=["Remplacement", "Neuf", "Motorisation", "Réparation"],
   urg=[("Volet bloqué", "Ne forcez pas : coupez l'alimentation du volet et notez à quelle hauteur il s'est arrêté."),
        ("Porte qui ne ferme plus", "Vérifiez qu'aucun objet ne gêne et notez si la serrure ou les gonds sont en cause."),
        ("Vitre cassée", "Éloignez les enfants, protégez l'ouverture avec un carton ou une bâche et ne retirez pas les éclats à mains nues.")],
   sec="Ne démontez pas un moteur de volet ou de portail sous tension."),
 "couverture": dict(metier="Couverture · Toiture", c1="#b91c1c", c2="#f59e0b", accroche="Un toit solide pour",
   mots=["votre maison", "des années", "votre tranquillité"],
   a=["Réfection de toiture", "Zinguerie / gouttières", "Démoussage", "Charpente", "Velux", "Isolation"],
   b=["Maison", "Bâtiment", "Annexe / garage", "Neuf"],
   urg=[("Fuite au plafond", "Placez un récipient, protégez vos meubles et coupez l'électricité si l'eau approche d'un luminaire."),
        ("Tuiles envolées", "Photographiez le toit depuis le sol et éloignez-vous de la zone en cas de vent."),
        ("Gouttière qui déborde", "Notez l'endroit exact ; un nettoyage ou une pente à reprendre suffit souvent.")],
   sec="Ne montez jamais sur un toit mouillé ou sans protection : laissez faire un couvreur."),
 "maconnerie": dict(metier="Maçonnerie · Bâtiment", c1="#57534e", c2="#f97316", accroche="Bâtir pour",
   mots=["votre projet", "votre maison", "des années"],
   a=["Construction / extension", "Rénovation", "Façade", "Dalle / terrasse", "Isolation"],
   b=["Maison", "Bâtiment", "Extérieur", "Neuf"],
   urg=[("Fissure qui s'agrandit", "Photographiez-la avec un repère (une règle) et datez la photo pour suivre son évolution."),
        ("Infiltration d'eau", "Repérez d'où vient l'eau, protégez vos biens et aérez la pièce."),
        ("Mur abîmé après un choc", "Éloignez-vous si des éléments menacent de tomber et prévenez votre assurance.")],
   sec="En cas de doute sur la solidité d'un mur ou d'un plancher, n'y touchez pas et faites venir un professionnel."),
 "autre": dict(metier="Artisan", c1="#f97316", c2="#fbbf24", accroche="Un artisan pour",
   mots=["vos projets", "votre maison", "vos travaux"],
   a=["Nouveau projet", "Rénovation", "Entretien", "Réparation"],
   b=["Particulier", "Professionnel", "Collectivité"],
   urg=[("Un problème urgent", "Mettez-vous en sécurité, prenez une photo et notez ce que vous constatez."),
        ("Une panne", "Coupez l'alimentation de l'équipement concerné si c'est possible sans danger.")],
   sec="Ne prenez aucun risque : laissez faire un professionnel."),
}

ART = """<svg viewBox="0 0 400 300"><rect x="30" y="60" width="340" height="210" rx="18" fill="rgba(255,255,255,.07)"/>
<path d="M50 140 L200 50 L350 140" fill="none" stroke="{c1}" stroke-width="10" stroke-linejoin="round"/>
<rect x="90" y="150" width="70" height="60" rx="8" fill="{c2}" opacity=".9"><animate attributeName="opacity" values=".5;1;.5" dur="2.4s" repeatCount="indefinite"/></rect>
<rect x="240" y="150" width="70" height="120" rx="8" fill="{c1}" opacity=".85"/>
<circle cx="200" cy="110" r="14" fill="{c2}"><animate attributeName="r" values="12;18;12" dur="2s" repeatCount="indefinite"/></circle></svg>"""

def creer(p, reglages=None):
    c = config(); r = reglages or {}
    fam = F.get(p["famille"] or "autre", F["autre"])
    infos = lire_json(p["infos"], {})
    svc = [(s, "Étude, devis clair et réalisation par l'équipe.") for s in infos.get("services", [])[:6]]
    if len(svc) < 3:
        svc = [(a, "Étude, devis clair et réalisation par l'équipe.") for a in fam["a"][:6]]
    d = dict(nom=p["nom"] or p["domaine"], ville=p["ville"] or "", tel=p["tel"] or "", email=p["email"], adresse="",
             metier=fam["metier"], c1=r.get("couleur1") or fam["c1"], c2=r.get("couleur2") or fam["c2"],
             accroche=fam["accroche"], mots=fam["mots"],
             lead=f"{p['nom'] or p['domaine']} vous accompagne{(' à ' + p['ville']) if p['ville'] else ''} : "
                  + ", ".join(x.lower() for x in fam["a"][:4]) + ". Un devis clair, un interlocuteur joignable.",
             art=ART.format(**fam), outil=dict(a=fam["a"], b=fam["b"]), services=svc,
             svcTitre="Ce que nous faisons pour vous.", urgence=fam["urg"], securite=fam["sec"],
             villes=([p["ville"]] if p["ville"] else []) + [v for v in villes_voisines() if v != p["ville"]][:7])
    t = MOD.read_text(encoding="utf-8")
    marque = c.get("identite", "marque")
    rem = {"__TITRE__": H.escape(f"{d['nom']} — {fam['metier']}"), "__DOMAINE__": H.escape(p["domaine"]),
           "__NOM_AUTEUR__": H.escape(c.get("identite", "nom")), "__MARQUE__": H.escape(marque),
           "__MARQUE_MAJ__": H.escape(marque.upper()), "__TEL_AUTEUR__": H.escape(c.get("identite", "telephone")),
           "__DONNEES__": json.dumps(d, ensure_ascii=False).replace("</", "<\\/")}
    for k, v in rem.items():
        t = t.replace(k, v)
    dos = DOSSIERS / slug(d["nom"]); dos.mkdir(exist_ok=True)
    f = dos / f"{slug(d['nom'])}-maquette.html"
    f.write_text(t, encoding="utf-8")
    return f

def tourner(reglages=None, max_n=2):
    con = db(); n = 0
    for p in con.execute("SELECT * FROM prospects WHERE etat='verifie' LIMIT ?", (max_n,)).fetchall():
        try:
            f = creer(p, reglages)
            con.execute("UPDATE prospects SET etat='maquette', maquette=? WHERE url=?", (str(f), p["url"])); con.commit()
            journal("Léo", f"Maquette prête pour {p['nom']} (outil 3 clics, assistant urgence, logo, mobile).", p["url"], "maquette"); n += 1
        except Exception as e:
            con.execute("UPDATE prospects SET etat='erreur', raison=? WHERE url=?", (f"maquette : {e}", p["url"])); con.commit()
            journal("Léo", f"Échec maquette {p['nom']} : {e}", p["url"], "erreur")
    return n
