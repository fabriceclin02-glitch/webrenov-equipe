"""
Modèle de maquette 2026 (templates/modele_2026.html) : vidéo en fond d'accueil, photos animées,
apparitions au défilement, galerie avec visionneuse, plan d'accès, WhatsApp, barre d'actions sur téléphone.

`construire(prospect, contenu, images)` renvoie la page HTML complète.
Les textes dépendent de la « famille » du métier (service, table, commerce, séjour).
"""
from . import logo as logo_futur
import os, re, json, hashlib
import html as h
from urllib.parse import quote

ICI = os.path.dirname(os.path.abspath(__file__))
MODELE = os.path.join(ICI, "modele.html")
VIDEOS = os.path.join(ICI, "videos.json")

# ─── Métiers du tourisme (ajoutés aux textes par métier du générateur) ───────
CONTENUS_TOURISME = {
    "hôtel": {
        "accroches": ["Votre séjour commence ici", "Le confort, tout simplement"],
        "description": "Des chambres confortables et un accueil attentionné, pour une nuit ou pour la semaine.",
        "services": [("Les chambres", "Literie de qualité, calme et confort : tout pour bien se reposer."),
                     ("Le petit-déjeuner", "Un petit-déjeuner complet pour bien commencer la journée."),
                     ("Séjours et groupes", "Week-ends, déplacements professionnels, groupes : une formule pour chaque séjour.")],
        "couleur": "#9a6b2f"},
    "camping": {
        "accroches": ["Vos vacances au grand air", "La nature pour voisine"],
        "description": "Emplacements, locations et services pour des vacances simples et conviviales.",
        "services": [("Emplacements", "Pour tentes, caravanes et camping-cars, au calme et au vert."),
                     ("Locations", "Des hébergements tout équipés, prêts à vous accueillir."),
                     ("Sur place", "Des services pratiques et nos bons plans pour découvrir les environs.")],
        "couleur": "#2f7d4f"},
    "gîte": {
        "accroches": ["Votre maison de vacances", "Posez vos valises"],
        "description": "Un hébergement tout équipé, pour un week-end ou une semaine entre proches.",
        "services": [("Le gîte", "Des pièces à vivre confortables et une cuisine équipée, comme à la maison."),
                     ("Les extérieurs", "Un coin de verdure pour les repas, les jeux et la détente."),
                     ("Aux alentours", "Balades, visites et bonnes adresses à quelques minutes.")],
        "couleur": "#a65a2e"},
    "chambres d'hôtes": {
        "accroches": ["Comme chez des amis", "Une nuit, un accueil, un souvenir"],
        "description": "Des chambres de charme et un accueil chaleureux, pour une étape ou un séjour.",
        "services": [("Les chambres", "Des chambres soignées, au calme, pour un vrai repos."),
                     ("Le petit-déjeuner", "Servi chaque matin, avec des produits choisis."),
                     ("La région", "Nos conseils pour vos visites, vos balades et vos bonnes tables.")],
        "couleur": "#8b4f6f"},
    "location de vacances": {
        "accroches": ["Votre pied-à-terre pour les vacances", "Posez vos valises"],
        "description": "Un logement tout équipé, pour un week-end ou une semaine entre proches.",
        "services": [("Le logement", "Des pièces à vivre confortables et une cuisine équipée, comme à la maison."),
                     ("Le confort", "Literie soignée, linge et équipements : il ne manque rien."),
                     ("Aux alentours", "Balades, visites et bonnes adresses à quelques minutes.")],
        "couleur": "#a65a2e"},
}
ALIAS_MEDIAS = {"location de vacances": "gîte"}     # mêmes photos et vidéos

FAMILLE_DE = {"restaurant": "table", "boulangerie": "table", "coiffeur": "commerce", "fleuriste": "commerce",
              "pharmacie": "commerce", "hôtel": "séjour", "gîte": "séjour", "location de vacances": "séjour", "chambres d'hôtes": "séjour", "camping": "séjour"}

