"""Projets, devis, factures, paiements et analyse sur données jetables. Stripe et PayPal sont imités : aucun compte, aucune vraie clé."""
import json, os, sys, tempfile, threading, urllib.request, urllib.error
tmp = tempfile.mkdtemp()
os.environ.update(WEBRENOV_DATA=tmp, WEBRENOV_IMAP="aucun", WEBRENOV_HORS_LIGNE="1", WEBRENOV_BASE_EXISTANTE=os.path.join(tmp, "aucune"), WEBRENOV_SANS_BOUCLE="1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from equipe import bureau, chef, compta, projets
import serveur


def ok(c, m):
    print(("OK    " if c else "ÉCHEC ") + m, flush=True)
    if not c:
        sys.exit(1)


def refuse(f, m):
    try:
        f(); ok(False, m)
    except ValueError:
        ok(True, m)


projets.base_projets().close(); compta.base().close(); bureau.base().close()
# projets
a = projets.creer_projet("site pour Atelier Martin", "Artisans du bâtiment", avec_agents=False)
b = projets.creer_projet("Pizzeria Test", client={"nom": "SARL Test", "email": "contact@pizzeria.invalid"}, notes="à rappeler", reserves=tuple(chef.AGENTS))
P = {p["id"]: p for p in projets.projets()}
ok(len(P) == 2 and P[a]["client"]["nom"] == "" and P[b]["client"]["nom"] == "SARL Test", "deux projets enregistrés, avec ou sans informations d'entreprise")
projets.modifier_projet(a, {"etat": "archivé", "client": {"nom": "Martin"}})
ok({p["id"]: p for p in projets.projets()}[a]["etat"] == "archivé", "un projet s'archive sans être effacé")
# montants et dates
ok([compta.centimes(x) for x in ("1 000,50 €", "1,000.50", "39,99", "100", "1.000", 12.5)] == [100050, 100050, 3999, 10000, 100000, 1250], "montants français et anglais lus juste")
ok(compta.jour("05/11/2026") == compta.jour("2026-11-05T10:00:00Z") == "2026-11-05", "dates lues")
# documents
compta.enregistrer_entreprise({"nom": "Alex Essai", "marque": "Agence <Essai>", "siret": "", "paiement": "virement", "par_defaut": True})
refuse(lambda: compta.enregistrer_entreprise({"siret": "123"}), "SIRET incomplet refusé")
dv = compta.creer_document("devis", {"nom": "SARL Test", "email": "contact@pizzeria.invalid"}, [{"desc": "Site <complet>", "qte": 1, "pu": "1000"}, {"desc": "Abonnement", "qte": 2, "pu": "39,99"}], b)
ok(compta.document(dv)["total"] == 107998 and compta.document(dv)["numero"].endswith("-001"), "devis numéroté, total exact")
fa = compta.action_document(dv, "en-facture")
ok(compta.document(fa)["type"] == "facture" and compta.document(dv)["statut"] == "accepte", "le devis devient facture")
refuse(lambda: compta.action_document(dv, "en-facture"), "pas de seconde facture pour le même devis")
refuse(lambda: compta.action_document(fa, "supprimer"), "une facture ne se supprime pas")
page = compta.page_document(fa)
ok("Agence &lt;Essai&gt;" in page and "Site &lt;complet&gt;" in page and "mentions obligatoires" in page, "document imprimable, texte protégé, alerte SIRET")
compta.action_document(fa, "entreprise")
ok("Agence" not in compta.page_document(fa) and "virement" not in compta.page_document(fa), "informations de mon entreprise retirées à la demande")
compta.action_document(fa, "envoyee")
f2 = compta.creer_document("facture", {"nom": "Autre", "email": "autre@client.invalid"}, [{"desc": "Prestation", "qte": 1, "pu": "100"}]); compta.action_document(f2, "envoyee")
# paiements : saisie et rattachement
compta.paiement_manuel({"montant": "100", "client": "Inconnu", "libelle": "acompte"})
ok(compta.document(f2)["statut"] == "envoyee", "un montant seul ne suffit jamais à rattacher")
compta.paiement_manuel({"montant": "500", "libelle": f"acompte {compta.document(fa)['numero']}"})
ok(compta.document(fa)["statut"] == "envoyee" and compta.documents()[1]["regle"] == 50000, "acompte rattaché par le numéro, facture pas encore soldée")
csv_ = f"Date;Montant;Client;Email;Référence;Libellé;Statut\n05/11/2026;579,98;SARL Test;;V1;solde {compta.document(fa)['numero']};completed\n06/11/2026;-20,00;frais;;V2;frais;completed\n07/11/2026;50,00;x;;V3;x;failed\n"
r = compta.importer(csv_, "banque")
ok(r == {"ajoutes": 1, "ignores": 2} and compta.document(fa)["statut"] == "payee", "import CSV : le solde passe la facture à « payée »")
ok(compta.importer(csv_, "banque")["ajoutes"] == 0, "le même fichier réimporté n'ajoute rien")
# clés : refus des clés dangereuses, jamais réaffichées, chiffrées
refuse(lambda: compta.connecter("stripe", {"cle": "sk_live_" + "a" * 30}), "clé secrète complète de Stripe refusée")
fausse = "rk_test_" + "A1" * 15
compta.connecter("stripe", {"cle": fausse})
compta.connecter("paypal", {"identifiant": "I" * 40, "secret": "S" * 40, "essai": True})
brut = compta.SECRETS.read_text(encoding="utf-8")
ok((fausse not in brut and "SSSS" not in brut and brut.startswith("dpapi:")) if os.name == "nt" else (os.stat(compta.SECRETS).st_mode & 0o077) == 0,
   "clés chiffrées sous Windows ; ailleurs, fichier lisible par le seul utilisateur")
vue = json.dumps(compta.tout())
ok(fausse not in vue and "SSSS" not in vue and compta.connexions()["stripe"]["connecte"], "les clés ne sont jamais renvoyées à l'écran")


class Rep:
    def __init__(self, j, code=200): self.j, self.status_code = j, code
    def json(self): return self.j
    def raise_for_status(self): pass


class FauxStripe:
    appels = []
    def get(self, url, params, headers, timeout):
        self.appels.append((url, dict(params)))
        if "starting_after" not in params:
            return Rep({"has_more": True, "data": [
                {"id": "ch_1", "status": "succeeded", "amount": 10000, "amount_refunded": 0, "currency": "eur", "created": 1795000000, "billing_details": {"name": "Autre", "email": "autre@client.invalid"}},
                {"id": "ch_2", "status": "failed", "amount": 999, "currency": "eur", "created": 1795000000}]})
        return Rep({"has_more": False, "data": [{"id": "ch_3", "status": "succeeded", "amount": 2000, "amount_refunded": 2000, "currency": "eur", "created": 1795000100}]})


class FauxPayPal:
    posts, gets = [], 0
    def post(self, url, data, auth, timeout):
        self.posts.append(url); return Rep({"access_token": "jeton-d-essai"})
    def get(self, url, timeout, headers, params):
        self.gets += 1
        t = lambda i, code, v, s="S": {"transaction_info": {"transaction_id": i, "transaction_event_code": code, "transaction_status": s, "transaction_amount": {"value": v, "currency_code": "EUR"}, "transaction_initiation_date": "2026-11-10T10:00:00+0000"}, "payer_info": {"email_address": "p@client.invalid"}}
        return Rep({"total_pages": 1, "transaction_details": [t("PP1", "T0006", "45.00"), t("PP2", "T0400", "-45.00"), t("PP3", "T0006", "10.00", "P")]})


ok(compta.sync_stripe(fausse, FauxStripe()) == 2, "Stripe : paiements aboutis lus, pages suivantes comprises")
compta.rapprocher()
ok(compta.document(f2)["statut"] == "payee", "même montant ET même e-mail : facture rattachée et réglée")
ok([p["statut"] for p in compta._lire("SELECT statut FROM paiements WHERE reference='ch_3'")] == ["rembourse"], "un paiement remboursé n'est pas compté")
fp = FauxPayPal()
ok(compta.sync_paypal("x" * 30, "y" * 30, True, fp) == 1 and "sandbox" in fp.posts[0] and fp.gets == 3, "PayPal : seuls les paiements reçus et aboutis, sur 90 jours")
an = compta.analyse()
ok(an["encaisse"] == 10000 + 50000 + 57998 + 10000 + 4500 and an["facture"] == 117998 and an["reste"] == 0 and an["non_rattaches"] == 2, f"analyse juste : encaissé {compta.euros(an['encaisse'])}, facturé {compta.euros(an['facture'])}")
lie = compta._lire("SELECT id FROM paiements WHERE reference='ch_1'")[0]["id"]
compta.lier(lie, 0)
ok(compta.document(f2)["statut"] == "envoyee", "détacher un paiement rouvre la facture"); compta.rapprocher(); ok(compta.document(f2)["statut"] == "envoyee", "un paiement détaché à la main n'est pas rattaché de nouveau")
compta.paiement_manuel({"montant": "1", "client": "=cmd|' /C calc'!A0"})
ok("'=cmd" in compta.export_csv("paiements") and "F-" in compta.export_csv("factures"), "exports pour le comptable, sans formule piégée")
bureau.dire("camille", "synchronise les paiements")      # les fausses clés sont refusées ou injoignables, sans planter
ok(bureau._lire("SELECT texte FROM messages WHERE agent='camille' ORDER BY id DESC LIMIT 1")[0]["texte"], "Camille répond à « synchronise les paiements »")
compta.deconnecter("stripe"); compta.deconnecter("paypal")
ok(not compta.connexions()["stripe"]["connecte"], "déconnexion : clés effacées")

from http.server import ThreadingHTTPServer
s = ThreadingHTTPServer(("127.0.0.1", 0), serveur.H); threading.Thread(target=s.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{s.server_port}"


def code(chemin, entetes=None, corps=None):
    try:
        with urllib.request.urlopen(urllib.request.Request(url + chemin, data=None if corps is None else json.dumps(corps).encode(), headers=entetes or {}), timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


ok(all(code(c) == 200 for c in ("/", "/gestion", "/classique", "/reglages", "/api/etat", "/api/gestion", "/api/messagerie", "/logo.png", "/favicon.ico", f"/document?id={fa}", "/export?quoi=projets", "/export?quoi=paiements")), "toutes les pages et tous les exports répondent")
ok(code("/api/compta/connecter", {}, {"plateforme": "stripe", "cle": fausse}) == 403 and code("/api/gestion", {"Host": "pirate.example"}) == 403, "un autre site ne peut rien lire ni modifier")
ok(code("/api/compta/projet", {"X-WR": "1"}, {"nom": "Par l'écran", "avec_agents": False}) == 200 and len(projets.projets()) == 3, "nouveau projet créé par l'écran")
if "--demo" in sys.argv:
    s.shutdown(); srv = ThreadingHTTPServer(("127.0.0.1", 8797), serveur.H); threading.Timer(300, srv.shutdown).start(); print("PRET", flush=True); srv.serve_forever()
s.shutdown()
print("TOUT EST BON")
