"""Tous les réglages se font dans le logiciel. Ils restent sur cet ordinateur ; le mot de passe Gmail est chiffré (Windows)
ou gardé dans un fichier lisible par le seul utilisateur (macOS, Linux). Il n'est jamais réaffiché."""
import imaplib, json, re, smtplib, ssl
from .base import DATA, JOURS, config, contexte_ssl
from . import coffre, formules

CHAMPS = {"identite": ("nom", "marque", "adresse", "telephone", "email", "offre"),
          "regles": ("max_par_jour", "jours", "heure_debut", "heure_fin", "ecart_minutes"), "formule": ("niveau",),
          "recherche": ("metiers", "villes"), "ia": ("mode", "adresse", "modele"), "tarifs": ("site", "abonnement")}
OBLIGATOIRES = [("nom", "votre nom"), ("marque", "le nom de votre agence"), ("adresse", "votre adresse"), ("telephone", "votre téléphone"),
                ("email", "votre adresse e-mail d'envoi"), ("offre", "votre tarif")]

def manques():
    c = config()
    return [libelle for k, libelle in OBLIGATOIRES if not c.get("identite", k, fallback="").strip()]

def vue():
    c = config()
    return {"valeurs": {s: {k: c.get(s, k, fallback="") for k in cles} for s, cles in CHAMPS.items()},
            "formules": formules.vue(c), "gmail_enregistre": bool(c.get("gmail", "mot_de_passe_application", fallback="")), "manques": manques(), "dossier": str(DATA)}

def enregistrer(d):
    actuel = {}
    f = DATA / "reglages.json"
    if f.exists():
        try:
            actuel = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    for section, cles in CHAMPS.items():
        for k in cles:
            if k in (d.get(section) or {}):
                v = str(d[section][k]).replace("\r", " ").replace("\n", " ").strip()[:600]
                if k in ("heure_debut", "heure_fin") and not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", v):
                    raise ValueError("les heures s'écrivent comme 08:30")
                if section == "formule":
                    if v not in formules.FORMULES:
                        raise ValueError("formule inconnue")
                    if v != "standard" and not formules.proprietaire():
                        raise ValueError("cette formule n'est pas encore ouverte : le paiement sera disponible bientôt")
                if k in ("max_par_jour", "ecart_minutes") and v:
                    v = str(max(1, int(v)))                # la formule fixe les limites ; on ne peut que ralentir
                if k == "jours":
                    v = ",".join(j for j in JOURS if j in v.lower())
                    if not v:
                        raise ValueError("choisissez au moins un jour (lun, mar, …)")
                if k == "email" and v and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", v):
                    raise ValueError("adresse e-mail incomplète")
                actuel.setdefault(section, {})[k] = v
    f.write_text(json.dumps(actuel, ensure_ascii=False, indent=1), encoding="utf-8")
    mdp = str(d.get("mot_de_passe_application") or "").replace(" ", "")
    if mdp:
        if not re.fullmatch(r"[A-Za-z]{16}", mdp):
            raise ValueError("un mot de passe d'application Google compte 16 lettres (ce n'est pas votre mot de passe habituel)")
        coffre.garder("gmail", {"mot_de_passe": mdp})

def choisir_modele(d):
    """Le « cerveau » de Clipia : aucun, sur cet ordinateur (Ollama), ou en ligne avec la clé de l'utilisateur."""
    mode = d.get("mode")
    modele = str(d.get("modele", "")).strip()[:100]
    if mode == "aucun":
        enregistrer({"ia": {"mode": "aucun"}}); coffre.oublier("ia")
    elif mode == "local":
        if not modele:
            raise ValueError("choisissez un modèle")
        enregistrer({"ia": {"mode": "local", "adresse": "http://localhost:11434/v1", "modele": modele}}); coffre.oublier("ia")
    elif mode == "enligne":
        adresse = str(d.get("adresse", "")).strip().rstrip("/")[:300]
        cle = str(d.get("cle", "")).strip()[:400]
        if not adresse.startswith("https://") or not modele:
            raise ValueError("il faut une adresse en https:// et le nom du modèle")
        ancien = coffre.lire().get("ia") or {}
        if not cle and ancien.get("adresse") != adresse:
            raise ValueError("saisissez votre clé pour ce service")
        enregistrer({"ia": {"mode": "enligne", "adresse": adresse, "modele": modele}})
        if cle:
            coffre.garder("ia", {"cle": cle, "adresse": adresse})
    else:
        raise ValueError("choix inconnu")

def oublier_gmail():
    coffre.oublier("gmail")

def tester():
    """Vérifie la connexion Gmail (envoi et lecture) sans envoyer le moindre message."""
    from . import messagerie
    if not messagerie.est_gmail():
        return messagerie.tester()
    c = config()
    adresse, mdp = c.get("identite", "email", fallback=""), c.get("gmail", "mot_de_passe_application", fallback="")
    if not adresse or not mdp:
        return {"ok": False, "message": "enregistrez d'abord l'adresse Gmail et son mot de passe d'application"}
    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, context=contexte_ssl(), timeout=30) as s:
            s.login(adresse, mdp)
        m = imaplib.IMAP4_SSL("imap.gmail.com", ssl_context=contexte_ssl(), timeout=30)
        m.login(adresse, mdp); m.logout()
    except (smtplib.SMTPAuthenticationError, imaplib.IMAP4.error):
        return {"ok": False, "message": "Gmail refuse l'adresse ou le mot de passe d'application"}
    except (OSError, smtplib.SMTPException, ssl.SSLError) as e:
        return {"ok": False, "message": f"connexion impossible ({type(e).__name__}) : Internet est-il disponible ?"}
    return {"ok": True, "message": "Gmail est relié : envoi et lecture fonctionnent. Aucun message n'a été envoyé."}