FAMILLES = {
    "service": {
        "police": ("Archivo:ital,wght@0,500..800;1,500..800", "'Archivo'"),
        "nav": [("Prestations", "#prestations"), ("Réalisations", "#photos"), ("Avis", "#avis"), ("Contact", "#contact")],
        "sur_services": "Nos prestations", "titre_services": "Ce que nous faisons <em>pour vous</em>",
        "cta_tel": "Appeler maintenant", "cta_decouvrir": "Nos prestations", "cta_contact": "Demander un devis",
        "promesse": "✅ Devis gratuit, réponse rapide",
        "sur_story": "Votre artisan", "titre_story": "Un travail soigné, <em>près de chez vous</em>",
        "story": "{nom} intervient à {ville} et dans les environs. Un interlocuteur unique, des délais tenus et un travail propre : c'est ce que nos clients retiennent.",
        "atouts": ["Devis clair avant de commencer", "Intervention à {ville} et alentours", "Travail garanti, chantier laissé propre"],
        "pastille": "et ses environs", "titre_galerie": "Nos réalisations <em>en images</em>",
        "citation": "Le travail bien fait, ça se voit",
        "sur_contact": "Contact", "titre_contact": "Parlons de <em>votre projet</em>",
        "titre_horaires": "Horaires", "horaires": [("Lundi — Vendredi", "8h00 — 18h00"), ("Samedi", "Sur rendez-vous"), ("Dimanche", "Fermé")],
        "form_message": "Décrivez vos travaux en quelques mots", "form_bouton": "Demander mon devis gratuit",
        "avis": [("Travail sérieux et rapide, devis respecté à l'euro près. Je recommande.", "Exemple d'avis · un client de {ville}"),
                 ("Très bon contact, chantier propre et dans les temps.", "Exemple d'avis · une cliente"),
                 ("Réactif et de bon conseil. Nous referons appel à lui.", "Exemple d'avis · un client")]},
    "table": {
        "police": ("Fraunces:ital,opsz,wght@0,9..144,400..700;1,9..144,400..700", "'Fraunces'"),
        "nav": [("La carte", "#prestations"), ("Photos", "#photos"), ("Avis", "#avis"), ("Venir", "#contact")],
        "sur_services": "À la carte", "titre_services": "Le goût des <em>bonnes choses</em>",
        "cta_tel": "Réserver par téléphone", "cta_decouvrir": "Voir la carte", "cta_contact": "Réserver",
        "promesse": "🍽 Fait maison, produits choisis",
        "sur_story": "La maison", "titre_story": "Une adresse où l'on <em>revient</em>",
        "story": "{nom} vous accueille à {ville}. Des produits choisis, une préparation maison et un accueil souriant : venez en juger par vous-même.",
        "atouts": ["Produits frais et de saison", "Accueil chaleureux", "Sur place ou à emporter"],
        "pastille": "une adresse gourmande", "titre_galerie": "Un avant-goût <em>en images</em>",
        "citation": "Ici, on prend le temps de bien faire",
        "sur_contact": "Nous trouver", "titre_contact": "Passez nous <em>voir</em>",
        "titre_horaires": "Horaires", "horaires": [("Mardi — Samedi", "12h — 14h · 19h — 22h"), ("Dimanche", "12h — 14h"), ("Lundi", "Fermé")],
        "form_message": "Date, heure et nombre de personnes", "form_bouton": "Envoyer ma demande",
        "avis": [("Un régal du début à la fin, et un accueil adorable.", "Exemple d'avis · un client de {ville}"),
                 ("Notre adresse préférée du secteur. Tout est bon.", "Exemple d'avis · une cliente"),
                 ("Produits de qualité, prix corrects. On reviendra.", "Exemple d'avis · un client")]},
    "commerce": {
        "police": ("Fraunces:ital,opsz,wght@0,9..144,400..700;1,9..144,400..700", "'Fraunces'"),
        "nav": [("Prestations", "#prestations"), ("Photos", "#photos"), ("Avis", "#avis"), ("Venir", "#contact")],
        "sur_services": "Nos prestations", "titre_services": "Tout ce qu'il vous faut, <em>au même endroit</em>",
        "cta_tel": "Appeler", "cta_decouvrir": "Nos prestations", "cta_contact": "Prendre rendez-vous",
        "promesse": "💬 Conseil personnalisé",
        "sur_story": "La boutique", "titre_story": "Le conseil <em>en plus</em>",
        "story": "{nom} vous accueille à {ville}. Une équipe à l'écoute, des conseils sincères et le souci du détail, à chaque visite.",
        "atouts": ["Une équipe à votre écoute", "Avec ou sans rendez-vous", "Au cœur de {ville}"],
        "pastille": "votre commerce de proximité", "titre_galerie": "La boutique <em>en images</em>",
        "citation": "Bien conseillé, on revient toujours",
        "sur_contact": "Nous trouver", "titre_contact": "Passez nous <em>voir</em>",
        "titre_horaires": "Horaires", "horaires": [("Mardi — Vendredi", "9h00 — 19h00"), ("Samedi", "9h00 — 17h00"), ("Dimanche — Lundi", "Fermé")],
        "form_message": "Votre demande", "form_bouton": "Envoyer",
        "avis": [("Toujours bien accueillie et bien conseillée. Merci !", "Exemple d'avis · une cliente de {ville}"),
                 ("Du travail soigné et une équipe très agréable.", "Exemple d'avis · un client"),
                 ("Je ne vais plus ailleurs. Je recommande les yeux fermés.", "Exemple d'avis · une cliente")]},
    "séjour": {
        "police": ("Fraunces:ital,opsz,wght@0,9..144,400..700;1,9..144,400..700", "'Fraunces'"),
        "nav": [("Le lieu", "#prestations"), ("Photos", "#photos"), ("Avis", "#avis"), ("Réserver", "#contact")],
        "sur_services": "Le lieu", "titre_services": "Tout pour un séjour <em>réussi</em>",
        "cta_tel": "Réserver par téléphone", "cta_decouvrir": "Découvrir le lieu", "cta_contact": "Vérifier les disponibilités",
        "promesse": "🗓 Réservation directe, sans intermédiaire",
        "sur_story": "Bienvenue", "titre_story": "Un endroit où l'on se sent <em>bien</em>",
        "story": "{nom} vous accueille à {ville}. Le calme, le confort et un accueil attentionné : tout est prêt pour votre séjour.",
        "atouts": ["Réservation en direct, au meilleur prix", "Accueil personnalisé à l'arrivée", "Idéal pour découvrir {ville} et sa région"],
        "pastille": "et sa région", "titre_galerie": "Le lieu <em>en images</em>",
        "citation": "On arrive en visiteur, on repart en habitué",
        "sur_contact": "Réserver", "titre_contact": "Réservez <em>en direct</em>",
        "titre_horaires": "Votre séjour", "horaires": [("Arrivée", "À partir de 16h"), ("Départ", "Avant 10h"), ("Ouverture", "Toute l'année")],
        "form_message": "Dates souhaitées et nombre de personnes", "form_bouton": "Demander les disponibilités",
        "avis": [("Un endroit charmant, très propre, et des hôtes aux petits soins.", "Exemple d'avis · un séjour de 3 nuits"),
                 ("Tout était parfait : le calme, le confort, l'accueil.", "Exemple d'avis · un week-end en famille"),
                 ("Nous reviendrons, c'est certain. Merci pour tout !", "Exemple d'avis · un couple de passage")]},
}

SVG_WA = ('<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15'
          '-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059'
          '-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52'
          '-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372'
          '-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625'
          '.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347'
          'm-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26'
          'c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.437 9.884-9.885 9.884'
          'm8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654'
          'a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z"/></svg>')


def _graine(nom: str) -> int:
    return int(hashlib.sha1((nom or "").encode("utf-8")).hexdigest()[:8], 16)


def _taille(url: str, largeur: int, hauteur: int) -> str:
    """Même photo Unsplash, à une autre taille."""
    return re.sub(r"h=\d+", f"h={hauteur}", re.sub(r"w=\d+", f"w={largeur}", url or ""))


def _videos(secteur: str, nom: str) -> list:
    try:
        with open(VIDEOS, encoding="utf-8") as f:
            toutes = json.load(f)
    except Exception:
        return []
    cle = ALIAS_MEDIAS.get(secteur, secteur)
    ids = toutes[cle] if cle in toutes else toutes.get("artisan", [])   # liste vide = pas de vidéo pour ce métier
    if not ids:
        return []
    d = _graine(nom) % len(ids)
    return [f"https://assets.mixkit.co/videos/{i}/{i}-720.mp4" for i in ids[d:] + ids[:d]]


