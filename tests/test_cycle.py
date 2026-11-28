"""Cycle complet sans réseau : messagerie et mise en ligne sont simulées.   python -m unittest discover -s tests"""
import json, os, tempfile, threading, unittest, urllib.error, urllib.request

os.environ["WEBRENOV_DONNEES"] = tempfile.mkdtemp()
from equipe_app import agents, base, courrier, prospects, publication, reglages, serveur

ENVOIS, PAGES = [], {}


def faux_envoi(vers, objet, corps_html, texte=None, prospect_id=None):
    ENVOIS.append((vers, objet, texte or courrier.html_vers_texte(corps_html)))
    if prospect_id:
        base.ajouter_message(prospect_id, "out", objet, texte or corps_html)
    return True


def fausse_publication(p, page, r):
    url = f"https://exemple.test/m/{publication.adresse_maquette(p)}/"
    PAGES[url] = page
    return url


courrier.envoyer = faux_envoi
publication.publier = fausse_publication
publication.lire_page = lambda u: ("ok", PAGES[u]) if u in PAGES else ("absent", "")
agents.PAUSE_ENVOIS = (0, 0)


class Cycle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.init()
        reglages.ecrire({"nom_agence": "Agence Essai", "signature": "Alex", "telephone": "06 00 00 00 00", "mail_adresse": "moi@gmail.com",
                         "mail_mdp": "secret-de-test", "github_depot": "compte/depot", "github_jeton": "jeton-de-test",
                         "prix_creation": "500", "heure_debut": 0, "heure_fin": 24})
        csv_ = "nom;email;secteur;ville\nBoulangerie Un;un@gmail.com;boulangerie;Lyon\nGîte Deux;deux@orange.fr;gîte;Metz\nSans Mail;;coiffeur;Nice\n"
        assert prospects.importer_csv(csv_) == {"lus": 3, "ajoutes": 2}

    def test_1_essai_ne_contacte_aucun_prospect(self):
        chef = agents.Chef()
        chef.passage(force=True)
        self.assertEqual(chef.erreur, "")
        self.assertEqual([v for v, _, _ in ENVOIS], ["moi@gmail.com"] * 2)
        self.assertTrue(all(o.startswith("[ESSAI") for _, o, _ in ENVOIS))
        d = base.requete("SELECT * FROM equipe_dossiers")[0]
        agents.simuler_reponse(d["id"], "Bonjour, pouvez-vous changer les photos ? Et c'est combien ?")
        self.assertEqual(base.dossier(d["id"])["etape"], "reponse_a_valider")
        self.assertTrue(agents.Expedition().envoyer_reponse(base.dossier(d["id"])))
        self.assertEqual({v for v, _, _ in ENVOIS}, {"moi@gmail.com"})
        self.assertEqual({p["statut"] for p in base.requete("SELECT statut FROM prospects")}, {"nouveau"})
        self.assertGreaterEqual(len(base.requete("SELECT * FROM equipe_journal WHERE dossier_id=?", (d["id"],))), 6)

    def test_2_reel_puis_stop(self):
        ENVOIS.clear()
        reglages.ecrire({"mode_reel": True, "relances_ecart_jours": 1, "reponses_auto": True})
        chef = agents.Chef()
        courrier.lire_nouveaux = lambda adresses: []
        chef.passage(force=True)
        self.assertEqual(chef.erreur, "")
        self.assertEqual(sorted(v for v, _, _ in ENVOIS), ["deux@orange.fr", "un@gmail.com"])
        base.executer("UPDATE equipe_dossiers SET maj='2000-01-01T00:00:00' WHERE essai=0")
        self.assertEqual(agents.Expedition().relancer(), 2)
        d = base.un("SELECT d.* FROM equipe_dossiers d JOIN prospects p ON p.id=d.prospect_id WHERE d.essai=0 AND p.email='un@gmail.com'")
        avant = len(ENVOIS)
        agents.Reception().traiter(d, {"expediteur": "un@gmail.com", "sujet": "Re: maquette", "corps": "STOP", "date": None, "automatique": False})
        self.assertEqual(base.prospect(d["prospect_id"])["statut"], "desinscrit")
        self.assertEqual(len(ENVOIS), avant)
        base.executer("UPDATE equipe_dossiers SET derniere_relance='2000-01-01T00:00:00' WHERE essai=0")
        agents.Expedition().relancer()
        self.assertNotIn("un@gmail.com", [v for v, _, _ in ENVOIS[avant:]])

    def test_3_secrets_et_serveur(self):
        brut = open(os.path.join(reglages.dossier_donnees(), "reglages.json"), encoding="utf-8").read()
        if os.name == "nt":
            self.assertNotIn("secret-de-test", brut)
        self.assertEqual(reglages.lire()["mail_mdp"], "secret-de-test")
        self.assertNotIn("secret-de-test", json.dumps(reglages.publics()))
        s = serveur.Application(("127.0.0.1", 0), agents.Chef())
        threading.Thread(target=s.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{s.server_address[1]}"

        def appel(chemin, entetes=None, corps=None):
            try:
                req = urllib.request.Request(url + chemin, data=None if corps is None else json.dumps(corps).encode(), headers=entetes or {})
                with urllib.request.urlopen(req, timeout=10) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, ""
        cle = {"Cookie": "wr_session=" + s.cle_locale}
        self.assertEqual(appel("/api/etat")[0], 401)
        self.assertEqual(appel("/api/etat", {**cle, "Host": "pirate.example"})[0], 403)
        self.assertEqual(appel("/api/mode", cle, {"reel": False})[0], 403)          # sans l'en-tête de l'application
        code, texte = appel("/api/etat", cle)
        self.assertEqual(code, 200)
        self.assertNotIn("secret-de-test", texte)
        self.assertNotIn("jeton-de-test", texte)
        for chemin in ("/api/dossiers", "/api/journal"):
            self.assertEqual(appel(chemin, cle)[0], 200)
        # le téléphone : suivre oui, modifier les réglages non
        reglages.ecrire({"acces_telephone": True, "code_telephone": "ABCDEFGH23"})
        self.assertEqual(appel("/api/appairer", {"X-WR": "1"}, {"code": "FAUX"})[0], 403)
        s.sessions_distantes.add("tel")
        distant = {"Cookie": "wr_session=tel", "X-WR": "1"}
        self.assertEqual(appel("/api/etat", distant)[0], 200)
        self.assertEqual(appel("/api/reglages", distant, {"signature": "x"})[0], 403)
        s.shutdown()
        s.server_close()


if __name__ == "__main__":
    unittest.main()
