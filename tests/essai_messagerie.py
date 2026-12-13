"""Fournisseurs d'e-mail : choix, clés au coffre, jamais réaffichées, et envoi complet vers un faux serveur SMTP local (aucun vrai compte)."""
import base64, json, os, socketserver, sys, tempfile, threading, smtplib
tmp = tempfile.mkdtemp()
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_HORS_LIGNE="1", WEBRENOV_IMAP="aucun", WEBRENOV_SANS_BOUCLE="1", WEBRENOV_BASE_EXISTANTE=os.path.join(tmp, "aucune"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import messagerie, coffre, expediteur, reglages
from equipe.base import config
ok = lambda c, m: print(("OK  " if c else "ÉCHEC ") + m) or (None if c else sys.exit(1))
def refuse(f, m):
    try:
        f()
    except (ValueError, RuntimeError):
        return ok(True, m)
    ok(False, m)

ok(messagerie.actuel()["fournisseur"] == "gmail", "Gmail par défaut")
ok(len(messagerie.vue()["fournisseurs"]) >= 12, f"{len(messagerie.vue()['fournisseurs'])} fournisseurs proposés")
refuse(lambda: messagerie.parametres(), "sans mot de passe Gmail : envoi refusé avec un message clair")
refuse(lambda: messagerie.enregistrer({"fournisseur": "inconnu"}), "fournisseur inconnu refusé")
refuse(lambda: messagerie.enregistrer({"fournisseur": "brevo", "identifiant": "x@y.fr"}), "clé obligatoire")
refuse(lambda: messagerie.enregistrer({"fournisseur": "brevo", "cle": "xkeysib-abc"}), "identifiant obligatoire quand le fournisseur en demande un")
refuse(lambda: messagerie.enregistrer({"fournisseur": "smtp", "identifiant": "a", "cle": "b", "hote": "pas un hote"}), "serveur SMTP invalide refusé")
refuse(lambda: messagerie.enregistrer({"fournisseur": "smtp", "identifiant": "a", "cle": "b", "hote": "smtp.exemple.fr", "port": "8080"}), "port invalide refusé")

CLE = "SG.cle-de-test-" + "z" * 30
messagerie.enregistrer({"fournisseur": "sendgrid", "cle": CLE})
p = messagerie.parametres()
ok(p["hote"] == "smtp.sendgrid.net" and p["port"] == 587 and p["identifiant"] == "apikey" and p["mdp"] == CLE and p["securite"] == "starttls", "SendGrid : relais, port, identifiant « apikey »")
ok(CLE not in json.dumps(messagerie.vue()) and messagerie.vue()["actuel"]["cle_enregistree"], "la clé n'est jamais renvoyée à l'écran")
messagerie.enregistrer({"fournisseur": "sendgrid"})
ok(messagerie.parametres()["mdp"] == CLE, "champ vide : la clé enregistrée est gardée")
messagerie.enregistrer({"fournisseur": "postmark", "cle": "jeton-postmark"})
ok(messagerie.parametres()["identifiant"] == "jeton-postmark", "Postmark : le jeton sert d'identifiant et de mot de passe")
messagerie.enregistrer({"fournisseur": "resend", "cle": "re_123"})
ok(messagerie.parametres()["securite"] == "ssl" and messagerie.parametres()["port"] == 465, "Resend : SSL 465")
messagerie.enregistrer({"fournisseur": "mailjet", "identifiant": "pub", "cle": "sec"})
ok(messagerie.parametres()["identifiant"] == "pub", "Mailjet : clé publique en identifiant")
ok(expediteur.imap_connexion(config()) is None, "autre fournisseur : on ne lit pas Gmail (pas de faux blocage des envois)")
messagerie.enregistrer({"fournisseur": "smtp", "identifiant": "moi", "cle": "secret", "hote": "smtp.exemple.fr", "port": "465"})
ok(messagerie.parametres()["securite"] == "ssl", "autre serveur : port 465 en SSL")

# faux serveur SMTP local : vérifie l'authentification et reçoit le message
recu = {}
class Faux(socketserver.StreamRequestHandler):
    def ecrire(self, t): self.wfile.write((t + "\r\n").encode())
    def handle(self):
        self.ecrire("220 faux")
        while True:
            l = self.rfile.readline().decode().strip()
            if not l: return
            v = l.split(" ")[0].upper()
            if v == "EHLO": self.ecrire("250-faux"); self.ecrire("250 AUTH PLAIN")
            elif v == "AUTH":
                _, ident, mdp = base64.b64decode(l.split(" ")[2]).decode().split("\0")
                recu["auth"] = (ident, mdp); self.ecrire("235 ok" if mdp == "bon-secret" else "535 non")
            elif v in ("MAIL", "RCPT", "RSET", "NOOP"): self.ecrire("250 ok")
            elif v == "DATA":
                self.ecrire("354 go"); lignes = []
                while True:
                    x = self.rfile.readline()
                    if x in (b".\r\n", b""): break
                    lignes.append(x)
                recu["data"] = b"".join(lignes).decode(errors="replace"); self.ecrire("250 recu")
            elif v == "QUIT": self.ecrire("221 bye"); return
            else: self.ecrire("502 ?")
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Faux); threading.Thread(target=srv.serve_forever, daemon=True).start()
smtplib.SMTP.starttls = lambda self, **k: (220, b"")       # pas de TLS avec le faux serveur
coffre.garder("messagerie", {"fournisseur": "smtp", "identifiant": "agence@exemple.fr", "cle": "mauvais", "hote": "127.0.0.1", "port": srv.server_address[1]})
ok(not messagerie.tester()["ok"] and "refuse" in messagerie.tester()["message"], "mauvaise clé : test refusé, rien n'est envoyé")
coffre.garder("messagerie", {"fournisseur": "smtp", "identifiant": "agence@exemple.fr", "cle": "bon-secret", "hote": "127.0.0.1", "port": srv.server_address[1]})
ok(reglages.tester()["ok"] and "data" not in recu, "bonne clé : test réussi depuis « Réglages » sans envoyer de message")
reglages.enregistrer({"identite": {"nom": "Essai", "marque": "Agence Essai", "email": "agence@exemple.fr"}})
mid = expediteur.envoyer_message(config(), "client@exemple.fr", "Sujet d'essai", "Bonjour,\n\nCorps d'essai.")
ok(recu["auth"] == ("agence@exemple.fr", "bon-secret") and "Sujet d'essai" in recu["data"] and mid, "envoi complet par le fournisseur choisi")
messagerie.oublier()
ok(messagerie.actuel()["fournisseur"] == "gmail" and "messagerie" not in coffre.lire(), "« Revenir à Gmail » efface la clé")
srv.shutdown()
print("Tous les essais de messagerie sont passés.")