def _resume(texte: str, maximum: int = 430) -> str:
    """Coupe un texte long à la fin d'une phrase."""
    texte = re.sub(r"\s+", " ", texte or "").strip()
    if len(texte) <= maximum:
        return texte
    coupe = texte[:maximum]
    fin = max(coupe.rfind(". "), coupe.rfind("! "), coupe.rfind("? "))
    return coupe[:fin + 1] if fin > 120 else coupe.rsplit(" ", 1)[0] + "…"


def lien_whatsapp(telephone: str, message: str = "Bonjour, je vous contacte depuis votre site internet.") -> str:
    """Lien WhatsApp pour un numéro de portable français ; '' sinon (on n'invente pas un WhatsApp sur un fixe)."""
    chiffres = re.sub(r"\D", "", telephone or "")
    if chiffres.startswith("33"):
        chiffres = "0" + chiffres[2:]
    if len(chiffres) == 10 and chiffres[:2] in ("06", "07"):
        return f"https://wa.me/33{chiffres[1:]}?text={quote(message)}"
    return ""


# ─── Sous-métiers de la restauration (type précis de la fiche touristique) ───
CONTENUS_TOURISME.update({
    "brasserie": {"accroches": ["Une adresse où l'on se retrouve", "Bonne table, bonne ambiance"],
                  "description": "", "services": [("La carte", ""), ("Le bar", ""), ("Réserver", "")], "couleur": "#b7791f"},
    "restauration rapide": {"accroches": ["Bon, rapide et à deux pas", "Une petite faim ?"],
                            "description": "", "services": [("La carte", ""), ("À emporter", ""), ("Commander", "")], "couleur": "#dc2626"},
    "pizzeria": {"accroches": ["La pizza comme on l'aime", "Une envie de pizza ?"],
                 "description": "", "services": [("Les pizzas", ""), ("Sur place", ""), ("Commander", "")], "couleur": "#c2410c"},
})
FAMILLE_DE.update({"brasserie": "table", "restauration rapide": "table", "pizzeria": "table", "institut de beauté": "commerce"})
CONTENUS_TOURISME.update({
    "institut de beauté": {"accroches": ["Prenez soin de vous", "Un moment pour vous"], "description": "",
                           "services": [("Les soins", ""), ("Prendre rendez-vous", ""), ("L'institut", "")], "couleur": "#be185d"},
    "couvreur": {"accroches": ["Votre toiture entre de bonnes mains", "Un toit solide, l'esprit tranquille"], "description": "",
                 "services": [("Couverture", ""), ("Demande de devis", ""), ("Votre secteur", "")], "couleur": "#475569"},
})
ALIAS_MEDIAS.update({"institut de beauté": "coiffeur", "couvreur": "maçon"})
CONTENUS_TOURISME.update({
    "boutique": {"accroches": ["Votre boutique, à portée de clic", "Bienvenue dans la boutique"], "description": "", "services": [("Nos produits", ""), ("Nous trouver", ""), ("Nous contacter", "")], "couleur": "#be123c"},
    "producteur": {"accroches": ["Le goût du terroir", "Des produits d'ici"], "description": "", "services": [("Nos produits", ""), ("Où nous trouver", ""), ("Commander", "")], "couleur": "#4d7c0f"},
    "activités": {"accroches": ["Vivez un moment à partager", "Des activités pour tous"], "description": "", "services": [("Nos activités", ""), ("Réserver", ""), ("Venir nous voir", "")], "couleur": "#0369a1"},
})
FAMILLE_DE.update({"boutique": "commerce", "producteur": "commerce", "activités": "commerce"})
for _f in FAMILLES.values():      # texte de secours sans affirmation (l'ancien parlait de « délais tenus », « produits frais »…)
    _f["story"] = "Bienvenue chez {nom}, à {ville}. Retrouvez ici tout ce qu'il faut savoir pour nous contacter et venir nous voir."

# Étapes et questions : rien d'affirmé sur l'établissement qu'on ne sache pas (pas de « devis gratuit », pas d'horaires inventés).
ETAPES = {
    "service": ("Comment ça marche", "Simple et <em>rapide</em>", [
        ("Vous nous contactez", "Par téléphone, WhatsApp ou via le formulaire : décrivez votre besoin en quelques mots."),
        ("On en parle", "Nous faisons le point ensemble sur votre demande."),
        ("Nous intervenons", "Aux conditions convenues ensemble, rien ne commence sans votre accord.")]),
    "table": ("Votre visite", "Venir chez nous, <em>c'est simple</em>", [
        ("Appelez-nous", "Un appel ou un message suffit pour toute question ou réservation."),
        ("Trouvez-nous", "L'adresse, le plan et l'itinéraire sont sur la page Contact."),
        ("Profitez", "Il ne vous reste plus qu'à passer à table.")]),
    "commerce": ("Votre visite", "Venir nous voir, <em>c'est simple</em>", [
        ("Appelez-nous", "Un appel ou un message pour toute question."),
        ("Trouvez-nous", "L'adresse, le plan et l'itinéraire sont sur la page Contact."),
        ("Passez nous voir", "Nous serons ravis de vous accueillir.")]),
    "séjour": ("Réserver", "Votre séjour <em>en trois étapes</em>", [
        ("Choisissez vos dates", "Indiquez vos dates et le nombre de personnes."),
        ("Contactez-nous en direct", "Par téléphone, WhatsApp ou via le formulaire."),
        ("Profitez", "Il ne vous reste plus qu'à préparer vos valises.")]),
}
NEUTRES = {   # cartes quand la fiche ne dit rien : elles décrivent ce que la page présentera, pas l'établissement
    "service": [("Vos prestations", "Chaque service présenté clairement, avec vos réalisations en photos."),
                ("Demande de devis", "Vos clients décrivent leur besoin et vous contactent en un geste."),
                ("Votre secteur", "Les communes où vous intervenez, pour être trouvé sur Google.")],
    "table": [("La carte", "Vos plats, vos formules et vos prix, toujours à jour."),
              ("Réservations", "Vos clients vous appellent ou vous écrivent en un geste."),
              ("L'ambiance", "Votre salle, votre terrasse, vos soirées en photos.")],
    "commerce": [("Produits et services", "Ce que vous proposez, présenté clairement."),
                 ("Rendez-vous", "Vos clients vous contactent en un geste."),
                 ("Nouveautés", "Vos actualités et vos offres du moment.")],
    "séjour": [("Les hébergements", "Chambres, équipements, capacité : tout est présenté clairement."),
               ("Les disponibilités", "Vos visiteurs vous contactent en direct pour réserver."),
               ("La région", "Vos conseils de balades, de visites et de bonnes adresses.")],
}
TYPES_SCHEMA = {"restaurant": "Restaurant", "brasserie": "BarOrPub", "restauration rapide": "FastFoodRestaurant", "pizzeria": "Restaurant",
                "boulangerie": "Bakery", "coiffeur": "HairSalon", "fleuriste": "Florist",
                "pharmacie": "Pharmacy", "garage automobile": "AutoRepair", "plombier": "Plumber", "electricien": "Electrician",
                "peintre en bâtiment": "HousePainter", "maçon": "GeneralContractor", "menuisier": "HomeAndConstructionBusiness",
                "hôtel": "Hotel", "camping": "Campground", "gîte": "LodgingBusiness", "chambres d'hôtes": "BedAndBreakfast",
                "location de vacances": "LodgingBusiness"}
