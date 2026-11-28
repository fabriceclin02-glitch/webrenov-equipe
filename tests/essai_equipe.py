"""Essai complet sur des données jetables, sans Internet et sans Gmail : aucun mail ne peut partir."""
import json, os, sys, tempfile, threading, urllib.request, urllib.error
tmp = tempfile.mkdtemp()
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_HORS_LIGNE="1", WEBRENOV_IMAP="aucun", WEBRENOV_SANS_BOUCLE="1", WEBRENOV_BASE_EXISTANTE=os.path.join(tmp, "aucune"))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import chef, clipia, projets, studio, expediteur
from equipe.base import db
import serveur
projets.base_projets().close()
ok = lambda c, m: print(("OK  " if c else "ÉCHEC ") + m) or (None if c else sys.exit(1))

A = chef.charger()
ok(list(A) == ["atlas", "margaux", "hugo", "ines", "leo", "nina", "paul", "camille"], "8 agents de base")
ok(A["paul"]["reglages"]["pause"] is True, "envois suspendus au départ")
for ordre in ("crée un projet pour la pizzeria Da Marco", "mets Hugo en pause", "donne à Inès la tâche : vérifier les sites de Sedan",
              "crée un flyer pour Boulangerie Exemple", "que fait Léo ?", "fais le bilan", "qui faut-il relancer ?", "qu'est-ce qu'il reste à faire ?"):
    print("  >", ordre, "\n    ", clipia.repondre("clipia", ordre)[:210])
A = chef.charger()
ok({"rosa", "enzo"} <= set(A), "le projet restaurant ajoute Rosa et Enzo")
ok(A["hugo"]["reglages"]["actif"] is False, "Hugo mis en pause par Clipia")
clipia.repondre("clipia", "reprends Hugo"); clipia.repondre("clipia", "renomme Paul en Victor")
ok(chef.charger()["hugo"]["reglages"]["actif"] and chef.charger()["paul"]["nom"] == "Victor", "reprise et renommage")
avant = sum(m["etat"] == "a_faire" for m in projets.missions())
chef.executer_missions(chef.charger())
faites = [m for m in projets.missions() if m["etat"] == "fait"]
ok(faites and all((studio.CREATIONS / m["fichier"]).exists() for m in faites), f"{len(faites)} tâche(s) de création exécutée(s) sur {avant}")
for g in ("carte", "reseaux", "logiciel", "flyer"):
    studio.creer(g, "Entreprise <Essai>", "restaurant", accroche="Une accroche d'essai assez longue pour passer à la ligne", telephone="06 00 00 00 00", ville="Exempleville")
ok(len(studio.liste()) >= 9, f"{len(studio.liste())} fichiers au studio")
clipia.repondre("clipia", "tout arrêter")
ok(chef.arrete() and chef.cycle(force=True) == "tout est arrêté", "tout arrêter bloque les cycles")
clipia.repondre("clipia", "reprends tout")
print("  cycle hors ligne :", chef.cycle(force=True))
ok(db().execute("SELECT COUNT(*) FROM prospects WHERE envoye_le IS NOT NULL").fetchone()[0] == 0, "aucun envoi")
serveur.etat()

from http.server import ThreadingHTTPServer
s = ThreadingHTTPServer(("127.0.0.1", 0), serveur.H); threading.Thread(target=s.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{s.server_port}"
def code(chemin, entetes=None, corps=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url + chemin, data=None if corps is None else json.dumps(corps).encode(), headers=entetes or {}), timeout=20) as r:
            return r.status, r.headers
    except urllib.error.HTTPError as e:
        return e.code, e.headers
ok(code("/api/etat")[0] == 200 and code("/")[0] == 200, "tableau de bord servi")
ok(code("/api/etat", {"Host": "pirate.example"})[0] == 403, "autre nom d'hôte refusé")
ok(code("/api/cycle", {}, {})[0] == 403, "ordre venu d'un autre site refusé")
ok(code("/creation?p=../webrenov.db")[0] == 404, "aucune lecture hors du dossier des créations")
ok(code("/api/relancer", {"X-WR": "1"}, {"url": "x"})[0] == 200, "relance sans dossier : sans effet")
s.shutdown()
if "--demo" in sys.argv:                      # sert ces données d'essai pour regarder l'écran
    srv = ThreadingHTTPServer(("127.0.0.1", 8797), serveur.H); threading.Timer(600, srv.shutdown).start(); print("PRET", flush=True); srv.serve_forever()
print("TOUT EST BON")
