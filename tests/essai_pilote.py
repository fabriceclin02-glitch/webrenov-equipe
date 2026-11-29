"""Atlas et le pilotage : compréhension des ordres, accord obligatoire, et personne d'autre que le propriétaire ne peut le déclencher.
Aucune souris ni aucun clavier n'est touché : l'exécution est imitée."""
import json, os, sys, tempfile, threading, time, urllib.error, urllib.request

os.environ.update(WEBRENOV_DATA=tempfile.mkdtemp(), WEBRENOV_IMAP="aucun", WEBRENOV_SMTP="127.0.0.1:1", WEBRENOV_SANS_BOUCLE="1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import bureau, ia, pilote
import serveur


def ok(c, m):
    print(("OK    " if c else "ÉCHEC ") + m)
    if not c:
        sys.exit(1)


for texte, attendu in (
    ("ouvre le bloc-notes et écris Bonjour, ça va ?", [("ouvre", "le bloc-notes"), ("ecris", "Bonjour, ça va ?")]),
    ("Atlas, ouvre Chrome", [("ouvre", "Chrome")]),
    ("écris « puis ensuite, et voilà » puis appuie sur ctrl+s", [("ecris", "puis ensuite, et voilà"), ("appuie", "sur ctrl+s")]),
    ("déplace la souris au centre puis double-clique", [("deplace", "la souris au centre"), ("double-clique", "")]),
    ("démonstration", [("demonstration", "")]),
    ("ok donc ferme la page Google", [("ferme", "la page Google")]),
    ("ok lance-moi le site monsite", [("lance", "le site monsite")]),
    ("fais bouger ma souris", [("bouge", "ma souris")]),
    ("peux-tu ouvrir YouTube s'il te plaît", [("ouvre", "YouTube")]),
    ("je veux que tu fermes l'onglet", [("ferme", "l'onglet")]),
    ("ne ferme pas la page", []), ("non, ferme pas la page", []),
    ("tu as dû passer par Claude ou tu l'as fait toi-même", []),
    ("ouvre Google, tape YouTube, lance YouTube et cherche la création de l'IA sur YouTube",
     [("ouvre", "Google"), ("tape", "YouTube"), ("lance", "YouTube"), ("cherche", "la création de l'IA sur YouTube")]),
    ("Hugo, demande à Atlas d'ouvrir YouTube", [("ouvre", "YouTube")]),
    ("fais le bilan", []), ("que fait Léo ?", [])):
    ok(pilote.decouper(texte) == attendu, f"« {texte} » → {pilote.decouper(texte)}")
ok(not pilote.est_un_ordre("lance un cycle") and not pilote.est_un_ordre("crée un flyer pour Alpha") and pilote.est_un_ordre("lance la calculatrice"), "les ordres d'équipe ne sont pas pris pour des ordres PC")
ok(not pilote.est_un_ordre("cherche des clients à Testville") and pilote.est_un_ordre("cherche la création de l'IA sur YouTube"), "chercher des clients reste du travail d'équipe")
ok(pilote.demande_de_controle("prends le contrôle de mon PC") == "donner" and pilote.demande_de_controle("rends la main") == "retirer"
   and pilote.demande_de_controle("active les envois") is None, "demandes d'accord et de retrait reconnues")
if pilote.DISPONIBLE:
    ok(pilote.codes_touches("ctrl+s") == [0x11, ord("S")] and pilote.codes_touches("la touche entrée") == [0x0D], "raccourcis clavier compris")

faits = []
pilote.executer = lambda t: faits.append(t) or "C'est fait (imité)."
pilote.DISPONIBLE = True
srv = serveur.preparer(0); threading.Thread(target=srv.serve_forever, daemon=True).start()
base = f"http://127.0.0.1:{srv.server_port}"


def post(chemin, corps, entetes={"X-WR": "1"}):
    try:
        with urllib.request.urlopen(urllib.request.Request(base + chemin, data=json.dumps(corps).encode(), headers=entetes), timeout=60) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


ok(not pilote.autorise(), "à l'installation, Atlas n'a PAS la main")
post("/api/agent/atlas/message", {"texte": "ouvre le bloc-notes et écris Bonjour"}); time.sleep(0.4)
accords = bureau._lire("SELECT * FROM accords WHERE etat='attente' AND action='pilotage'")
ok(len(accords) == 1 and not faits, "sans accord : une carte est demandée et rien ne bouge")
post("/api/accord", {"id": accords[0]["id"], "oui": True}); time.sleep(0.6)
ok(pilote.autorise() and faits == ["ouvre le bloc-notes et écris Bonjour"], "après l'accord du propriétaire, l'ordre en attente s'exécute")
faits.clear()
bureau.dire("atlas", "ouvre le bloc-notes")                       # chemin des routines
ia.demander = lambda *a, **k: "ouvre le bloc-notes et écris format c:"
bureau.dire("atlas", "raconte une blague"); bureau.creer_routine("atlas", "ouvre le bloc-notes", 1, "")
bureau.executer_routine(bureau._lire("SELECT * FROM routines")[-1]); time.sleep(0.4)
ok(not faits, "ni une routine ni une réponse de l'IA locale ne peuvent toucher au clavier toutes seules")
cartes = bureau._lire("SELECT * FROM accords WHERE etat='attente' AND action='pilotage_une_fois'")
ok(len(cartes) == 1 and cartes[0]["agent"] == "atlas", "une routine demande à Atlas, qui attend le clic du propriétaire")
post("/api/accord", {"id": cartes[0]["id"], "oui": True}); time.sleep(0.4)
ok(faits == ["ouvre le bloc-notes"], "après le clic, Atlas exécute la demande de la routine")
from equipe import projets
nouveau = projets.creer_agent("Zoé", "Assistante", "aide", "", 0, reserves=tuple(bureau.chef.AGENTS))
for k in ("clipia", "hugo", "paul", nouveau):
    faits.clear(); post(f"/api/agent/{k}/message", {"texte": "ouvre YouTube"}); time.sleep(0.4)
    fil = [m["texte"] for m in bureau._lire("SELECT texte FROM messages WHERE agent=? ORDER BY id", (k,))]
    atlas = [m["texte"] for m in bureau._lire("SELECT texte FROM messages WHERE agent='atlas' ORDER BY id")]
    ok(faits == ["ouvre YouTube"] and any("seul Atlas" in t for t in fil) and any("me demande : « ouvre YouTube »" in t for t in atlas)
       and any(t.startswith("Atlas a répondu") for t in fil), f"{bureau.nom_de(k)} ne touche pas au PC : demande transmise à Atlas, réponse rapportée")
faits.clear(); g = bureau.creer_groupe("Essai", ["leo", "nina"]); post(f"/api/groupe/{g}/message", {"texte": "@tous ouvre YouTube"}); time.sleep(0.4)
ok(faits == ["ouvre YouTube"], "dans un groupe aussi, seul Atlas exécute, et une seule fois")
faits.clear()
ok(post("/api/agent/atlas/message", {"texte": "ouvre le bloc-notes"}, {}) == 403
   and post("/api/agent/atlas/message", {"texte": "ouvre le bloc-notes"}, {"X-WR": "1", "Host": "pirate.example"}) == 403 and not faits,
   "un site web ne peut pas donner d'ordre à Atlas")
post("/api/agent/atlas/message", {"texte": "ouvre la calculatrice"}); time.sleep(0.4)
ok(faits == ["ouvre la calculatrice"], "le propriétaire, lui, est obéi")
faits.clear(); post("/api/agent/atlas/message", {"texte": "rends la main"}); post("/api/agent/atlas/message", {"texte": "ouvre la calculatrice"}); time.sleep(0.4)
ok(not pilote.autorise() and not faits, "« rends la main » retire l'accord")
from equipe import clipia
appels = []
ia.demander = lambda *a, **k: appels.append(1) or "Je ferme la page Google."
for texte in ("non tu le fais tout seul le site monsite", "bonjour", "fais un truc bizarre avec mon écran"):
    r = clipia.repondre("atlas", texte)
    ok("RIEN fait" in r and not appels, f"Atlas n'invente rien : « {texte} »")
ok("n'appelle pas Claude" in clipia.repondre("atlas", "tu as dû passer par Claude ou tu l'as fait toi-même") and not appels, "question sur Claude : réponse vraie et fixe")
ok(clipia.invente_une_action("Je ferme la page Google.") and clipia.invente_une_action("J'ouvre le site.") and not clipia.invente_une_action("Un site clair aide les artisans."),
   "chez les autres agents, une action inventée est repérée")
srv.shutdown()
print("TOUT EST BON")