JOURS_ORDRE = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
EQUIP_SANS_INTERET = {"Chauffage", "Four", "Congélateur", "Réfrigérateur", "Télévision", "Micro-ondes", "Cafetière", "Bouilloire",
                      "Grille-pain", "Fer à repasser", "Sèche-cheveux", "Plaques de cuisson"}


def _faits(fiche: dict, cle_fam: str) -> list:
    """Points forts tirés des données officielles de la fiche : classement, capacité, équipements notables."""
    faits = [c if re.search(r"[a-z]", c.split()[0]) else f"Classement : {c}" for c in fiche.get("classe", [])[:2]]
    try:
        n = int(float(fiche.get("capacite") or 0))
    except ValueError:
        n = 0
    if n:
        faits.append(f"Jusqu'à {n} personnes" if cle_fam == "séjour" else f"{n} places")
    faits += [x for x in fiche.get("equip", []) if x not in EQUIP_SANS_INTERET][:4]
    return faits[:6]


def _horaires_fiche(fiche: dict) -> list:
    """Horaires publiés sur la fiche, encore valables aujourd'hui. Rien d'inventé : liste vide sinon."""
    from datetime import date
    auj = date.today().isoformat()
    lignes = {}
    for jours, ouvre, ferme, du, au in fiche.get("horaires", []):
        if (au and au < auj) or (du and du > auj) or not jours or not ouvre:
            continue
        cle = " · ".join(j.capitalize() for j in sorted(set(jours), key=JOURS_ORDRE.index) if j in JOURS_ORDRE)
        lignes.setdefault(cle, []).append(f"{ouvre.replace(':', 'h')} — {ferme.replace(':', 'h')}")
    return [(j, " / ".join(dict.fromkeys(v))) for j, v in lignes.items()][:7]


def _faq(cle_fam: str, ville: str, a_wa: bool, a_horaires: bool) -> list:
    moyen = "par téléphone ou sur WhatsApp" if a_wa else "par téléphone"
    q = [("Comment nous contacter ?", f"Le plus simple est de nous joindre {moyen} : les boutons sont en haut de chaque page."),
         ("Où nous trouver ?", f"À {ville} : l'adresse, le plan et l'itinéraire sont sur la page Contact."),
         ("Quels sont vos horaires ?", "Ils sont indiqués sur la page Contact." if a_horaires else "Appelez-nous, nous vous les indiquerons.")]
    if cle_fam == "séjour":
        q.insert(0, ("Comment réserver ?", f"Directement auprès de nous, {moyen} ou via le formulaire."))
    elif cle_fam == "table":
        q.insert(0, ("Comment réserver une table ?", f"Un simple appel suffit, {moyen}."))
    return q


def _hd(url: str, largeur: int, hauteur: int, qualite: int = 80) -> str:
    """Même photo Unsplash, à une autre taille et en meilleure qualité (les photos du client restent telles quelles)."""
    if "images.unsplash.com" not in (url or ""):
        return url or ""
    u = re.sub(r"h=\d+", f"h={hauteur}", re.sub(r"w=\d+", f"w={largeur}", url))
    return re.sub(r"q=\d+", f"q={qualite}", u)


def _img(url: str, largeur: int, hauteur: int, alt: str = "", par: str = "") -> str:
    """Balise <img> nette sur écran classique et sur écran haute densité."""
    if "images.unsplash.com" in (url or ""):
        src, grand = _hd(url, largeur, hauteur), _hd(url, largeur * 2, hauteur * 2, 70)
        jeu = f' srcset="{src} {largeur}w, {grand} {largeur * 2}w" sizes="(max-width:960px) 100vw, 50vw"'
    else:
        src, jeu = url, ""
    return f'<img src="{src}"{jeu} alt="{h.escape(alt)}" loading="lazy"{par}>'


def _section_offre(agence: dict, nom: str, agence_contact: str) -> str:
    """Bloc de commande, avec les seuls tarifs, lien et numéro saisis par l'utilisateur. Rien s'il n'a pas indiqué de prix."""
    e = h.escape
    prix = (agence.get("prix_creation") or "").strip()
    if not prix:
        return ""
    abo = (agence.get("prix_mensuel") or "").strip()
    lien = (agence.get("lien_paiement") or "").strip()
    tel = (agence.get("telephone") or "").strip()
    chiffres = re.sub(r"\D", "", tel)
    tarif = f"{e(prix)} € à la commande." + (f" Abonnement : {e(abo)} € par mois pour l'hébergement et la maintenance." if abo else "")
    bouton = (f'<a href="{e(lien)}" class="btn btn-c btn-pay" target="_blank" rel="noopener">Oui, je veux ce site — {e(prix)} €</a>'
              if lien.startswith("https://") else "")
    appel = (f'<p style="margin-top:22px;display:flex;gap:12px;justify-content:center;flex-wrap:wrap">'
             f'<a href="tel:{chiffres}" class="btn btn-g">📞 {e(tel)}</a></p>') if chiffres else ""
    return f"""<section class="sec offre"><div class="aurora"><b></b><b></b></div><div class="wrap">
    <span class="chip"><i></i>Notre tarif</span>
    <h2>Ce site peut être <em>le vôtre</em>.</h2>
    <p class="lead" style="margin-inline:auto">Cette maquette n'est que la première étape. Après votre commande, nous construisons votre site complet : votre logo, vos couleurs, vos photos et toutes les informations de votre établissement. {tarif}</p>
    {bouton}{appel}
    <small>Une question avant de commander ? {agence_contact}</small></div></section>"""


