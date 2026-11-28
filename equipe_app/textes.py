"""Les messages : proposition, relances, réponses écrites d'avance par situation.

Règle : on ne dit que du vrai. Pas de fausse date limite, pas de promesse de résultat, pas de prix inventé :
seuls les tarifs, le lien et le téléphone saisis par l'utilisateur sont cités.
"""
import html as h
import re

INTENTIONS = [   # (nom, mots déclencheurs), dans l'ordre de priorité
    ("cessation", ["arrêté mon activité", "cessé mon activité", "cessé son activité", "cessation d'activité", "plus en activité",
                   "n'existe plus", "j'ai fermé", "nous avons fermé", "est fermé", "à la retraite", "ai vendu", "activité arrêtée"]),
    ("refus", ["pas intéress", "pas interess", "non merci", "pas besoin", "aucun intérêt", "ne souhaite pas", "ne sommes pas intéress",
               "ne suis pas intéress", "sans suite", "pas pour le moment", "pas pour l'instant"]),
    ("deja_site", ["déjà un site", "deja un site", "j'ai un site", "nous avons un site", "mon site est"]),
    ("rappel", ["rappel", "appelez", "appeler", "me joindre", "par téléphone", "au téléphone", "mon numéro", "disponible"]),
    ("accord", ["intéress", "interess", "d'accord", "ok pour", "comment faire", "comment procéd", "comment ça se passe", "je veux", "on y va",
                "je prends", "je commande", "partant", "allons-y", "ça me plaît", "j'aime", "bravo", "superbe", "très bien"]),
    ("prix", ["prix", "tarif", "combien", "coût", "abonnement", "mensuel", "par mois", "frais", "hébergement", "nom de domaine",
              "gratuit", "payer", "paiement", "facture", "tva"]),
    ("modifs", ["modifi", "changer", "changement", "photo", "texte", "couleur", "logo", "ajouter", "remplacer", "horaire", "corriger", "erreur"]),
    ("delai", ["délai", "delai", "quand", "combien de temps", "rapidement", "date"]),
    ("confiance", ["arnaque", "qui êtes", "comment avez-vous", "où avez-vous", "sérieux", "siret", "société", "confiance", "garantie", "rembours"]),
]
FINS = ("cessation", "refus", "deja_site")


def reconnaitre(texte: str) -> list:
    t = " " + re.sub(r"\s+", " ", (texte or "").lower().replace("’", "'")) + " "
    if re.fullmatch(r"\W*(ok|oui|yes|go|ok merci|oui merci|d'accord|daccord)\W*", t.strip()):
        return ["accord"]
    t = t.replace("combien de temps", "quel délai")
    trouvees = [nom for nom, mots in INTENTIONS if any(m in t for m in mots)]
    for fin in FINS:
        if fin in trouvees:
            return [fin]
    if re.search(r"0[1-9](?:[ .]?\d\d){4}", t) and "rappel" not in trouvees:
        trouvees.insert(0, "rappel")
    return trouvees[:3] or ["autre"]


def _nom(p: dict) -> str:
    return (p.get("nom") or "").strip()


def _signature(r: dict) -> list:
    ville = f" — {r['ville_agence']}" if r.get("ville_agence") else ""
    return [r["signature"], r["nom_agence"] + ville, r["telephone"]]


def _stop(p: dict) -> str:
    origine = p.get("source") or "une source publique"
    return (f"Vos coordonnées professionnelles proviennent de : {origine}. "
            "Si vous ne souhaitez plus recevoir de message de ma part, répondez simplement « stop ».")


def _tarif(r: dict) -> str:
    if not r.get("prix_creation"):
        return "Le tarif dépend de ce que vous souhaitez : je vous le donne clairement avant toute décision."
    abo = f", puis {r['prix_mensuel']} € par mois pour l'hébergement et la maintenance" if r.get("prix_mensuel") else ""
    return f"Le tarif : {r['prix_creation']} € à la commande{abo}."


def _rendre(blocs: list, url: str) -> tuple:
    """(texte, html) à partir d'une liste de paragraphes."""
    blocs = [b for b in blocs if b]
    texte = "\n\n".join(blocs)
    html_ = "".join(f'<p><a href="{h.escape(b)}">{h.escape(b)}</a></p>' if b == url else "<p>" + h.escape(b).replace("\n", "<br>") + "</p>"
                    for b in blocs)
    return texte, html_


def proposition(p: dict, r: dict) -> tuple:
    """(objet, texte, html) : un courrier court, un seul lien (la maquette), sans lien de paiement."""
    nom, url = _nom(p), p.get("preview_url") or ""
    ville = f" à {r['ville_agence']}" if r.get("ville_agence") else ""
    constat = (f"J'ai préparé pour {nom} une maquette de site internet :" if not (p.get("website") or "").strip()
               else f"J'ai regardé le site de {nom} et je vous ai préparé une maquette de ce qu'il pourrait devenir :")
    texte, html_ = _rendre([
        "Bonjour,", f"Je m'appelle {r['signature']} et je crée des sites internet{ville}. Mon agence s'appelle {r['nom_agence']}.", constat, url,
        "C'est une première version, sans engagement. Les photos et les vidéos sont des exemples, à remplacer par les vôtres. "
        "Dites-moi simplement ce que vous en pensez, ou ce qu'il faudrait corriger.",
        "Si elle vous plaît, je construis le site complet avec votre logo, vos photos et vos textes.\n" + _tarif(r),
        f"Pour démarrer, répondez simplement « OK » à ce message, ou appelez-moi au {r['telephone']}.",
        "Bien cordialement,\n" + "\n".join(_signature(r)), _stop(p)], url)
    objet = f"Une maquette de site internet pour {nom}" + (f", à {p['ville']}" if p.get("ville") else "")
    return objet, texte, html_


