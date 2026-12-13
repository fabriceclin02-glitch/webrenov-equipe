"""Prospection par maquettes (import, audit complet, mail complet, envoi sur confirmation) et pont entre les applications.
Les sites audités, le serveur d'e-mail et l'autre application sont imités en local : aucun vrai site, aucun vrai mail."""
import email, json, os, socketserver, sys, tempfile, threading, urllib.request, urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
tmp = tempfile.mkdtemp()
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_HORS_LIGNE="1", WEBRENOV_IMAP="aucun", WEBRENOV_SANS_BOUCLE="1", WEBRENOV_BASE_EXISTANTE=os.path.join(tmp, "aucune"))
for v in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy"):
    os.environ.pop(v, None)
os.environ["NO_PROXY"] = "127.0.0.1,localhost"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import prospection, projets, reglages, pont
from equipe.base import db, bloquer
import serveur
ok = lambda c, m: print(("OK  " if c else "ÉCHEC ") + m) or (None if c else sys.exit(1))
def refuse(f, m):
    try:
        f()
    except ValueError:
        return ok(True, m)
    ok(False, m)

# ---- deux faux sites : un vieux site plein de défauts, un site propre
VIEUX = """<html><head><title>Accueil</title><script src="/js/jquery-1.8.3.min.js"></script><script>gtag('config','x')</script></head>
<body><h1>Bienvenue</h1><h1>Nos services</h1><p>Lorem ipsum dolor sit amet. Read more</p><img src="a.jpg"><img src="b.jpg"><img src="c.jpg">
<a href="/services">Services</a><a href="/perdu">Ancienne page</a><a href="mailto:contact@vieux.invalid">écrire</a>
<a href="https://plus.google.com/123">Google+</a><p>© 2015 Vieux Garage</p></body></html>"""
PROPRE = """<!doctype html><html lang="fr"><head><meta name="viewport" content="width=device-width"><title>Plombier à Flize — Exemple Plomberie</title>
<meta name="description" content="Plombier chauffagiste à Flize."><meta property="og:image" content="/og.jpg"><link rel="icon" href="/favicon.ico">
<script type="application/ld+json">{}</script></head><body><h1>Exemple Plomberie</h1><p>Horaires : du lundi au vendredi. Demandez un devis.</p>
<form></form><a href="tel:0300000000">Appeler</a><a href="/mentions-legales">Mentions légales</a><a href="/confidentialite">Confidentialité</a>
<img src="x.jpg" alt="Salle de bain"><p>© 2026</p></body></html>"""
class Sites(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        p = self.path
        if p.startswith("/vieux/") or p in ("/services",):
            b, code = VIEUX, 200
        elif p.startswith("/propre/") or p in ("/mentions-legales", "/confidentialite", "/sitemap.xml"):
            b, code = PROPRE, 200
        else:
            b, code = "introuvable", 404
        b = b.encode(); self.send_response(code); self.send_header("Content-Type", "text/html; charset=utf-8"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
sites = ThreadingHTTPServer(("127.0.0.1", 0), Sites); threading.Thread(target=sites.serve_forever, daemon=True).start()
S = f"http://127.0.0.1:{sites.server_address[1]}"

# ---- catalogue livré et import
cat = prospection.catalogues()
ok(len(cat) == 1 and cat[0]["campagne"] == "Flize" and cat[0]["nombre"] == 68, "catalogue livré : 68 maquettes de Flize")
r = prospection.importer("flize")
ok(r["nouveaux"] == 68, "68 maquettes importées")
ok(len(projets.projets()) == 68, "un projet par entreprise (68)")
ok(prospection.importer("flize")["nouveaux"] == 0, "un deuxième import ne crée aucun doublon")
refuse(lambda: prospection.importer("../secret"), "campagne inconnue refusée")
L = prospection.liste()
m0 = L[0]
ok(all(m["maquette"].startswith("https://fabriceclin02-glitch.github.io/webrenov-flize/") for m in L), "chaque fiche pointe vers sa maquette en ligne")
ok(all(m["image"].endswith("/apercu.jpg") for m in L), "chaque fiche a son aperçu")
p = next(x for x in projets.projets() if x["id"] == m0["projet"])
ok("299,90 €" in (p.get("budget") or "") and "59,90 €" in (p.get("budget") or ""), "le budget du projet porte les nouveaux tarifs")

# ---- audit sans site, puis avec un vieux site, puis avec un site propre
a = prospection.auditer(m0["slug"])["audit"]
ok(a["sans_site"] and a["points"][0]["gravite"] == "critique", "sans site connu : audit de la présence en ligne")
refuse(lambda: prospection.modifier(m0["slug"], {"email": "pas-une-adresse"}), "adresse e-mail invalide refusée")
refuse(lambda: prospection.modifier(m0["slug"], {"site": "javascript:alert(1)"}), "adresse de site invalide refusée")
prospection.modifier(m0["slug"], {"site": S + "/vieux/", "email": "contact@vieux.invalid"})
a = prospection.auditer(m0["slug"])["audit"]
titres = " | ".join(x["titre"] for x in a["points"])
for attendu, libelle in (("pas sécurisé", "http sans cadenas"), ("téléphones", "pas adapté au mobile"), ("Lorem ipsum", "faux texte"),
                         ("© 2015", "copyright ancien"), ("jQuery 1.8", "jQuery ancien"), ("mentions légales", "mentions légales absentes"),
                         ("cookies", "mesure d'audience sans bandeau"), ("Google+", "lien Google+"), ("lien(s) interne(s) cassé(s)", "lien cassé"),
                         ("titre de la page est trop vague", "titre vague"), ("description pour Google", "description absente"),
                         ("grands titres", "plusieurs h1"), ("sans description", "images sans alt"), ("anglais", "texte anglais par défaut")):
    ok(attendu in titres, f"vieux site : {libelle} relevé")
ok(a["note"] < 30, f"vieux site : note basse ({a['note']}/100)")
ok([x["gravite"] for x in a["points"]] == sorted([x["gravite"] for x in a["points"]], key=["critique", "important", "conseil"].index), "défauts classés du plus grave au moins grave")
b = prospection.audit_complet(S + "/propre/")
autres = [x["titre"] for x in b["points"] if "pas sécurisé" not in x["titre"]]   # le faux site local est en http : seul ce point est attendu
ok(b["note"] >= 80 and not any(x["gravite"] == "critique" for x in b["points"] if "pas sécurisé" not in x["titre"]) and b["bons"], f"site propre : bonne note ({b['note']}/100), rien d'autre de critique ({autres})")

# ---- le mail complet
reglages.enregistrer({"identite": {"nom": "Fabrice Clin", "marque": "WebRénov", "adresse": "Flize 08160", "telephone": "07 00 00 00 00", "email": "agence@exemple.fr", "offre": "299,90 €"}})
sujet, html, texte = prospection.composer(m0["slug"])
for attendu, libelle in (("299,90 €", "prix de création"), ("59,90 €", "abonnement"), (m0["maquette"], "lien du nouveau site"), (S + "/vieux/", "lien du site actuel"),
                         (m0["image"], "aperçu de la maquette"), ("Lorem ipsum", "défaut de l'audit"), ("L'audit complet", "section audit"), ("STOP", "désinscription")):
    ok(attendu in html, f"mail HTML : {libelle}")
ok("299,90 €" in texte and m0["maquette"] in texte, "version texte complète")
ok("<script" not in html.lower(), "aucun script dans le mail")
reglages.enregistrer({"tarifs": {"site": "349 €", "abonnement": "49 € par mois"}})
ok("349 €" in prospection.composer(m0["slug"])[1], "tarifs modifiables dans les réglages")
reglages.enregistrer({"tarifs": {"site": "", "abonnement": ""}})
ok("299,90 €" in prospection.composer(m0["slug"])[1], "tarifs vides : retour à 299,90 € / 59,90 €")
ok(prospection.preparer(m0["slug"])["sujet"] and prospection.fiche(m0["slug"])["etat"] == "mail prêt", "Margaux prépare le mail : fiche « mail prêt »")

# ---- envoi : seulement avec confirmation, une seule fois, jamais à une adresse bloquée
recu = {}
class Faux(socketserver.StreamRequestHandler):
    def ecrire(self, t): self.wfile.write((t + "\r\n").encode())
    def handle(self):
        self.ecrire("220 faux")
        while True:
            l = self.rfile.readline().decode().strip()
            if not l: return
            v = l.split(" ")[0].upper()
            if v in ("EHLO", "HELO"): self.ecrire("250 faux")
            elif v in ("MAIL", "RCPT", "RSET", "NOOP"): self.ecrire("250 ok")
            elif v == "DATA":
                self.ecrire("354 go"); lignes = []
                while True:
                    x = self.rfile.readline()
                    if x in (b".\r\n", b""): break
                    lignes.append(x)
                recu["data"] = b"".join(lignes); self.ecrire("250 recu")
            elif v == "QUIT": self.ecrire("221 bye"); return
            else: self.ecrire("502 ?")
smtp = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Faux); threading.Thread(target=smtp.serve_forever, daemon=True).start()
os.environ["WEBRENOV_SMTP"] = f"127.0.0.1:{smtp.server_address[1]}"
refuse(lambda: prospection.envoyer(m0["slug"]), "pas d'envoi sans confirmation")
refuse(lambda: prospection.envoyer(L[1]["slug"], True), "pas d'envoi sans adresse e-mail")
prospection.envoyer(m0["slug"], True)
msg = email.message_from_bytes(recu["data"])
parties = {p.get_content_type(): p.get_payload(decode=True).decode() for p in msg.walk() if not p.is_multipart()}
ok(msg["To"] == "contact@vieux.invalid" and "299,90 €" in parties.get("text/html", "") and "299,90 €" in parties.get("text/plain", ""), "mail reçu par le faux serveur : HTML et texte, avec les tarifs")
ok(prospection.fiche(m0["slug"])["etat"] == "envoyé", "fiche passée à « envoyé »")
refuse(lambda: prospection.envoyer(m0["slug"], True), "jamais deux fois à la même entreprise")
prospection.modifier(L[2]["slug"], {"email": "stop@bloque.invalid"})
con = db(); bloquer(con, "stop@bloque.invalid", "a répondu STOP"); con.commit(); con.close()
refuse(lambda: prospection.envoyer(L[2]["slug"], True), "adresse qui a demandé STOP : refusée")

# ---- le serveur : page, aperçu du mail isolé, actions
srv = serveur.preparer(0); port = srv.server_address[1]; threading.Thread(target=srv.serve_forever, daemon=True).start()
B = f"http://127.0.0.1:{port}"
def req(chemin, corps=None, entetes=None, methode=None):
    r = urllib.request.Request(B + chemin, data=None if corps is None else json.dumps(corps).encode(), headers=entetes or {}, method=methode)
    try:
        with urllib.request.urlopen(r, timeout=10) as x:
            return x.status, dict(x.headers), x.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
st, h, c = req("/prospection"); ok(st == 200 and b"Prospection" in c, "page Prospection servie")
st, h, c = req("/api/prospection"); j = json.loads(c); ok(st == 200 and j["resume"]["total"] == 68, "liste des 68 fiches")
st, h, c = req("/prospection/mail?slug=" + m0["slug"]); ok(st == 200 and "sandbox" in h.get("Content-Security-Policy", "") and b"299,90" in c, "aperçu du mail servi isolé (sandbox)")
st, h, c = req("/api/prospection/modifier", {"slug": L[3]["slug"], "notes": "rappeler"}, {"Content-Type": "application/json"}); ok(st == 403, "action refusée sans l'en-tête du tableau de bord")
st, h, c = req("/api/prospection/modifier", {"slug": L[3]["slug"], "notes": "rappeler"}, {"Content-Type": "application/json", "X-WR": "1"}); ok(st == 200 and json.loads(c)["notes"] == "rappeler", "notes enregistrées")

# ---- le pont
O = "https://fabriceclin02-glitch.github.io"
st, h, c = req("/pont/etat", entetes={"Origin": O}); ok(st == 401 and h.get("Access-Control-Allow-Origin") == O, "pont fermé : 401 (lisible par l'application autorisée)")
st, h, c = req("/api/pont/creer", {}, {"Content-Type": "application/json", "X-WR": "1"}); J = json.loads(c)["jeton"]
ok(J.startswith("wr_") and J not in json.dumps(pont.vue()), "jeton créé, jamais réaffiché ensuite")
st, h, c = req("/pont/etat", methode="OPTIONS", entetes={"Origin": O, "Access-Control-Request-Method": "GET", "Access-Control-Request-Private-Network": "true"})
ok(st == 204 and h.get("Access-Control-Allow-Origin") == O and h.get("Access-Control-Allow-Private-Network") == "true", "pré-vérification acceptée pour Clipia (github.io)")
st, h, c = req("/pont/etat", methode="OPTIONS", entetes={"Origin": "https://pirate.invalid", "Access-Control-Request-Method": "GET"}); ok(st == 403, "pré-vérification refusée pour un autre site")
st, h, c = req("/pont/etat", entetes={"Origin": "https://pirate.invalid", "Authorization": "Bearer " + J}); ok(st == 403, "autre site refusé même avec le jeton")
st, h, c = req("/pont/etat", entetes={"Origin": O, "Authorization": "Bearer faux"}); ok(st == 401, "mauvais jeton refusé")
st, h, c = req("/pont/etat", entetes={"Origin": O, "Authorization": "Bearer " + J}); e = json.loads(c)
ok(st == 200 and any(a["id"] == "margaux" for a in e["agents"]) and e["prospection"]["total"] == 68, "état de l'équipe lu par le pont")
st, h, c = req("/pont/etat", entetes={"Host": "pirate.invalid", "Authorization": "Bearer " + J}); ok(st == 403, "autre nom d'hôte refusé (pas de rebond DNS)")
st, h, c = req("/pont/ordre", {"texte": "ouvre le bloc-notes et écris bonjour"}, {"Origin": O, "Authorization": "Bearer " + J, "Content-Type": "application/json"})
ok(st == 400 and "PC" in json.loads(c)["erreur"], "un ordre qui touche au PC est refusé par le pont")
st, h, c = req("/pont/ordre", {"texte": "Où en es-tu ?", "agent": "margaux"}, {"Origin": O, "Authorization": "Bearer " + J, "Content-Type": "application/json"})
ok(st == 200, "message transmis à Margaux par le pont")
st, h, c = req("/pont/messages/margaux", entetes={"Authorization": "Bearer " + J}); ok(st == 200 and any(m["texte"] == "Où en es-tu ?" for m in json.loads(c)), "la conversation de Margaux se lit par le pont")
st, h, c = req("/pont/projet", {"nom": "Boulangerie Exemple", "notes": "créé depuis Clipia X10"}, {"Authorization": "Bearer " + J, "Content-Type": "application/json"})
ok(st == 200 and any(p["nom"] == "Boulangerie Exemple" for p in projets.projets()), "projet créé par le pont")
st, h, c = req("/pont/prospection", entetes={"Authorization": "Bearer " + J}); ok(st == 200 and len(json.loads(c)) == 68, "fiches de prospection lues par le pont")
st, h, c = req("/api/pont/couper", {}, {"Content-Type": "application/json", "X-WR": "1"})
st, h, c = req("/pont/etat", entetes={"Authorization": "Bearer " + J}); ok(st == 401, "pont coupé : l'ancien jeton ne marche plus")
srv.shutdown()
print("Tout est bon.")