def construire(prospect: dict, contenu: dict, images: dict, agence: dict = None, final: dict = None) -> str:
    """Page complète. Sans `final` : maquette de démonstration. Avec `final` : site livré au client
    (ses photos, son logo, ses textes, référencement), sans bandeau, sans avis d'exemple, sans offre.
    Règle (nov. 2026) : n'afficher sur l'établissement que ce qui vient de sa fiche ou du client lui-même."""
    with open(MODELE, encoding="utf-8") as f:
        page = f.read()
    final = final or None
    nom = re.split(r"\s*Connu sous\s*:", prospect.get("nom") or "")[0].strip() or "Votre entreprise"
    secteur = (prospect.get("secteur") or "artisan").lower()
    ville = prospect.get("ville") or "votre ville"
    tel = (prospect.get("telephone") or "").strip()
    adresse = (prospect.get("adresse") or "").strip() or ville
    cle_fam = FAMILLE_DE.get(secteur, "service")
    fam = FAMILLES[cle_fam]
    fiche = prospect.get("fiche") or {}
    if isinstance(fiche, str):
        try:
            fiche = json.loads(fiche)
        except Exception:
            fiche = {}
    red = fiche.get("redaction") if isinstance(fiche.get("redaction"), dict) and fiche["redaction"].get("ok") else {}
    e = h.escape
    f_ = lambda s: e(s.format(nom=nom, ville=ville))

    couleur = prospect.get("couleur") or "#2563eb"
    if couleur.lower() == "#2563eb":
        couleur = contenu.get("couleur", "#b45309")
    if final and final.get("couleur"):
        couleur = final["couleur"]

    chiffres = re.sub(r"\D", "", tel)
    tel_href = f"tel:{chiffres}" if chiffres else "#contact"
    wa = lien_whatsapp(tel)
    photo_fiche = fiche.get("photo") if str(fiche.get("photo", "")).startswith("https://") else ""

    # ── Images : celles du client (site final) d'abord, sinon les photos HD d'exemple du métier ──
    stock = [images.get(k, "") for k in ("hero", "prod1", "prod2", "prod3", "story", "gal3",
                                          "gal1", "gal2", "gal4", "gal5", "gal6")]
    clientes = list((final or {}).get("photos") or [])
    pool = [p for p in clientes + stock if p]
    hero_img = pool[0] if pool else ""
    cartes_img = (pool[1:4] + stock[1:4])[:3]
    story_img = (pool[4] if len(pool) > 4 else stock[4])
    story2_img = pool[5] if len(pool) > 5 else stock[5]
    galerie_img = (clientes[:9] if len(clientes) >= 4 else [images.get(f"gal{i}", "") for i in range(1, 7)])
    if photo_fiche and not clientes:
        galerie_img = [photo_fiche] + galerie_img[:5]      # la vraie photo de l'établissement ouvre la galerie

    videos = [] if clientes else _videos(secteur, nom)
    hero = f'<div class="ph" style="background-image:url(\'{_hd(hero_img, 2400, 1500)}\')"></div>'
    if videos:
        hero += f'<video muted loop playsinline preload="none" data-src="{videos[0]}"></video>'
    bande_img = pool[6] if len(pool) > 6 else stock[7]
    bande = f'<div class="fond" style="background-image:url(\'{_hd(bande_img, 2000, 1200)}\')"></div>'
    if len(videos) > 1:
        bande += f'<video muted loop playsinline preload="none" data-src="{videos[1]}"></video>'
    photo_reelle = (f'<figure class="reelle"><img src="{e(photo_fiche)}" alt="{e(nom)}"><figcaption>{e(nom)}</figcaption></figure>'
                    if photo_fiche and not clientes else "")

    # ── Textes : client > fiche (rédigée et contrôlée) > formulations neutres ──
    services = list((final or {}).get("services") or []) or [tuple(x) for x in red.get("prestations", [])]
    neutres = NEUTRES[cle_fam]
    services = (services + neutres[len(services):])[:3]
    cartes = "".join(
        f'<article class="carte rv" style="--d:{i * .12:.2f}s">{_img(u, 1100 if i == 0 else 900, 1300 if i == 0 else 700, t)}'
        f'<span class="num">0{i + 1}</span><div class="txt"><h3>{e(t)}</h3>{f"<p>{e(d)}</p>" if d else ""}</div></article>'
        for i, ((t, d), u) in enumerate(zip(services, cartes_img)))
    galerie = "".join(
        f'<button type="button" class="rv" style="--d:{i * .06:.2f}s" data-grand="{_hd(u, 2400, 1600)}" aria-label="Agrandir la photo">'
        f'{_img(u, 1300 if i == 0 else 800, 1000 if i == 0 else 600, nom)}</button>' for i, u in enumerate(galerie_img) if u)

    horaires = (final or {}).get("horaires") or _horaires_fiche(fiche)
    horaires_connus = bool(horaires)
    if not horaires:
        horaires = [("Horaires", "sur demande" if final else "à compléter avec les vôtres")]
    sur_et, titre_et, etapes = ETAPES[cle_fam]
    etapes_html = "".join(f'<div class="etape rv" style="--d:{i * .12:.2f}s"><div class="n">0{i + 1}</div><h3>{e(t)}</h3><p>{e(d)}</p></div>'
                          for i, (t, d) in enumerate(etapes))
    faq_html = "".join(f'<details class="rv"{" open" if i == 0 else ""}><summary>{e(q)}</summary><p>{e(r)}</p></details>'
                       for i, (q, r) in enumerate(_faq(cle_fam, ville, bool(wa), horaires_connus)))
    mots = [s[0] for s in services] + [secteur.capitalize(), ville]
    defile = "".join(f"<span>{e(m)}</span>" for m in mots)

    btn_wa = f'<a href="{wa}" target="_blank" rel="noopener" class="btn btn-w">💬 WhatsApp</a>' if wa else ""
    lieu = adresse if ville in adresse else f"{adresse} {ville}"
    itineraire = "https://www.google.com/maps/dir/?api=1&destination=" + quote(lieu)
    carte = "https://maps.google.com/maps?q=" + quote(lieu) + "&z=14&output=embed"
    barre = f'<a class="t" href="{tel_href}"><b>📞</b>Appeler</a>'
    if wa:
        barre += f'<a class="w" href="{wa}" target="_blank" rel="noopener"><b>💬</b>WhatsApp</a>'
    barre += f'<a href="{itineraire}" target="_blank" rel="noopener"><b>🧭</b>Itinéraire</a><a href="#contact"><b>✉️</b>Contact</a>'

    accroche = (final or {}).get("accroche") or red.get("accroche") or contenu["accroche"]
    description_fiche = _resume(red.get("presentation") or fiche.get("desc", ""), 700)
    presentation = (final or {}).get("presentation") or description_fiche
    faits = _faits(fiche, cle_fam)
    atouts = (final or {}).get("atouts") or (red.get("points_forts", []) + [x for x in faits if x not in red.get("points_forts", [])])[:6]
    description = f"Découvrez {nom}, {secteur} à {ville}."
    promesse = f"<span>★ {e(faits[0])}</span>" if faits and fiche.get("classe") else ""
    agence = agence or {}
    signature = agence.get("signature", "")
    tel_agence = agence.get("telephone", "")
    nom_agence = agence.get("nom") or "votre agence web"
    agence_contact = e(signature + (f" · {tel_agence}" if tel_agence else ""))
    titre_page = f"{nom} — {secteur.capitalize()} à {ville}"
    meta_desc = _resume(f"{nom}, {secteur} à {ville}. {accroche}. {presentation or description}", 155)
    url_site = (final or {}).get("url", "")
    image_partage = hero_img if hero_img.startswith("http") else (url_site.rstrip("/") + "/" + hero_img if url_site else "")

    seo = (f'<meta property="og:type" content="website"><meta property="og:title" content="{e(titre_page)}">'
           f'<meta property="og:description" content="{e(meta_desc)}"><meta property="og:locale" content="fr_FR">'
           + (f'<meta property="og:image" content="{e(_hd(image_partage, 1200, 630))}"><meta name="twitter:card" content="summary_large_image">' if image_partage else ""))
    if final:
        donnees = {"@context": "https://schema.org", "@type": TYPES_SCHEMA.get(secteur, "LocalBusiness"), "name": nom,
                   "description": meta_desc, "url": url_site,
                   "address": {"@type": "PostalAddress", "streetAddress": adresse, "addressLocality": ville, "addressCountry": "FR"}}
        if tel:
            donnees["telephone"] = tel
        if image_partage:
            donnees["image"] = image_partage
        if final.get("email"):
            donnees["email"] = final["email"]
        seo += (f'<link rel="canonical" href="{e(url_site)}"><meta property="og:url" content="{e(url_site)}">'
                f'<script type="application/ld+json">{json.dumps(donnees, ensure_ascii=False)}</script>')

    if final:
        bandeau, section_avis, section_offre = "", "", ""
        formulaire = (f'<p style="margin-top:22px"><a class="btn btn-g" href="mailto:{e(final["email"])}">✉️ Nous écrire : {e(final["email"])}</a></p>'
                      if final.get("email") else "")
        pied = f"Site réalisé par {e(nom_agence)}"
        logo = (f'<img src="{e(final["logo"])}" alt="{e(nom)}">' if final.get("logo") else e(nom))
    else:
        reprises = [x for x, ok in (("présentation", bool(description_fiche)), ("photo", bool(photo_fiche)),
                                    ("horaires", horaires_connus), ("équipements", bool(faits))) if ok]
        liste = (", ".join(reprises[:-1]) + " et " + reprises[-1]) if len(reprises) > 1 else "".join(reprises)
        mention = (f"informations reprises de votre fiche publique ({liste}) ; photos et vidéos d'ambiance données en exemple"
                   if reprises else "photos, vidéos et textes d'exemple, remplacés par les vôtres sur le site final")
        bandeau = (f'<div class="demo" id="demo"><span>Maquette de démonstration créée par <strong>{e(nom_agence)}</strong> — {agence_contact}</span>'
                   f'<span>Pour : <strong>{e(nom)}</strong> · {e(mention)}</span></div>')
        section_avis = ('<section class="sec" id="avis" data-page="accueil" style="padding-top:clamp(80px,11vw,150px)"><div class="wrap">'
                        '<span class="chip rv"><i></i>Avis clients</span><h2 class="ttl rv">Vos clients, vos <em>meilleurs ambassadeurs</em></h2>'
                        '<div class="avis-piste"><div class="avis-c rv" style="grid-column:1/-1;text-align:center"><div class="etoiles">★★★★★</div>'
                        '<p>Ici s\'afficheront les avis que vos clients ont laissés sur Google.</p>'
                        '<small>Emplacement prévu sur le site final</small></div></div></div></section>')
        section_offre = _section_offre(agence, nom, agence_contact)
        formulaire = (f'<form class="dispo" id="formulaire"><input type="text" placeholder="Votre nom" aria-label="Votre nom">'
                      f'<input type="text" placeholder="Téléphone ou email" aria-label="Téléphone ou email">'
                      f'<textarea rows="3" placeholder="{e(fam["form_message"])}" aria-label="Votre message"></textarea>'
                      f'<button class="btn btn-g" type="submit">{e(fam["form_bouton"])}</button>'
                      f'<div class="ok">Formulaire de démonstration : sur le site final, ce message arrive directement chez vous.</div></form>')
        pied = f"Maquette proposée par {e(nom_agence)} — {agence_contact}"
        logo = logo_futur.emblem(nom, 38, "lgnav") + f'<span class="mot">{e(nom)}</span>'

    nav = [("Accueil", "#accueil"), (fam["sur_services"], "#prestations"), ("Photos", "#photos"), ("Questions", "#questions"), ("Contact", "#contact")]
    valeurs = {
        "{{TITRE_PAGE}}": e(titre_page), "{{META_DESC}}": e(meta_desc), "{{ROBOTS}}": "index, follow" if final else "noindex",
        "{{SEO_HEAD}}": seo, "{{BANDEAU_DEMO}}": bandeau, "{{SECTION_AVIS}}": section_avis, "{{SECTION_OFFRE}}": section_offre,
        "{{FORMULAIRE}}": formulaire, "{{PIED}}": pied, "{{LOGO}}": logo, "{{PHOTO_REELLE}}": photo_reelle,
        "{{NOM}}": e(nom), "{{SECTEUR}}": e(secteur.capitalize()), "{{VILLE}}": e(ville),
        "{{ACCROCHE}}": e(accroche), "{{DESCRIPTION}}": e(description),
        "{{ADRESSE}}": e(adresse), "{{TELEPHONE}}": e(tel) or "Votre numéro", "{{TEL_HREF}}": tel_href, "{{COULEUR}}": couleur,
        "{{NAV}}": "".join(f'<a href="{lien}">{e(t)}</a>' for t, lien in nav),
        "{{HERO_MEDIA}}": hero, "{{BANDE_MEDIA}}": bande, "{{CARTES}}": cartes, "{{GALERIE}}": galerie,
        "{{ETAPES}}": etapes_html, "{{SUR_ETAPES}}": e(sur_et), "{{TITRE_ETAPES}}": titre_et, "{{FAQ}}": faq_html,
        "{{DEFILE}}": defile, "{{BTN_WA}}": btn_wa,
        "{{WA_FLOTTANT}}": f'<a class="wa" href="{wa}" target="_blank" rel="noopener" aria-label="WhatsApp">{SVG_WA}</a>' if wa else "",
        "{{BARRE}}": barre, "{{ITINERAIRE}}": itineraire, "{{CARTE}}": carte,
        "{{CTA_TEL}}": e(fam["cta_tel"]), "{{CTA_DECOUVRIR}}": e(fam["cta_decouvrir"]), "{{CTA_CONTACT}}": e(fam["cta_contact"]),
        "{{PROMESSE}}": promesse, "{{SUR_SERVICES}}": e(fam["sur_services"]), "{{TITRE_SERVICES}}": fam["titre_services"],
        "{{SUR_STORY}}": e(fam["sur_story"]), "{{TITRE_STORY}}": fam["titre_story"],
        "{{TEXTE_STORY}}": e(presentation) if presentation else f_(fam["story"]),
        "{{ATOUTS}}": "".join(f"<li>{e(a)}</li>" for a in atouts) or "".join(
            f"<li>{e(a)}</li>" for a in (f"À {ville}", "Contact direct par téléphone", "Plan d'accès et itinéraire")),
        "{{PASTILLE}}": e(secteur),
        "{{IMG_STORY}}": _hd(story_img, 1100, 1400), "{{ALT_STORY}}": e(nom), "{{IMG_STORY2}}": _hd(story2_img, 700, 700),
        "{{TITRE_GALERIE}}": fam["titre_galerie"], "{{CITATION}}": e(accroche),
        "{{SUR_CONTACT}}": e(fam["sur_contact"]), "{{TITRE_CONTACT}}": fam["titre_contact"], "{{TITRE_HORAIRES}}": "Horaires",
        "{{HORAIRES}}": "".join(f"<div><span>{e(j)}</span><span>{e(v)}</span></div>" for j, v in horaires),
    }
    for cle, valeur in valeurs.items():
        page = page.replace(cle, valeur)
    if not final:
        c1, _ = logo_futur.couleurs(nom)
        page = page.replace("</style>", logo_futur.CSS + f":root{{--lg1:{c1}88}}\n</style>", 1)
        page = page.replace('<h1 id="titre">', logo_futur.emblem(nom, 96, "lghero").replace('class="emblem"', 'class="emblem emblem-hero"')
                            + '<h1 id="titre">', 1)
    return page


