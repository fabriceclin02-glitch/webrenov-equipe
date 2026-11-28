"""Routines, groupes, accords, puis envoi et relance vers un FAUX serveur de mail local : rien ne sort du PC."""
import datetime as dt, email, os, socketserver, sys, tempfile, threading
from email.policy import default

RECUS = []


class FauxSMTP(socketserver.StreamRequestHandler):
    def handle(self):
        dire = lambda t: self.wfile.write((t + "\r\n").encode())
        dire("220 essai"); dest = []
        while True:
            l = self.rfile.readline()
            if not l:
                return
            c = l.decode("utf-8", "replace").strip().upper()
            if c.startswith(("EHLO", "HELO", "MAIL", "RSET", "NOOP")):
                dire("250 ok")
            elif c.startswith("RCPT"):
                dest.append(l.decode().split("<")[1].split(">")[0]); dire("250 ok")
            elif c.startswith("DATA"):
                dire("354 go"); corps = b""
                while True:
                    x = self.rfile.readline()
                    if x in (b".\r\n", b""):
                        break
                    corps += x[1:] if x.startswith(b"..") else x
                RECUS.append((list(dest), email.message_from_bytes(corps, policy=default))); dire("250 ok")
            elif c.startswith("QUIT"):
                dire("221 fin"); return
            else:
                dire("250 ok")


srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FauxSMTP); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
tmp = tempfile.mkdtemp()
base_cfg = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config.exemple.ini"), encoding="utf-8").read()
for champ, valeur in (("nom", "Alex Essai"), ("marque", "Agence Essai"), ("adresse", "1 rue Exemple, 75000 Paris"), ("telephone", "01 00 00 00 00"), ("email", "moi@gmail.com"), ("offre", "500 € à la commande")):
    base_cfg = base_cfg.replace(f"\n{champ} =\n", f"\n{champ} = {valeur}\n", 1)
