"""Agents Clipia sur AWS : liaison, code jamais réaffiché, mission suivie jusqu'au bout. Le serveur AWS est imité en local."""
import json, os, sys, tempfile, threading, time, urllib.request
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
tmp = tempfile.mkdtemp()
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_HORS_LIGNE="1", WEBRENOV_IMAP="aucun", WEBRENOV_SANS_BOUCLE="1", WEBRENOV_BASE_EXISTANTE=os.path.join(tmp, "aucune"))
for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(v, None)
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import aws, coffre
import serveur
ok = lambda c, m: print(("OK  " if c else "ÉCHEC ") + m) or (None if c else sys.exit(1))
def refuse(f, m):
    try:
        f()
    except ValueError:
        return ok(True, m)
    ok(False, m)

CODE = "1234567890123456"
recu = []
class FauxClipia(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def autorise(self):
        if self.headers.get("Authorization") != "Bearer " + CODE:
            self.send_response(401); self.end_headers(); return False
        return True
    def do_GET(self):
        if not self.autorise(): return
        corps = json.dumps({"agents": [{"id": "pilote"}, {"id": "autonome"}, {"id": "developpeur"}], "evenements": []}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(corps))); self.end_headers(); self.wfile.write(corps)
    def do_POST(self):
        if not self.autorise(): return
        recu.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
        for e in ({"type": "plan", "etapes": [1, 2]}, {"type": "etape", "titre": "Ouvrir Google"}, {"type": "phase", "texte": "Lecture des résultats"},
                  {"type": "termine", "synthese": "10 artisans trouvés, liste écrite dans artisans.csv"}):
            self.wfile.write(f"data: {json.dumps(e)}\n\n".encode()); self.wfile.flush(); time.sleep(0.05)

# le faux serveur AWS écoute en http local : on autorise http://127.0.0.1 pour l'essai seulement
srv = ThreadingHTTPServer(("127.0.0.1", 0), FauxClipia); threading.Thread(target=srv.serve_forever, daemon=True).start()
ADR = f"http://127.0.0.1:{srv.server_address[1]}"

ok(not aws.vue()["relie"], "pas relié au départ")
refuse(lambda: aws.confier("chercher des artisans"), "mission refusée tant que rien n'est relié")
refuse(lambda: aws.enregistrer({"adresse": "http://exemple.fr", "code": CODE}), "adresse non https refusée")
refuse(lambda: aws.enregistrer({"adresse": "https://1-2-3-4.sslip.io", "code": "abc"}), "code non numérique refusé")
refuse(lambda: aws.enregistrer({"adresse": "https://1-2-3-4.sslip.io"}), "code obligatoire la première fois")
aws.enregistrer({"adresse": "https://1-2-3-4.sslip.io/agents", "code": "1234 5678 9012 3456"})
ok(aws.vue()["adresse"] == "https://1-2-3-4.sslip.io" and CODE not in json.dumps(aws.vue()), "adresse nettoyée, code jamais renvoyé à l'écran")
ok(aws.ordre("AWS : cherche des artisans à Sedan") == "cherche des artisans à Sedan" and aws.ordre("agents aws, ouvre Google") == "ouvre Google"
   and aws.ordre("bonjour Clipia") is None, "« AWS : … » reconnu, le reste non")

coffre.garder("aws", {"adresse": ADR, "code": "0000000000000000"})
ok(not aws.tester()["ok"] and "refuse" in aws.tester()["message"], "mauvais code : refusé par le serveur")
coffre.garder("aws", {"adresse": ADR, "code": CODE})
t = aws.tester(); ok(t["ok"] and "3 agent" in t["message"], "bon code : " + t["message"])
r = aws.confier("Cherche 10 artisans du bâtiment à Sedan", attendre=True)
m = aws.vue()["missions"][0]
ok(recu and recu[-1]["objectif"].startswith("Cherche 10") and m["etat"] == "terminé" and "artisans.csv" in m["resultat"] and "Ouvrir Google" in m["etapes"], "mission envoyée, suivie et terminée")

# par le serveur du logiciel : « AWS : … » écrit par le propriétaire
h = serveur.preparer(0); threading.Thread(target=h.serve_forever, daemon=True).start(); port = h.server_address[1]
def post(chemin, corps):
    q = urllib.request.Request(f"http://localhost:{port}{chemin}", data=json.dumps(corps).encode(), headers={"Content-Type": "application/json", "X-WR": "1"})
    with urllib.request.urlopen(q, timeout=30) as x:
        return json.loads(x.read())
rep = post("/api/clipia", {"texte": "AWS : ouvre le site de la mairie de Flize"})
time.sleep(1)
ok("confiée" in rep["reponse"] and recu[-1]["objectif"] == "ouvre le site de la mairie de Flize", "« AWS : … » à Clipia lance la mission")
with urllib.request.urlopen(f"http://localhost:{port}/api/aws", timeout=10) as x:
    ok(CODE not in x.read().decode(), "/api/aws ne renvoie jamais le code")
aws.oublier(); ok(not aws.vue()["relie"], "délier efface le code")
srv.shutdown(); h.shutdown()
print("Tous les essais AWS sont passés.")