# ─── Textes et photos par métier ────────────────────────────────────────────
CONTENUS = {
    "restaurant": {
        "accroches": ["Une table qui a du goût", "Le plaisir de bien manger"],
        "description": "Une cuisine généreuse, à partager en famille ou entre amis.",
        "services": [("La carte", "Des plats préparés avec soin, pour toutes les envies et tous les appétits."),
                     ("Menu du jour", "Une formule différente chaque midi, servie rapidement et à prix doux."),
                     ("Repas de groupe", "Anniversaires, repas d'équipe ou de famille : votre table sur réservation.")],
        "couleur": "#b45309"},
    "boulangerie": {
        "accroches": ["Le bon pain, chaque matin", "L'artisan de vos matins"],
        "description": "Pains, viennoiseries et pâtisseries préparés chaque jour.",
        "services": [("Pains de tradition", "Baguettes, pains spéciaux et pains de campagne, cuits tout au long de la journée."),
                     ("Viennoiseries", "Croissants, pains au chocolat et brioches pour bien commencer la journée."),
                     ("Pâtisseries & commandes", "Gâteaux d'anniversaire, tartes et pièces montées sur commande.")],
        "couleur": "#a16207"},
    "plombier": {
        "accroches": ["Votre plombier de confiance", "Dépannage rapide, travail soigné"],
        "description": "Dépannage, installation et rénovation : un seul interlocuteur pour votre plomberie.",
        "services": [("Dépannage rapide", "Fuite, canalisation bouchée, chauffe-eau en panne : une intervention sans attendre."),
                     ("Salle de bain", "Création et rénovation complète : douche, baignoire, meubles et robinetterie."),
                     ("Chauffage & eau chaude", "Installation, remplacement et entretien de vos équipements.")],
        "couleur": "#0369a1"},
    "electricien": {
        "accroches": ["L'électricité en toute sécurité", "Votre électricien de proximité"],
        "description": "Installation, mise aux normes et dépannage, pour les particuliers et les professionnels.",
        "services": [("Dépannage électrique", "Panne, disjoncteur qui saute, prise défectueuse : un diagnostic et une réparation rapides."),
                     ("Mise aux normes", "Tableau électrique, rénovation complète et mise en sécurité de votre installation."),
                     ("Éclairage & équipements", "Éclairage intérieur et extérieur, prises, interphones et volets électriques.")],
        "couleur": "#b45309"},
    "coiffeur": {
        "accroches": ["Votre style, notre savoir-faire", "Le salon qui vous ressemble"],
        "description": "Coupes, couleurs et soins dans une ambiance détendue.",
        "services": [("Coupe & brushing", "Une coupe pensée pour vous, facile à vivre et à recoiffer au quotidien."),
                     ("Couleur & mèches", "Coloration, balayage et mèches, avec des conseils adaptés à vos cheveux."),
                     ("Soins & conseils", "Des soins pour retrouver des cheveux brillants, souples et en pleine forme.")],
        "couleur": "#9d174d"},
    "garage automobile": {
        "accroches": ["Votre voiture entre de bonnes mains", "L'entretien auto sans surprise"],
        "description": "Entretien, réparation et diagnostic, avec un devis clair avant chaque intervention.",
        "services": [("Entretien & vidange", "Révision, vidange et contrôles réguliers pour rouler l'esprit tranquille."),
                     ("Réparation mécanique", "Diagnostic et réparation : moteur, embrayage, distribution, échappement."),
                     ("Pneus & freinage", "Pneus, plaquettes, disques et géométrie : votre sécurité avant tout.")],
        "couleur": "#b91c1c"},
    "pharmacie": {
        "accroches": ["Votre santé, notre priorité", "À votre écoute chaque jour"],
        "description": "Conseil, ordonnances et parapharmacie : une équipe disponible pour toute la famille.",
        "services": [("Conseil & ordonnances", "Vos ordonnances préparées avec attention et des conseils pour bien suivre votre traitement."),
                     ("Parapharmacie", "Soins du visage et du corps, hygiène, bébé et compléments alimentaires."),
                     ("Matériel médical", "Location et vente de matériel pour le maintien à domicile.")],
        "couleur": "#15803d"},
    "artisan": {
        "accroches": ["Le travail bien fait", "Votre artisan de confiance"],
        "description": "Des travaux réalisés avec soin, dans le respect des délais et de votre budget.",
        "services": [("Rénovation", "Des projets menés de A à Z, avec un seul interlocuteur du début à la fin."),
                     ("Petits travaux", "Réparations, aménagements et finitions : aucun chantier n'est trop petit."),
                     ("Devis gratuit", "Une visite, des conseils et un devis détaillé, sans engagement.")],
        "couleur": "#9a3412"},
    "menuisier": {
        "accroches": ["Le bois sur mesure", "L'art du bois, chez vous"],
        "description": "Fabrication et pose sur mesure : portes, fenêtres, escaliers, placards et agencements.",
        "services": [("Menuiserie sur mesure", "Meubles, placards, escaliers et bibliothèques fabriqués à vos dimensions."),
                     ("Portes & fenêtres", "Fourniture et pose de menuiseries pour une maison confortable et bien isolée."),
                     ("Agencement intérieur", "Cuisines, dressings et rangements pensés pour votre quotidien.")],
        "couleur": "#92400e"},
    "maçon": {
        "accroches": ["Des fondations solides", "Bâtir et rénover durablement"],
        "description": "Construction, extension et rénovation : un travail solide, du gros œuvre aux finitions.",
        "services": [("Maçonnerie générale", "Murs, dalles, ouvertures et fondations réalisés dans les règles de l'art."),
                     ("Extension & rénovation", "Agrandissement, garage et rénovation du bâti ancien."),
                     ("Terrasses & extérieurs", "Terrasses, allées, murets et clôtures pour profiter de vos extérieurs.")],
        "couleur": "#78716c"},
    "peintre en bâtiment": {
        "accroches": ["Des murs qui vous ressemblent", "La finition qui change tout"],
        "description": "Peinture intérieure et extérieure, revêtements et décoration, avec des finitions soignées.",
        "services": [("Peinture intérieure", "Murs, plafonds et boiseries : une préparation minutieuse pour un résultat durable."),
                     ("Façades & extérieurs", "Nettoyage, traitement et mise en peinture de vos façades, volets et portails."),
                     ("Revêtements & décoration", "Papier peint, toile de verre, sols souples et conseils couleurs.")],
        "couleur": "#0e7490"},
    "fleuriste": {
        "accroches": ["Des fleurs pour chaque instant", "L'émotion en bouquet"],
        "description": "Bouquets, compositions et plantes pour toutes les occasions.",
        "services": [("Bouquets sur mesure", "Des bouquets composés devant vous, selon vos envies et votre budget."),
                     ("Mariages & événements", "Décoration florale de vos cérémonies, réceptions et événements."),
                     ("Deuil & hommages", "Gerbes, coussins et compositions réalisés avec délicatesse.")],
        "couleur": "#be185d"},
}
CONTENUS.update(CONTENUS_TOURISME)


