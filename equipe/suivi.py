"""Camille, le suivi : lit les réponses, les STOP et les rebonds dans Gmail (lecture seule)."""
import email, re
from email.header import decode_header, make_header
from .base import db, journal, config, internet_ok, bloquer, maintenant
from .expediteur import imap_connexion, dossier_tous

REFUS = re.compile(r"\bstop\b|pas intéress|ne m'intéresse|aucun besoin|besoin de rien|déjà un site|ne plus (me )?contacter|désinscri", re.I)
INTERET = re.compile(r"intéress|rappel|appelez|rendez-vous|devis|combien|tarif|d'accord|ok pour", re.I)

def texte_de(msg):
    for part in msg.walk():
        if part.get_content_type() == "text/plain":
            try:
                return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
            except Exception:
                pass
    return ""

def premiere_partie(t):
    return re.split(r"\n(?:Le .{5,80} a écrit|On .{5,80} wrote|-----|De :|From:)", t)[0].strip()

def tourner(reglages=None):
    con = db(); c = config()
    if not internet_ok():
        journal("Camille", "Pas d'Internet : suivi reporté.", action="attente"); return 0
    try:
        m = imap_connexion(c)
    except Exception as e:
        journal("Camille", f"Connexion Gmail impossible : {e}", action="erreur"); return 0
    if not m:
        journal("Camille", "Mot de passe d'application Gmail absent : je ne peux pas lire les réponses.", action="attente"); return 0
    n = 0
    try:
        m.select("INBOX", readonly=True)
        for p in con.execute("SELECT * FROM prospects WHERE etat='envoye'").fetchall():
            depuis = p["envoye_le"][:10]
            d = __import__("datetime").date.fromisoformat(depuis).strftime("%d-%b-%Y")
            typ, ids = m.search(None, "FROM", f'"{p["email"]}"', "SINCE", d)
            for i in (ids[0].split() if ids and ids[0] else []):
                typ, data = m.fetch(i, "(BODY.PEEK[])")
                msg = email.message_from_bytes(data[0][1])
                mid = msg.get("Message-ID", str(i))
                if con.execute("SELECT 1 FROM reponses WHERE url=? AND sujet=? AND quand=?", (p["url"], str(make_header(decode_header(msg.get("Subject","")))), msg.get("Date",""))).fetchone():
                    continue
                corps = premiere_partie(texte_de(msg))
                genre = "refus" if REFUS.search(corps) else "interesse" if INTERET.search(corps) else "reponse"
                con.execute("INSERT INTO reponses(url,email,quand,sujet,extrait,type) VALUES(?,?,?,?,?,?)",
                            (p["url"], p["email"], msg.get("Date", ""), str(make_header(decode_header(msg.get("Subject", "")))), corps[:800], genre))
                con.execute("UPDATE prospects SET reponse=1, stop=? WHERE url=?", (1 if genre == "refus" else p["stop"], p["url"]))
                if genre == "refus":
                    bloquer(con, p["email"], "STOP / refus")
                con.commit(); n += 1
                journal("Camille", f"Réponse de {p['nom']} ({ {'refus':'refus / STOP','interesse':'semble intéressé','reponse':'à lire'}[genre] }) : « {corps[:120]} »", p["url"], "reponse")
        m.select(dossier_tous(m), readonly=True)
        typ, ids = m.search(None, "FROM", '"mailer-daemon"', "SINCE", (maintenant() - __import__("datetime").timedelta(days=14)).strftime("%d-%b-%Y"))
        for i in (ids[0].split() if ids and ids[0] else []):
            typ, data = m.fetch(i, "(BODY.PEEK[])")
            t = texte_de(email.message_from_bytes(data[0][1]))
            for p in con.execute("SELECT * FROM prospects WHERE etat='envoye' AND rebond=0").fetchall():
                if p["email"] in t.lower():
                    con.execute("UPDATE prospects SET rebond=1 WHERE url=?", (p["url"],)); bloquer(con, p["email"], "rebond")
                    con.commit(); n += 1
                    journal("Camille", f"Mail non distribué à {p['email']} ({p['nom']}) : à appeler{(' au ' + p['tel']) if p['tel'] else ''}.", p["url"], "rebond")
    finally:
        m.logout()
    return n