def relance(p: dict, r: dict, n: int, maximum: int, url: str) -> tuple:
    nom = _nom(p)
    angles = [
        ("avez-vous vu votre maquette ?", f"Je reviens vers vous au sujet de la maquette de site que j'ai préparée pour {nom}. L'avez-vous vue ?"),
        ("ce que votre site peut vous apporter", f"Un site à vous, c'est {nom} joignable en un clic et préparé pour être trouvé sur Google."),
        ("tout se modifie", "Tout ce que vous voyez sur la maquette se modifie : photos, textes, couleurs. Vous validez le site avant sa mise en ligne."),
        ("comment ça se passe", "Concrètement : vous validez la commande, vous m'envoyez vos photos et votre logo, je construis le site et vous le validez."),
        ("votre maquette vous attend", f"La maquette de {nom} est toujours en ligne. Il ne manque que votre avis."),
        ("une question avant de vous décider ?", "Si quelque chose vous retient (le prix, le délai, la confiance), le plus simple est d'en parler cinq minutes."),
        ("et votre avis ?", "Même un « non » m'est utile : répondez en un mot."),
    ]
    if n >= maximum:
        sujet, accroche = "mon dernier message", ("C'est mon dernier message à ce sujet : je ne vous relancerai plus. "
                                                  "La maquette reste en ligne si vous changez d'avis.")
    else:
        sujet, accroche = angles[(n - 1) % len(angles)]
    texte, html_ = _rendre([
        "Bonjour,", accroche, url, _tarif(r) if n in (2, maximum) else "",
        f"Une question ? Appelez-moi au {r['telephone']}, ou répondez à ce message.",
        "Bien cordialement,\n" + "\n".join(_signature(r)), "Pour ne plus recevoir de message, répondez simplement « stop »."], url)
    return f"{nom} : {sujet}", texte, html_


def reponse(p: dict, r: dict, intentions: list, url: str) -> tuple:
    """(html, statut du prospect, alerte à l'utilisateur)."""
    nom, tel = _nom(p), r["telephone"]
    fin = {
        "cessation": "Merci de votre réponse, et toutes mes excuses pour le dérangement : je retire votre adresse de mes contacts.",
        "refus": "C'est noté, merci d'avoir pris le temps de me répondre : je ne vous relancerai pas.",
        "deja_site": f"Merci de me le signaler. Si vous souhaitez un regard extérieur sur votre site actuel, appelez-moi au {tel}. "
                     "Sinon, je ne vous relancerai pas.",
    }
    if intentions[0] in fin:
        _, corps = _rendre(["Bonjour,", fin[intentions[0]], "Bonne continuation.", "\n".join(_signature(r))], url)
        return corps, "sans_relance", intentions[0] == "deja_site"
    blocs = {
        "accord": "Parfait. Voici la suite : vous validez la commande, vous me répondez avec votre logo, vos photos et vos informations "
                  "(même en vrac), je construis le site complet, et vous le validez avant sa mise en ligne.",
        "prix": _tarif(r) + " Vous avez vu la maquette avant de payer quoi que ce soit.",
        "modifs": "Oui, tout se modifie : photos, textes, couleurs, horaires, rubriques. Répondez avec ce que vous voulez changer "
                  "(ou envoyez vos photos) et je l'intègre.",
        "delai": "Pour le délai, je vous donne une date précise dès que j'ai vos photos et vos textes ; le plus rapide est d'en parler au téléphone.",
        "confiance": f"Question légitime. Je suis {r['signature']}, de {r['nom_agence']}. Vous ne payez pas à l'aveugle : la maquette existe déjà "
                     "et vous pouvez la parcourir avant toute décision.",
        "rappel": "Avec plaisir, parlons-en de vive voix : c'est le plus simple.",
        "autre": "Merci pour votre message. Pour vous répondre précisément, le plus rapide est un court appel.",
    }
    paiement = (f"Pour lancer la commande : {r['lien_paiement']}"
                if r.get("lien_paiement", "").startswith("https://") and set(intentions) & {"accord", "prix"} else "")
    _, corps = _rendre(["Bonjour,"] + [blocs[i] for i in intentions if i in blocs] + [
        f"Le plus simple : appelez-moi au {tel}, ou répondez avec votre numéro et l'heure qui vous arrange, je vous rappelle.",
        paiement, f"Votre maquette :" if url else "", url, "Bien cordialement,\n" + "\n".join(_signature(r))], url)
    return corps, "equipe_discussion", True
