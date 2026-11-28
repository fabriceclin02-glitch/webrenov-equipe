"""Un nouvel utilisateur : logiciel vierge, ses propres réglages et son propre Gmail, que personne d'autre ne voit.
Aucune connexion à Gmail : les messages partent vers un faux serveur local."""
import email, json, os, socketserver, sys, tempfile, threading, urllib.error, urllib.request
from email.policy import default

tmp = tempfile.mkdtemp()
RECUS = []


class FauxSMTP(socketserver.StreamRequestHandler):
    def handle(self):
        dire = lambda t: self.wfile.write((t + "\r\n").encode())
        dire("220 essai")
        while True:
            l = self.rfile.readline()
            c = l.decode("utf-8", "replace").strip().upper()
            if not l or c.startswith("QUIT"):
                dire("221 fin"); return
            if c.startswith("DATA"):
                dire("354 go"); corps = b""
                for x in iter(self.rfile.readline, b".\r\n"):
                    corps += x
                RECUS.append(email.message_from_bytes(corps, policy=default))
            dire("250 ok")


smtp = socketserver.ThreadingTCPServer(("127.0.0.1", 0), FauxSMTP); smtp.daemon_threads = True
threading.Thread(target=smtp.serve_forever, daemon=True).start()
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_SMTP=f"127.0.0.1:{smtp.server_address[1]}", WEBRENOV_IMAP="aucun",
                  WEBRENOV_INTERNET="1", WEBRENOV_SANS_BOUCLE="1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import chef, expediteur, reglages
from equipe.base import config, db
import serveur


def ok(c, m):
    print(("OK    " if c else "ÉCHEC ") + m, flush=True)
    if not c:
        sys.exit(1)


