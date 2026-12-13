"""Paul, l'expéditeur : envoie un dossier à la fois, avec tous les garde-fous."""
import datetime as dt, html as H, imaplib, json, os, re, smtplib, ssl
from email.message import EmailMessage
from email.utils import make_msgid, formatdate
from pathlib import Path
from . import formules
from .base import DATA, contexte_ssl, db, journal, config, dans_les_horaires, internet_ok, est_bloque, bloquer, lire_json, maintenant

STOP = "Si vous ne souhaitez pas recevoir d'autre message de ma part, répondez simplement STOP."

def imap_connexion(c):
    from . import messagerie
    if not messagerie.est_gmail():      # les réponses et les doublons se lisent dans Gmail seulement
        return None
    mdp = c.get("gmail", "mot_de_passe_application", fallback="").replace(" ", "")
    if os.environ.get("WEBRENOV_IMAP") == "aucun" or not mdp:
        return None
    m = imaplib.IMAP4_SSL("imap.gmail.com")
    m.login(c.get("identite", "email"), mdp)
    return m

def dossier_tous(m):
    typ, l = m.list()
    for x in l or []:
        if b"\\All" in x:
            return x.decode().split(' "/" ')[-1]
    return "INBOX"

def deja_ecrit(c, email):
    """Vérifie dans TOUT Gmail qu'aucun message n'est déjà parti vers cette adresse."""
    m = imap_connexion(c)
    if not m:
        return None
    try:
        m.select(dossier_tous(m), readonly=True)
        typ, d = m.search(None, "TO", f'"{email}"')
        return bool(d and d[0].split())
    finally:
        m.logout()

def composer(c, p):
    idt = dict(c["identite"]); defs = lire_json(p["defauts"], [])
    nom = p["nom"] or p["domaine"]
    sujet = f"{nom} : une proposition de nouveau site, avec un outil pour vos clients"
    defs_txt = " ; ".join(defs)
    intro = (f"Je suis {idt['nom']}, je crée des sites internet à {idt['adresse'].split(',')[-1].strip().split(' ',1)[-1]}. "
             f"En visitant {p['domaine']}, j'ai remarqué quelques détails qui desservent votre image : {defs_txt}.")
    avec_video = bool(p["video"]) if "video" in p.keys() else True
    presentation = ("je vous ai préparé une proposition complète, et une courte vidéo qui la montre en action (avec le son). La vidéo et la maquette sont jointes à ce mail"
                    if avec_video else "je vous ai préparé une proposition complète. La maquette est jointe à ce mail")
    corps = f"""Bonjour,

{intro}

Plutôt que de vous l'expliquer, {presentation} : ouvrez le fichier de la maquette dans votre navigateur.

- Un outil « votre projet en 3 clics » : vos clients choisissent leur prestation, leur type de travaux et leur délai ; leur demande vous arrive déjà remplie.
- Un assistant urgence : le client voit les bons réflexes sans danger, puis vous envoie une demande précise.
- Une proposition de nouveau logo (le filigrane « {idt['marque']} » sera retiré à la validation).
- Un site pensé pour le téléphone, avec votre numéro toujours à portée de main.

Tout cela pour {idt['offre']}. Si vous voulez en parler, je suis joignable au {idt['telephone']}.

Bien cordialement,
{idt['nom']}
{idt['marque']}
{idt['adresse']}
{idt['telephone']} · {idt['email']}

{STOP}"""
    return sujet, corps

def html_de(corps, cid):
    blocs = corps.split("\n\n"); out = []
    for b in blocs:
        if b.startswith("- "):
            out.append("<ul>" + "".join(f"<li>{H.escape(x[2:])}</li>" for x in b.split("\n")) + "</ul>")
        elif b.startswith("Si vous ne souhaitez"):
            out.append(f'<p style="font-size:12px;color:#888">{H.escape(b)}</p>')
        else:
            out.append("<p>" + H.escape(b).replace("\n", "<br>") + "</p>")
        if b.startswith("Plutôt que") and cid:
            out.append(f'<p><img src="cid:{cid[1:-1]}" width="600" style="max-width:100%;border-radius:10px" alt="Aperçu de la vidéo"></p>')
    return '<div style="font-family:Arial,sans-serif;font-size:15px;line-height:1.55;color:#1a1d2b;max-width:640px">' + "".join(out) + "</div>"

def envoyer_message(c, a, sujet, corps, pieces=(), vignette=None, repondre_a=None, html=None):
    msg = EmailMessage()
    msg["From"] = f"{c.get('identite','nom')} - {c.get('identite','marque')} <{c.get('identite','email')}>"
    msg["To"] = a; msg["Subject"] = sujet; msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="webrenov.local")
    if repondre_a:
        msg["In-Reply-To"] = repondre_a; msg["References"] = repondre_a
    msg.set_content(corps)
    cid = make_msgid(domain="webrenov.local") if vignette else None
    msg.add_alternative(html or html_de(corps, cid), subtype="html")
    if vignette:
        msg.get_payload()[1].add_related(Path(vignette).read_bytes(), "image", "jpeg", cid=cid)
    for f in pieces:
        f = Path(f); typ = ("video", "mp4") if f.suffix == ".mp4" else ("text", "html")
        msg.add_attachment(f.read_bytes(), maintype=typ[0], subtype=typ[1], filename=f.name)
    hote = os.environ.get("WEBRENOV_SMTP")
    if hote:   # serveur de test
        h, port = hote.split(":")
        with smtplib.SMTP(h, int(port)) as s:
            s.send_message(msg)
    else:
        from . import messagerie        # Gmail ou le fournisseur choisi dans les réglages (clé API au coffre)
        with messagerie.ouvrir(messagerie.parametres(c), contexte_ssl()) as s:
            s.send_message(msg)
    return msg["Message-ID"]

