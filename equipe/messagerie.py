"""Le fournisseur d'e-mail des agents : Gmail (par défaut) ou un service d'envoi avec la clé API de l'utilisateur.

Tous passent par le relais SMTP officiel du fournisseur : la clé API sert de mot de passe SMTP. Le message (pièces jointes,
vignette, version HTML) reste donc exactement le même, quel que soit le fournisseur. La clé est gardée dans le coffre
(chiffrée par Windows, fichier réservé à la session sur macOS et Linux) et n'est jamais renvoyée à l'écran."""
import re, smtplib, ssl
from . import coffre

def _f(nom, hote, port, securite, identifiant_fixe=None, libelle_identifiant="Identifiant SMTP", libelle_cle="Clé API", aide="", site=""):
    return dict(nom=nom, hote=hote, port=port, securite=securite, identifiant_fixe=identifiant_fixe,
                libelle_identifiant=libelle_identifiant, libelle_cle=libelle_cle, aide=aide, site=site)

FOURNISSEURS = {
    "gmail": _f("Gmail (mot de passe d'application)", "smtp.gmail.com", 465, "ssl", None, "", "Mot de passe d'application",
                "Réglé plus haut avec votre adresse Gmail. Gmail sert aussi à repérer les réponses et les doublons.", "https://myaccount.google.com/apppasswords"),
    "brevo": _f("Brevo (ex-Sendinblue)", "smtp-relay.brevo.com", 587, "starttls", None, "Identifiant SMTP (affiché par Brevo)", "Clé SMTP",
                "Brevo → SMTP et API → onglet SMTP : copiez l'identifiant et générez une clé SMTP.", "https://app.brevo.com/settings/keys/smtp"),
    "sendgrid": _f("SendGrid", "smtp.sendgrid.net", 587, "starttls", "apikey", "", "Clé API (SG.…)",
                   "SendGrid → Settings → API Keys : clé avec le droit « Mail Send ».", "https://app.sendgrid.com/settings/api_keys"),
    "mailgun": _f("Mailgun (Europe)", "smtp.eu.mailgun.org", 587, "starttls", None, "Identifiant SMTP (ex. postmaster@mg.votredomaine.fr)", "Mot de passe SMTP",
                  "Mailgun → Sending → Domain settings → SMTP credentials.", "https://app.eu.mailgun.com/"),
    "mailgun_us": _f("Mailgun (États-Unis)", "smtp.mailgun.org", 587, "starttls", None, "Identifiant SMTP (ex. postmaster@mg.votredomaine.fr)", "Mot de passe SMTP",
                     "Mailgun → Sending → Domain settings → SMTP credentials.", "https://app.mailgun.com/"),
    "mailjet": _f("Mailjet", "in-v3.mailjet.com", 587, "starttls", None, "Clé API (publique)", "Clé secrète",
                  "Mailjet → Compte → Clés API : clé publique et clé secrète.", "https://app.mailjet.com/account/apikeys"),
    "postmark": _f("Postmark", "smtp.postmarkapp.com", 587, "starttls", "=cle", "", "Jeton du serveur (Server API token)",
                   "Postmark → Servers → votre serveur → API Tokens.", "https://account.postmarkapp.com/servers"),
    "resend": _f("Resend", "smtp.resend.com", 465, "ssl", "resend", "", "Clé API (re_…)",
                 "Resend → API Keys : clé avec le droit « Sending access ».", "https://resend.com/api-keys"),
    "ses": _f("Amazon SES (Paris)", "email-smtp.eu-west-3.amazonaws.com", 587, "starttls", None, "Identifiant SMTP SES", "Mot de passe SMTP SES",
              "AWS → Amazon SES → SMTP settings → Create SMTP credentials (ce n'est pas la clé d'accès AWS).", "https://console.aws.amazon.com/ses/home#/smtp"),
    "ovh": _f("OVHcloud (adresse OVH)", "ssl0.ovh.net", 465, "ssl", None, "Adresse e-mail OVH complète", "Mot de passe de l'adresse", "", "https://www.ovhcloud.com/fr/emails/"),
    "ionos": _f("IONOS", "smtp.ionos.fr", 465, "ssl", None, "Adresse e-mail IONOS complète", "Mot de passe de l'adresse", "", "https://www.ionos.fr/"),
    "zoho": _f("Zoho Mail (Europe)", "smtp.zoho.eu", 465, "ssl", None, "Adresse Zoho complète", "Mot de passe d'application Zoho", "", "https://accounts.zoho.eu/"),
    "smtp": _f("Autre serveur SMTP", "", 587, "starttls", None, "Identifiant", "Mot de passe ou clé",
               "Indiquez l'adresse et le port donnés par votre fournisseur (465 = SSL, 587 = STARTTLS).", ""),
}


