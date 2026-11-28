"""Envoi (SMTP) et lecture (IMAP) avec la messagerie de l'utilisateur."""
import email, email.utils, imaplib, re, smtplib, ssl
import html as h
from datetime import datetime, timedelta
from email.header import Header, decode_header, make_header
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from . import base, reglages

MOTS_PAIEMENT = ["j'ai payé", "j’ai payé", "je viens de payer", "paiement effectué", "paiement fait", "j'ai réglé", "j’ai réglé",
                 "c'est payé", "c’est payé", "c'est réglé", "virement fait", "virement effectué", "j'ai commandé", "j’ai commandé"]
MOTS_ARRET = ["désinscri", "desinscri", "ne plus recevoir", "ne me contactez plus", "ne plus me contacter",
              "retirez-moi", "retirez moi", "arrêtez de m'écrire", "unsubscribe"]


def contexte_ssl() -> ssl.SSLContext:
    c = ssl.create_default_context()
    try:                                  # l'application empaquetée n'a pas toujours les certificats du système (macOS)
        import certifi
        c.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return c


def html_vers_texte(corps_html: str) -> str:
    t = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", corps_html, flags=re.S | re.I)

    def lien(m):
        cible, libelle = m.group(1), re.sub(r"<[^>]+>", "", m.group(2)).strip()
        return libelle if cible in libelle or cible.startswith(("tel:", "mailto:")) else f"{libelle} : {cible}"
    t = re.sub(r'<a [^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', lien, t, flags=re.S | re.I)
    t = re.sub(r"<li[^>]*>", "\n- ", t, flags=re.I)
    t = re.sub(r"<(br|/p|/div|/h\d|/li|/tr|/ol|/ul|/blockquote)[^>]*>", "\n", t, flags=re.I)
    t = h.unescape(re.sub(r"<[^>]+>", "", t))
    t = re.sub(r"[ \t]+", " ", t)
    return re.sub(r"\n\s*\n\s*", "\n\n", t).strip()


def _smtp(r: dict):
    if int(r["smtp_port"]) == 465:
        s = smtplib.SMTP_SSL(r["smtp_hote"], 465, timeout=60, context=contexte_ssl())
    else:
        s = smtplib.SMTP(r["smtp_hote"], int(r["smtp_port"]), timeout=60)
        s.starttls(context=contexte_ssl())
    s.login(r["mail_adresse"], r["mail_mdp"])
    return s


def _imap(r: dict):
    m = imaplib.IMAP4_SSL(r["imap_hote"], int(r["imap_port"]), ssl_context=contexte_ssl(), timeout=60)
    m.login(r["mail_adresse"], r["mail_mdp"])
    return m


def tester() -> str:
    """'' si la connexion d'envoi et de lecture fonctionne, sinon l'erreur."""
    r = reglages.lire()
    try:
        _smtp(r).quit()
    except Exception as e:
        return f"Envoi (SMTP) : {type(e).__name__} {str(e)[:150]}"
    try:
        _imap(r).logout()
    except Exception as e:
        return f"Lecture (IMAP) : {type(e).__name__} {str(e)[:150]}"
    return ""


def envoyer(destinataire: str, objet: str, corps_html: str, texte: str = None, prospect_id: int = None) -> bool:
    """Version texte + version HTML, en-têtes complets (désinscription), expéditeur au nom d'une personne, sans pièce jointe."""
    r = reglages.lire()
    msg = MIMEMultipart("alternative")
    adresse = r["mail_adresse"]
    msg["From"] = email.utils.formataddr((f"{r['signature']} - {r['nom_agence']}", adresse), "utf-8")
    msg["To"] = destinataire
    msg["Subject"] = Header(objet.replace("\n", " "), "utf-8")
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain=adresse.split("@")[-1])
    msg["Reply-To"] = adresse
    msg["List-Unsubscribe"] = f"<mailto:{adresse}?subject=stop>"
    msg.attach(MIMEText(texte or html_vers_texte(corps_html), "plain", "utf-8"))
    msg.attach(MIMEText(corps_html, "html", "utf-8"))
    try:
        s = _smtp(r)
        try:
            s.send_message(msg)
        finally:
            s.quit()
    except Exception as e:
        print(f"  [envoi] {type(e).__name__} {str(e)[:200]}")
        return False
    if prospect_id:
        base.ajouter_message(prospect_id, "out", objet, texte or html_vers_texte(corps_html))
    return True


def _entete(msg, nom: str) -> str:
    try:
        return str(make_header(decode_header(msg.get(nom, ""))))
    except Exception:
        return str(msg.get(nom, ""))


