"""Hugo quand OpenStreetMap est saturé, et les agents qui ne doivent pas inventer d'actions. Hors ligne : tout est imité."""
import os, sys, tempfile

os.environ.update(WEBRENOV_DATA=tempfile.mkdtemp(), WEBRENOV_IMAP="aucun", WEBRENOV_SMTP="127.0.0.1:1", WEBRENOV_SANS_BOUCLE="1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import requests
from equipe import clipia, ia, prospecteur as h
from equipe.base import db, DATA


def ok(c, m):
    print(("OK    " if c else "ÉCHEC ") + m)
    if not c:
        sys.exit(1)


class Rep:
    def __init__(self, code, liens=()):
        self.status_code, self.liens = code, liens

    def raise_for_status(self):
        if self.status_code >= 400:
            e = requests.HTTPError(str(self.status_code)); e.response = self; raise e

    def json(self):
        return {"elements": [{"tags": {"website": u}} for u in self.liens]}


appels, reponses = [], []


def faux_post(url, **kw):
    appels.append(url); return reponses.pop(0) if reponses else Rep(502)


h.requests.post = faux_post
h.ATTENTES = (0, 0)
sites = [f"https://artisan-{i}.invalid/" for i in range(10)]

reponses[:] = [Rep(502), Rep(429), Rep(200, sites)]
ok(sorted(h.sites_osm("Exempleville")) == sorted(sites) and len(appels) == 3, "saturé deux fois puis réussi : Hugo réessaie et obtient la liste")
appels.clear()
ok(len(h.sites_osm("exempleville")) == 10 and not appels, "la commune est en mémoire : aucune nouvelle demande au serveur")

reponses.clear(); appels.clear()
try:
    h.sites_osm("Autreville"); ok(False, "saturation signalée")
except h.OsmSature as e:
    ok(e.args[0] == 502 and len(appels) == 3, "toujours saturé : trois essais, puis il renonce")
appels.clear()
try:
    h.sites_osm("Testville"); ok(False, "pause")
except h.OsmSature as e:
    ok(e.args[0] == "pause" and not appels, "pendant la pause de 20 minutes, le serveur n'est plus sollicité")


def bloque(*a, **k):
    raise h.RechercheBloquee()


h.rechercher, h.internet_ok = bloque, lambda *a, **k: True
n = h.tourner({"metiers": "menuisier", "villes": "Autreville, Testville, Exempleville, Neuville"}, max_nouveaux=6)
journal = (DATA / "journal.txt").read_text(encoding="utf-8")
ok(n == 6 and not appels, "serveur saturé : Hugo trouve quand même 6 sites grâce à la commune en mémoire")
ok("HTTPError" not in journal and journal.count("saturé") <= 1, "le journal reste clair, sans « HTTPError »")
ok(h.tourner({"metiers": "menuisier", "villes": "Exempleville"}, max_nouveaux=6) == 4, "au cycle suivant, il prend les sites restants, sans doublon")
ok(h.tourner({"metiers": "menuisier", "villes": "Autreville"}, max_nouveaux=6) == 0 and "rien n'est cassé" in (DATA / "journal.txt").read_text(encoding="utf-8"),
   "rien en mémoire et serveur plein : message qui dit ce qui se passe")

ia.demander = lambda *a, **k: "Hugo : Je vais utiliser Google Chrome pour explorer les bases de données."
lances = []
clipia.chef.cycle = lambda **k: lances.append(k)
r = clipia.repondre("atlas", "donne l'ordre à Hugo de prospecter avec Google Chrome"); __import__("time").sleep(0.3)
ok(r.startswith("Je ne pilote pas de navigateur") and "C'est parti" in r and len(lances) == 1, "ordre avec Chrome : pas de faux Chrome, mais la prospection part vraiment")
for agent, texte, lieu in (("clipia", "prospecte", None), ("hugo", "trouve des clients à Testville", ("Testville", False)), ("margaux", "au travail", None),
                           ("ines", "vérifie les sites", None), ("clipia", "cherche des artisans dans les Vosges", ("Vosges", True))):
    lances.clear(); r = clipia.repondre(agent, texte); __import__("time").sleep(0.3)
    ok("C'est parti" in r and lances == [{"force": True, "lieu": lieu}], f"{agent} exécute « {texte} »")
for texte in ("que fait Léo ?", "reprends Léo au travail", "donne à Inès la tâche : trouver des sites à Testville", "crée un logiciel pour trouver des clients pour Alpha Loc"):
    ok(not clipia.ordre_de_travail(clipia.plat(texte)) or "tâche" in texte, f"« {texte} » ne lance pas la prospection par erreur")
for agent, texte in (("hugo", "utilise Google Chrome"), ("clipia", "ouvre le navigateur et cherche")):
    r = clipia.repondre(agent, texte)
    ok(r == clipia.PAS_DE_NAVIGATEUR, f"{agent} dit la vérité : « {texte} »")
r = clipia.repondre("hugo", "raconte-moi ta stratégie")
ok("Je vais" not in r and "je ne lance aucune action" in r, "une action inventée par l'IA locale est remplacée")
ia.demander = lambda *a, **k: "Pour un artisan, un site lisible sur téléphone compte beaucoup."
ok(clipia.repondre("hugo", "un avis sur les sites d'artisans ?").startswith("Pour un artisan"), "une vraie réponse de conversation est gardée")
ok(not clipia.demande_navigateur("cree un flyer pour garage edge auto") and not clipia.demande_navigateur("fais le bilan"), "les autres ordres ne sont pas bloqués")
from bs4 import BeautifulSoup
from equipe import verificateur as v
ok(v.nom_entreprise(BeautifulSoup("<html></html>", "html.parser"), "Home - Menuiserie Dupont", "x.fr") == "Menuiserie Dupont"
   and v.nom_entreprise(BeautifulSoup("<html></html>", "html.parser"), "Accueil", "toitures-martin.fr") == "Toitures Martin", "jamais « Home » ni « Accueil » comme nom d'entreprise")
ok(v.famille_par_mots("Salon de coiffure : coupes, couleurs. Notre façade est au 3 rue Haute.") == "autre"
   and v.famille_par_mots("Menuiserie : pose de fenêtres, volets et portes") == "menuiserie", "un salon de coiffure ne passe plus pour un artisan du bâtiment")
print("TOUT EST BON")