def contenu_pour(prospect: dict) -> dict:
    c = CONTENUS.get((prospect.get("secteur") or "").lower()) or CONTENUS.get("artisan") or next(iter(CONTENUS.values()))
    accroche = c["accroches"][_graine(prospect.get("nom", "")) % len(c["accroches"])]
    (t1, d1), (t2, d2), (t3, d3) = c["services"]
    return {"accroche": accroche, "description": c["description"], "couleur": c["couleur"],
            "s1_titre": t1, "s1_desc": d1, "s2_titre": t2, "s2_desc": d2, "s3_titre": t3, "s3_desc": d3}


def photos_pour(prospect: dict) -> dict:
    with open(os.path.join(ICI, "photos.json"), encoding="utf-8") as f:
        toutes = json.load(f)
    metier = (prospect.get("secteur") or "").lower()
    ids = toutes.get(ALIAS_MEDIAS.get(metier, metier)) or toutes.get("artisan") or []
    if not ids:
        return {}
    url = lambda i, l, h_: f"https://images.unsplash.com/photo-{i}?auto=format&fit=crop&w={l}&h={h_}&q=70"
    autres = ids[1:] or ids
    depart = _graine(prospect.get("nom", "")) % len(autres)
    autres = autres[depart:] + autres[:depart]
    images = {"hero": url(ids[0], 1400, 900)}
    for i, cle in enumerate(["prod1", "prod2", "prod3", "story", "gal1", "gal2", "gal3", "gal4", "gal5", "gal6"]):
        ident = autres[i % len(autres)]
        images[cle] = url(ident, 900, 700) if cle == "story" else url(ident, 640, 480)
    return images


def page_pour(prospect: dict, agence: dict) -> str:
    """La maquette complète d'un prospect."""
    return construire(prospect, contenu_pour(prospect), photos_pour(prospect), agence)