def actuel() -> dict:
    """Le fournisseur choisi (Gmail si rien n'est enregistré). Ne contient jamais la clé."""
    m = coffre.lire().get("messagerie") or {}
    f = m.get("fournisseur") if m.get("fournisseur") in FOURNISSEURS else "gmail"
    return {"fournisseur": f, "identifiant": m.get("identifiant", ""), "hote": m.get("hote", ""), "port": m.get("port", 0),
            "cle_enregistree": bool(m.get("cle"))}


def est_gmail() -> bool:
    return actuel()["fournisseur"] == "gmail"


def vue():
    return {"actuel": actuel(), "fournisseurs": [{"id": k} | {x: v[x] for x in ("nom", "hote", "port", "aide", "site", "libelle_identifiant", "libelle_cle")}
                                                 | {"identifiant_fixe": bool(v["identifiant_fixe"])} for k, v in FOURNISSEURS.items()]}


def enregistrer(d: dict):
    f = str(d.get("fournisseur", ""))
    if f not in FOURNISSEURS:
        raise ValueError("fournisseur inconnu")
    if f == "gmail":
        coffre.oublier("messagerie"); return
    ancien = coffre.lire().get("messagerie") or {}
    meme = ancien.get("fournisseur") == f
    cle = str(d.get("cle") or "").strip()[:500]
    if not cle and not meme:
        raise ValueError("collez la clé de ce fournisseur")
    F = FOURNISSEURS[f]
    identifiant = str(d.get("identifiant") or "").strip()[:200]
    if not F["identifiant_fixe"] and not identifiant:
        raise ValueError(F["libelle_identifiant"].lower() + " manquant")
    valeur = {"fournisseur": f, "identifiant": identifiant, "cle": cle or ancien.get("cle", "")}
    if f == "smtp":
        hote = str(d.get("hote") or "").strip().lower()[:200]
        if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}", hote):
            raise ValueError("adresse du serveur SMTP incomplète (ex. smtp.monfournisseur.fr)")
        try:
            port = int(d.get("port") or 587)
        except ValueError:
            raise ValueError("le port est un nombre (465 ou 587)")
        if port not in (25, 465, 587, 2525):
            raise ValueError("port attendu : 465, 587, 2525 ou 25")
        valeur |= {"hote": hote, "port": port}
    coffre.garder("messagerie", valeur)


def oublier():
    coffre.oublier("messagerie")


def parametres(c=None) -> dict:
    """Hôte, port, sécurité, identifiant et mot de passe à utiliser pour l'envoi."""
    m = coffre.lire().get("messagerie") or {}
    f = m.get("fournisseur") if m.get("fournisseur") in FOURNISSEURS else "gmail"
    F = FOURNISSEURS[f]
    if f == "gmail":
        from .base import config
        c = c or config()
        mdp = c.get("gmail", "mot_de_passe_application", fallback="").replace(" ", "")
        if not mdp:
            raise RuntimeError("mot de passe d'application Gmail absent : terminez « Réglages → Envoi des e-mails »")
        return {"fournisseur": f, "hote": F["hote"], "port": F["port"], "securite": "ssl", "identifiant": c.get("identite", "email"), "mdp": mdp}
    if not m.get("cle"):
        raise RuntimeError(f"clé {F['nom']} absente : terminez « Réglages → Envoi des e-mails »")
    ident = F["identifiant_fixe"]
    ident = m["cle"] if ident == "=cle" else (ident or m.get("identifiant", ""))
    port = int(m.get("port") or F["port"])
    return {"fournisseur": f, "hote": m.get("hote") or F["hote"], "port": port, "securite": "ssl" if port == 465 else "starttls",
            "identifiant": ident, "mdp": m["cle"]}


def ouvrir(p: dict, contexte=None, timeout=60):
    """Ouvre et authentifie la connexion SMTP du fournisseur."""
    contexte = contexte or ssl.create_default_context()
    if p["securite"] == "ssl":
        s = smtplib.SMTP_SSL(p["hote"], p["port"], context=contexte, timeout=timeout)
    else:
        s = smtplib.SMTP(p["hote"], p["port"], timeout=timeout)
        s.starttls(context=contexte)
    s.login(p["identifiant"], p["mdp"])
    return s


def tester():
    """Se connecte au fournisseur et s'authentifie, sans envoyer de message."""
    from .base import contexte_ssl
    try:
        p = parametres()
    except RuntimeError as e:
        return {"ok": False, "message": str(e)}
    nom = FOURNISSEURS[p["fournisseur"]]["nom"]
    try:
        ouvrir(p, contexte_ssl(), timeout=30).quit()
    except smtplib.SMTPAuthenticationError:
        return {"ok": False, "message": f"{nom} refuse l'identifiant ou la clé"}
    except (OSError, smtplib.SMTPException, ssl.SSLError) as e:
        return {"ok": False, "message": f"connexion à {nom} impossible ({type(e).__name__}) : Internet est-il disponible ?"}
    return {"ok": True, "message": f"{nom} accepte la clé. Aucun message n'a été envoyé. L'adresse d'envoi doit être validée chez {nom}."}