def envoyes_aujourdhui(con):
    return con.execute("SELECT COUNT(*) FROM prospects WHERE substr(envoye_le,1,10)=?", (maintenant().date().isoformat(),)).fetchone()[0]

def peut_envoyer(con, c, r):
    if not dans_les_horaires(c):
        return False, "hors horaires d'envoi"
    par_jour, ecart = formules.limites(c)
    if not formules.ouvert(c):
        return False, "les 3 jours gratuits sont terminés : abonnement à partir de 9,90 € par mois (paiement bientôt disponible)"
    if envoyes_aujourdhui(con) >= par_jour:
        return False, "maximum du jour atteint"
    dernier = con.execute("SELECT MAX(envoye_le) FROM prospects").fetchone()[0]
    if dernier and maintenant() - dt.datetime.fromisoformat(dernier) < dt.timedelta(minutes=ecart):
        return False, f"moins de {ecart} min depuis le dernier envoi"
    if not all(c.get("identite", k, fallback="").strip() for k in ("nom", "marque", "adresse", "telephone", "email", "offre")):
        return False, "réglages incomplets : terminez-les dans « Réglages »"
    if not internet_ok():
        return False, "pas d'Internet"
    return True, ""

def tourner(reglages=None):
    con = db(); c = config(); r = reglages or {}
    if r.get("pause") or (DATA / "arret.flag").exists():
        return 0
    ok, pourquoi = peut_envoyer(con, c, r)
    if not ok:
        journal("Paul", f"Pas d'envoi maintenant : {pourquoi}.", action="attente"); return 0
    p = con.execute("SELECT * FROM prospects WHERE etat='pret' ORDER BY cree_le LIMIT 1").fetchone()
    if not p:
        return 0
    if est_bloque(con, p["email"]):
        con.execute("UPDATE prospects SET etat='rejete', raison='adresse bloquée' WHERE url=?", (p["url"],)); con.commit(); return 0
    try:
        deja = deja_ecrit(c, p["email"])
    except Exception as e:
        journal("Paul", f"Vérification Gmail impossible ({e}) : envoi reporté.", p["url"], "attente"); return 0
    if deja:
        bloquer(con, p["email"], "déjà présent dans Gmail")
        con.execute("UPDATE prospects SET etat='rejete', raison='déjà contacté (trouvé dans Gmail)' WHERE url=?", (p["url"],)); con.commit()
        journal("Paul", f"{p['email']} a déjà reçu un message : je ne l'envoie pas.", p["url"], "doublon"); return 0
    sujet, corps = composer(c, p)
    pieces = [f for f in (p["video"], p["maquette"]) if f]
    if sum(Path(f).stat().st_size for f in pieces) > 20_000_000:
        journal("Paul", "Pièces jointes trop lourdes, envoi annulé.", p["url"], "erreur"); return 0
    try:
        envoyer_message(c, p["email"], sujet, corps, pieces, p["vignette"])
    except Exception as e:
        journal("Paul", f"Échec d'envoi à {p['email']} : {e}", p["url"], "erreur"); return 0
    con.execute("UPDATE prospects SET etat='envoye', envoye_le=?, sujet=?, corps=? WHERE url=?",
                (maintenant().isoformat(timespec="seconds"), sujet, corps, p["url"]))
    bloquer(con, p["email"], "déjà contacté"); con.commit()
    journal("Paul", f"Dossier envoyé à {p['nom']} ({p['email']}).", p["url"], "envoi")
    return 1

def est_bloque_pour_relance(con, email):
    r = con.execute("SELECT raison FROM bloques WHERE email=?", (email.lower(),)).fetchone()
    return bool(r and r["raison"] != "déjà contacté")

def relancer(url):
    """Une seule relance polie, uniquement quand on clique sur « Relancer »."""
    con = db(); c = config()
    p = con.execute("SELECT * FROM prospects WHERE url=?", (url,)).fetchone()
    if not p or p["stop"] or p["reponse"] or p["rebond"] or p["relance_le"]:
        return False, "relance impossible (réponse, STOP, rebond ou déjà relancé)"
    from .chef import charger
    if (DATA / "arret.flag").exists() or charger()["paul"]["reglages"].get("pause"):
        return False, "envois suspendus : réactivez-les dans les réglages de Paul"
    if not internet_ok():
        return False, "pas d'Internet"
    if est_bloque_pour_relance(con, p["email"]):
        return False, "adresse à ne plus contacter"
    corps = f"""Bonjour,

Je me permets de revenir vers vous au sujet de la proposition de nouveau site que je vous ai envoyée le {p['envoye_le'][:10]}, avec la maquette{' et la vidéo' if p['video'] else ''}. Avez-vous pu la regarder ?

Je reste joignable au {c.get('identite','telephone')} si vous voulez en parler.

Bien cordialement,
{c.get('identite','nom')}
{c.get('identite','marque')} · {c.get('identite','adresse')}

{STOP}"""
    envoyer_message(c, p["email"], "Re: " + (p["sujet"] or ""), corps)
    con.execute("UPDATE prospects SET relance_le=? WHERE url=?", (maintenant().isoformat(timespec="seconds"), url)); con.commit()
    journal("Paul", f"Relance envoyée à {p['nom']}.", url, "relance")
    return True, "relance envoyée"