cfg = base_cfg.replace("jours = lun,mar,mer,jeu,ven,sam", "jours = lun,mar,mer,jeu,ven,sam,dim").replace("heure_debut = 08:30", "heure_debut = 00:00").replace("heure_fin = 19:00", "heure_fin = 23:59")
open(os.path.join(tmp, "config.ini"), "w", encoding="utf-8").write(cfg)
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_CONFIG=os.path.join(tmp, "config.ini"), WEBRENOV_SMTP=f"127.0.0.1:{srv.server_address[1]}",
                  WEBRENOV_IMAP="aucun", WEBRENOV_INTERNET="1", WEBRENOV_BASE_EXISTANTE=os.path.join(tmp, "aucune"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import bureau, chef, expediteur, projets
from equipe.base import db


def ok(c, m):
    print(("OK    " if c else "ÉCHEC ") + m, flush=True)
    if not c:
        sys.exit(1)


projets.base_projets().close(); bureau.base().close()
fil = lambda k: [m for m in bureau._lire("SELECT de,texte FROM messages WHERE agent=? ORDER BY id", (k,))]

# conversations avec chaque agent
for k in chef.charger():
    bureau.dire(k, "Où en es-tu ?")
ok(all(len(fil(k)) == 2 and fil(k)[1]["texte"] for k in chef.charger()), "les 8 agents répondent chacun dans leur conversation")

# routines
ok(bureau.lire_routine("tous les jours à 9h, fais le bilan") == ("fais le bilan", 0, "09:00"), "routine quotidienne comprise")
ok(bureau.lire_routine("toutes les 2 heures qui faut-il relancer ?")[1] == 120, "routine par intervalle comprise")
ok(bureau.lire_routine("toutes les 1 minutes fais le bilan")[1] == 5, "5 minutes au minimum")
bureau.dire("margaux", "toutes les 10 minutes fais le bilan")
r = bureau._lire("SELECT * FROM routines")[0]
ok(not bureau.due(r) and bureau.due(r, dt.datetime.now() + dt.timedelta(minutes=11)), "la routine attend son heure")
bureau.action_routine(r["id"], "tester")
ok("⏰ Routine" in fil("margaux")[-1]["texte"] and bureau._lire("SELECT * FROM routines")[0]["historique"] != "[]", "la routine s'exécute et laisse une trace")
bureau.action_routine(r["id"], "pause"); ok(not bureau.due(bureau._lire("SELECT * FROM routines")[0], dt.datetime.now() + dt.timedelta(days=1)), "une routine en pause ne tourne pas")

# groupes
g = bureau.creer_groupe("Création", ["leo", "nina", "ines"])
bureau.dire_au_groupe(g, "@tous où en êtes-vous ?")
ok({m["de"] for m in fil(f"groupe:{g}")[1:]} == {"leo", "nina", "ines"}, "@tous : chaque membre répond")
n = len(fil(f"groupe:{g}")); bureau.dire_au_groupe(g, "@Nina que fais-tu ?")
ok([m["de"] for m in fil(f"groupe:{g}")[n + 1:]] == ["nina"], "@Nina : elle seule répond")
bureau.dire_au_groupe(g, "crée un flyer pour Fleuriste Exemple")
ok("C'est prêt" in fil(f"groupe:{g}")[-1]["texte"] and fil(f"groupe:{g}")[-1]["de"] == "leo", "une demande de flyer revient à Léo")
try:
    bureau.creer_groupe("x", ["leo"]); ok(False, "groupe d'un seul refusé")
except ValueError:
    ok(True, "groupe d'un seul agent refusé")

# envoi : suspendu, puis accord, puis faux serveur
dossier = os.path.join(tmp, "dossiers", "atelier"); os.makedirs(dossier, exist_ok=True)
maq, vid = os.path.join(dossier, "atelier-maquette.html"), os.path.join(dossier, "video_presentation.mp4")
open(maq, "w", encoding="utf-8").write("<p>essai</p>"); open(vid, "wb").write(b"0" * 5000)
con = db()
con.execute("INSERT INTO prospects(url,domaine,nom,email,tel,ville,defauts,etat,maquette,video) VALUES(?,?,?,?,?,?,?,'pret',?,?)",
            ("https://atelier.invalid/", "atelier.invalid", "Atelier Essai", "contact@atelier.invalid", "", "Sedan", '["défaut d\'essai"]', maq, vid))
con.commit(); con.close()
expediteur.tourner(chef.charger()["paul"]["reglages"])
ok(not RECUS, "envois suspendus : Paul n'envoie rien")
bureau.dire("paul", "active les envois")
a = bureau.etat()["accords"]
ok(len(a) == 1 and chef.charger()["paul"]["reglages"]["pause"], "activer les envois demande un accord")
bureau.decider(a[0]["id"], False); ok(chef.charger()["paul"]["reglages"]["pause"], "refus : toujours suspendus")
bureau.dire("paul", "active les envois"); bureau.decider(bureau.etat()["accords"][0]["id"], True)
ok(not chef.charger()["paul"]["reglages"]["pause"], "accord : envois activés")
ok(expediteur.tourner(chef.charger()["paul"]["reglages"]) == 1 and len(RECUS) == 1, "Paul envoie un dossier au faux serveur")
dest, msg = RECUS[0]
pieces = [p.get_filename() for p in msg.iter_attachments()]
ok(dest == ["contact@atelier.invalid"] and "STOP" in msg.get_body(("plain",)).get_content() and len(pieces) == 2, f"destinataire, mention STOP et pièces jointes {pieces}")
ok(expediteur.tourner(chef.charger()["paul"]["reglages"]) == 0 and len(RECUS) == 1, "jamais deux fois à la même adresse")
con = db(); con.execute("UPDATE prospects SET envoye_le='2020-01-01T10:00:00'"); con.commit(); con.close()
bureau.dire("camille", "relance Atelier Essai")
ac = bureau.etat()["accords"]
ok(len(ac) == 1 and len(RECUS) == 1, "une relance attend ton accord")
bureau.decider(ac[0]["id"], True)
ok(len(RECUS) == 2, "relance envoyée après accord")
bureau.dire("camille", "relance Atelier Essai")
ok(not bureau.etat()["accords"] and len(RECUS) == 2, "pas de seconde relance")
bureau.dire("paul", "mets les envois en pause"); ok(chef.charger()["paul"]["reglages"]["pause"], "pause des envois par message")
chef.arreter(True); ok(bureau.tourner_routines() == 0, "« tout arrêter » bloque aussi les routines")
print("OFFRE ÉCRITE DANS LE MAIL :", [l for l in RECUS[0][1].get_body(("plain",)).get_content().splitlines() if "€" in l][:1])
print("TOUT EST BON")
chef.arreter(False)
bureau.dire("leo", "crée un flyer pour Fleuriste Direct")
from equipe import studio
ok(any(c["nom"] == "flyer-fleuriste-direct.png" for c in studio.liste()), "en discussion directe, le prénom ne se colle pas au nom de l'entreprise")
print("FIN")