s = serveur.preparer(0)
threading.Thread(target=s.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{s.server_port}"


def appel(chemin, corps=None):
    entetes = {"X-WR": "1"} if corps is not None else {}
    try:
        with urllib.request.urlopen(urllib.request.Request(url + chemin, data=None if corps is None else json.dumps(corps).encode(), headers=entetes), timeout=60) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


v = reglages.vue()
ok(not any(v["valeurs"]["identite"].values()) and not v["gmail_enregistre"] and len(v["manques"]) == 6, "à l'installation : aucun nom, aucune adresse, aucun compte")
ok(not config().get("gmail", "mot_de_passe_application") and not config().get("reprise", "base"), "aucun mot de passe ni lien vers un autre outil")
ok(db().execute("SELECT COUNT(*) FROM bloques").fetchone()[0] == 0 and db().execute("SELECT COUNT(*) FROM prospects").fetchone()[0] == 0, "aucune donnée de quelqu'un d'autre")
ok("réglages incomplets" in expediteur.peut_envoyer(db(), _c := config(), chef.charger()["paul"]["reglages"] | {})[1] or "horaires" in expediteur.peut_envoyer(db(), _c, {})[1],
   "rien ne peut partir avant les réglages")
code, texte = appel("/api/reglages/enregistrer", {"identite": {"nom": "Camille Durand", "marque": "Agence Nouvelle", "adresse": "1 rue Exemple, 75000 Paris",
                    "telephone": "01 00 00 00 00", "email": "nouvel.utilisateur@gmail.com", "offre": "500 € à la commande"},
                    "regles": {"max_par_jour": "99", "ecart_minutes": "1", "heure_debut": "00:00", "heure_fin": "23:59", "jours": "lun,mar,mer,jeu,ven,sam,dim"},
                    "recherche": {"villes": "Paris"}, "mot_de_passe_application": "abcd efgh ijkl mnop"})
ok(code == 200 and not reglages.manques(), "le nouvel utilisateur enregistre ses réglages depuis l'écran")
c = config()
import datetime as dt
from equipe import formules, outils, studio
ok(formules.jours_d_essai_restants() == 30 and formules.limites(c) == (10, 20), "30 jours gratuits à l'installation, 10 envois par jour au plus")
ok(not formules.ouvert(c, dt.date.today() + dt.timedelta(days=30)) and formules.ouvert(c, dt.date.today() + dt.timedelta(days=29)), "l'essai se termine au bout de 30 jours")
ok([v_[3] for v_ in formules.FORMULES.values()] == ["9,90 € par mois", "19,90 € par mois"], "à partir de 9,90 € par mois, illimité à 19,90 €")
ok(appel("/api/reglages/enregistrer", {"formule": {"niveau": "illimite"}})[0] == 400, "l'illimité n'est pas ouvert sans paiement")
L = json.loads(appel("/api/outils")[1])
ok({"gimp", "ffmpeg", "blender", "audacity", "ollama", "comfyui", "acestep"} <= {o["id"] for o in L} and all(o["site"].startswith("https://") for o in L), "boîte à outils proposée au choix")
ok(outils.commande(outils.CATALOGUE[1], "win32")[:4] == ["winget", "install", "-e", "--id"] and not any("--accept" in x for o in outils.CATALOGUE for x in outils.commande(o, "win32")),
   "installation par l'outil officiel, sans accepter les conditions à la place de l'utilisateur")
ok(appel("/api/outils/installer", {"id": "format c:"})[0] == 400, "seuls les outils du catalogue s'installent")
if outils.ffmpeg():
    ok((studio.CREATIONS / studio.creer("clip", "Entreprise Essai")[0]).stat().st_size > 10000, "un agent monte seul un clip avec FFmpeg")
ok(c.get("identite", "email") == "nouvel.utilisateur@gmail.com" and c.get("gmail", "mot_de_passe_application") == "abcdefghijklmnop", "les agents utilisent SON adresse et SON mot de passe")
brut = open(os.path.join(tmp, "connexions.json"), encoding="utf-8").read()
ok("abcdefghijklmnop" not in brut + open(os.path.join(tmp, "reglages.json"), encoding="utf-8").read() if os.name == "nt" else "abcdefghijklmnop" not in open(os.path.join(tmp, "reglages.json"), encoding="utf-8").read(),
   "le mot de passe est protégé sur le disque")
ok(all("abcdefghijklmnop" not in appel(p)[1] for p in ("/api/reglages", "/api/etat", "/api/gestion")), "le mot de passe n'est jamais renvoyé à l'écran")
ok(appel("/api/reglages/enregistrer", {"mot_de_passe_application": "monmotdepasse123"})[0] == 400, "un mot de passe ordinaire est refusé")
dossier = os.path.join(tmp, "dossiers", "essai"); os.makedirs(dossier)
maquette, video = os.path.join(dossier, "m.html"), os.path.join(dossier, "v.mp4")
open(maquette, "w").write("<p>essai</p>"); open(video, "wb").write(b"0" * 100)
con = db(); con.execute("INSERT INTO prospects(url,domaine,nom,email,defauts,etat,maquette,video) VALUES('https://x.invalid/','x.invalid','Client Essai','contact@x.invalid','[\"défaut\"]','pret',?,?)", (maquette, video)); con.commit(); con.close()
A = chef.charger(); A["paul"]["reglages"]["pause"] = False; chef.sauver(A)
ok(expediteur.tourner(chef.charger()["paul"]["reglages"]) == 1, "envoi vers le faux serveur")
m = RECUS[0]; corps = m.get_body(("plain",)).get_content()
ok("nouvel.utilisateur@gmail.com" in m["From"] and "Camille Durand" in corps and "500 €" in corps and "STOP" in corps, "le mail porte son adresse, son nom et son tarif")
ok(appel("/api/reglages/oublier", {})[0] == 200 and not reglages.vue()["gmail_enregistre"], "le compte peut être retiré")
ok(all(appel(p)[0] == 200 for p in ("/", "/reglages", "/gestion", "/classique")), "tous les écrans répondent")
from equipe import bureau, coffre, ia
ok(appel("/api/agent/clipia/message", {"texte": "fais le bilan"})[0] == 200 and "Bilan" in bureau._lire("SELECT texte FROM messages WHERE agent='clipia' ORDER BY id DESC LIMIT 1")[0]["texte"], "on parle à Clipia depuis le bureau")
page = appel("/")[1]
ok("Rejoignez-nous pour l'avenir" in page and "github.io/clipia/" in page and 'id="sphere"' in page, "animation 3D, slogan et lien Clipia X10 présents")
cle = "cle-d-essai-" + "x" * 20
ok(appel("/api/ia/choisir", {"mode": "enligne", "adresse": "http://pas-securise", "modele": "m", "cle": cle})[0] == 400, "service en ligne non sécurisé refusé")
ok(appel("/api/ia/choisir", {"mode": "enligne", "adresse": "https://service.invalid/v1", "modele": "m", "cle": cle})[0] == 200, "service en ligne avec sa clé enregistré")
ok(cle not in appel("/api/ia")[1] and all(k == "" for a, m, k in ia._adresses() if "service.invalid" not in a), "la clé n'est jamais réaffichée ni envoyée ailleurs")
ok(appel("/api/ia/telecharger", {"modele": "n-importe-quoi"})[0] == 400, "seuls les modèles proposés se téléchargent")
ok(appel("/api/ia/choisir", {"mode": "aucun"})[0] == 200 and ia.disponible() is None, "choix « aucun modèle » respecté")
s.shutdown()
print("TOUT EST BON")