def lire_nouveaux(adresses_suivies: list) -> list:
    """Réponses des seuls prospects suivis et retours d'erreur. Le reste de la boîte n'est ni ouvert ni marqué comme lu."""
    r = reglages.lire()
    suivies = {a.lower() for a in adresses_suivies if a}
    trouves = []
    m = _imap(r)
    try:
        m.select("INBOX", readonly=True)
        mois = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
        d = datetime.now() - timedelta(days=21)
        _, ids = m.search(None, f"(SINCE {d.day:02d}-{mois[d.month - 1]}-{d.year})")
        deja = {x["message_id"] for x in base.requete("SELECT message_id FROM messages_traites")}
        for mid in ids[0].split():
            _, tete = m.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (FROM MESSAGE-ID)])")
            entete = email.message_from_bytes(tete[0][1] if tete and tete[0] else b"")
            expediteur = email.utils.parseaddr(entete.get("From", ""))[1].lower()
            ident = (entete.get("Message-ID") or f"{expediteur}|{mid.decode()}").strip()
            erreur = any(x in expediteur for x in ("mailer-daemon", "postmaster"))
            if (expediteur not in suivies and not erreur) or ident in deja:
                continue
            _, data = m.fetch(mid, "(BODY.PEEK[])")
            msg = email.message_from_bytes(data[0][1])
            corps = ""
            for genre in ("text/plain", "text/html"):
                for part in msg.walk():
                    if part.get_content_type() == genre and not part.get_filename() and not corps.strip():
                        brut = (part.get_payload(decode=True) or b"").decode(part.get_content_charset() or "utf-8", errors="ignore")
                        corps = brut if genre == "text/plain" else html_vers_texte(brut)
            if erreur and not corps:
                corps = msg.as_string()[:6000]
            try:
                date = email.utils.parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
            except (TypeError, ValueError):
                date = None
            auto = (str(msg.get("Auto-Submitted", "no")).lower() != "no"
                    or str(msg.get("Precedence", "")).lower() in ("bulk", "auto_reply", "junk")
                    or bool(msg.get("X-Autoreply") or msg.get("X-Autorespond")))
            trouves.append({"ident": ident, "expediteur": expediteur, "sujet": _entete(msg, "Subject"), "corps": corps[:6000],
                            "retour_erreur": erreur, "automatique": auto, "date": date})
    finally:
        try:
            m.logout()
        except Exception:
            pass
    return trouves


def marquer_traite(ident: str):
    base.executer("INSERT OR IGNORE INTO messages_traites VALUES (?,?)", (ident, base.maintenant()))


def utilisateur_a_repondu(adresse: str, depuis) -> bool:
    """Vrai si l'utilisateur a déjà écrit lui-même à ce client après sa réponse (dossier « Envoyés »)."""
    if not depuis:
        return False
    try:
        m = _imap(reglages.lire())
        try:
            _, dossiers = m.list()
            envoyes = next((re.search(r'"([^"]+)"\s*$', l.decode()).group(1) for l in dossiers if b"\\Sent" in l), None)
            if not envoyes:
                return False
            m.select(f'"{envoyes}"', readonly=True)
            _, ids = m.search(None, "TO", '"' + re.sub(r'["\\\r\n]', "", adresse) + '"')
            for mid in ids[0].split()[-20:]:
                _, t = m.fetch(mid, "(BODY.PEEK[HEADER.FIELDS (DATE)])")
                d = email.utils.parsedate_to_datetime(email.message_from_bytes(t[0][1]).get("Date"))
                if d and d > depuis:
                    return True
            return False
        finally:
            m.logout()
    except Exception as e:
        print(f"  [envoyés] {str(e)[:150]}")
        return False


def texte_nouveau(corps: str) -> str:
    """Ce que la personne a écrit elle-même, sans le message d'origine cité en dessous."""
    lignes = []
    for ligne in corps.splitlines():
        l = ligne.strip()
        if l.startswith(">"):
            continue
        if re.match(r"^(le .+ a écrit\s*:|on .+ wrote\s*:|-{2,}\s*message d'origine|de\s*:.*@|from\s*:.*@|envoyé\s*:)", l, flags=re.I):
            break
        lignes.append(ligne)
    return "\n".join(lignes).strip()


def annonce_paiement(corps: str) -> bool:
    t = texte_nouveau(corps).lower()
    return any(mot in t for mot in MOTS_PAIEMENT)


def demande_arret(corps: str) -> bool:
    t = texte_nouveau(corps).lower()
    return bool(re.search(r"\bstop\b", t)) or any(mot in t for mot in MOTS_ARRET)
