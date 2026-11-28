"""Le tableau de bord : un petit serveur web sur la machine de l'utilisateur.

Sur l'ordinateur, l'accès est protégé par une clé tirée à chaque lancement. L'accès depuis le téléphone (désactivé au départ)
demande un code d'appairage et ne permet que de suivre l'équipe, de la mettre en pause et de valider les réponses.
"""
import hmac, ipaddress, json, os, re, secrets, socket, sys, threading, time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__, agents, base, courrier, prospects, publication, reglages

ICI = os.path.dirname(os.path.abspath(__file__))
AGENTS = ["Prospection", "Création", "Fabrication", "Expédition", "Réception"]
COOKIE = "wr_session"


def adresse_reseau() -> str:
    """L'adresse de cet ordinateur sur le réseau local (aucune donnée n'est envoyée)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 9))
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def etat(chef, local: bool) -> dict:
    r = reglages.lire()
    aujourdhui = base.maintenant()[:10]
    compter = lambda sql, p=(): base.un(sql, p)["n"]
    e = {
        "version": __version__, "local": local, "equipe_active": r["equipe_active"], "mode_reel": r["mode_reel"], "occupe": chef.occupe,
        "dernier": chef.dernier, "erreur": chef.erreur, "manques": reglages.manques(r),
        "chiffres": {
            "Prospects en réserve": compter("SELECT COUNT(*) n FROM prospects WHERE statut='nouveau'"),
            "Dossiers du jour": compter("SELECT COUNT(*) n FROM equipe_dossiers WHERE jour=?", (aujourdhui,)),
            "Messages du jour": agents.envois_du_jour(),
            "Réponses reçues": compter("SELECT COUNT(*) n FROM conversations WHERE direction='in'"),
            "Relances envoyées": compter("SELECT COALESCE(SUM(relances),0) n FROM equipe_dossiers"),
            "Réponses à valider": compter("SELECT COUNT(*) n FROM equipe_dossiers WHERE etape='reponse_a_valider'"),
        },
        "agents": [{"nom": a, "dossiers": compter("SELECT COUNT(*) n FROM equipe_dossiers WHERE agent=?", (a,)),
                    "dernier": (base.un("SELECT quoi, quand FROM equipe_journal WHERE de=? ORDER BY id DESC LIMIT 1", (a,)) or {})}
                   for a in AGENTS],
    }
    if local:
        e["reglages"] = reglages.publics()
        e["adresse_telephone"] = adresse_reseau()
    return e


def dossiers() -> list:
    lignes = base.requete("SELECT d.*, p.nom, p.statut, p.email, p.ville, p.secteur, p.telephone FROM equipe_dossiers d "
                          "JOIN prospects p ON p.id=d.prospect_id ORDER BY d.maj DESC LIMIT 200")
    for d in lignes:
        b = json.loads(d.pop("brouillon") or "{}")
        d["brouillon"] = courrier.html_vers_texte(b["html"]) if b else ""
        d["demandes"] = json.loads(d.pop("brief") or "{}").get("demandes_client", [])
        d["messages"] = base.requete("SELECT direction, sujet, corps, date FROM conversations WHERE prospect_id=? ORDER BY id", (d["prospect_id"],))
        d["journal"] = base.requete("SELECT de, vers, quoi, quand FROM equipe_journal WHERE dossier_id=? ORDER BY id", (d["id"],))
    return lignes


def journal() -> list:
    return base.requete("SELECT j.de, j.vers, j.quoi, j.quand, p.nom, d.essai FROM equipe_journal j JOIN equipe_dossiers d ON d.id=j.dossier_id "
                        "JOIN prospects p ON p.id=d.prospect_id ORDER BY j.id DESC LIMIT 300")


class Application(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = sys.platform != "win32"

    def __init__(self, adresse, chef):
        super().__init__(adresse, Requete)
        self.chef = chef
        self.cle_locale = secrets.token_urlsafe(24)
        self.sessions_distantes = set()
        self.echecs = []                      # horodatages des codes faux


class Requete(BaseHTTPRequestHandler):
    server_version = "WebRenovEquipe"

    def log_message(self, *args):
        pass

    # ─── sécurité ───
    def _hote_ok(self) -> bool:
        """Refuse les noms de domaine (attaque par « DNS rebinding ») : seules les adresses IP et localhost passent."""
        hote = urlparse("//" + self.headers.get("Host", "")).hostname or ""
        if hote == "localhost":
            return True
        try:
            ipaddress.ip_address(hote)
            return True
        except ValueError:
            return False

    def _role(self) -> str:
        jeton = SimpleCookie(self.headers.get("Cookie", "")).get(COOKIE)
        jeton = jeton.value if jeton else ""
        local = ipaddress.ip_address(self.client_address[0]).is_loopback
        if local and hmac.compare_digest(jeton.encode(), self.server.cle_locale.encode()):
            return "local"
        if reglages.lire()["acces_telephone"] and jeton in self.server.sessions_distantes:
            return "telephone"
        return ""

    def _repondre(self, code: int, corps: bytes, genre: str = "application/json; charset=utf-8", entetes: dict = None):
        self.send_response(code)
        for k, v in {"Content-Type": genre, "Content-Length": str(len(corps)), "Cache-Control": "no-store",
                     "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                     **(entetes or {})}.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(corps)

    def _json(self, donnees, code: int = 200, entetes: dict = None):
        self._repondre(code, json.dumps(donnees, ensure_ascii=False).encode("utf-8"), entetes=entetes)

    def _cookie(self, jeton: str) -> str:
        return f"{COOKIE}={jeton}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000"

    # ─── lecture ───
    def do_GET(self):
        if not self._hote_ok():
            return self._json({"erreur": "hôte refusé"}, 403)
        u = urlparse(self.path)
        if u.path == "/":
            k = parse_qs(u.query).get("k", [""])[0]
            if k and hmac.compare_digest(k.encode(), self.server.cle_locale.encode()):
                return self._repondre(303, b"", entetes={"Location": "/", "Set-Cookie": self._cookie(k)})
            with open(os.path.join(ICI, "web", "index.html"), "rb") as f:
                return self._repondre(200, f.read(), "text/html; charset=utf-8")
        if u.path == "/api/ping":
            return self._json({"application": "webrenov-equipe", "version": __version__})
        role = self._role()
        if not role:
            return self._json({"erreur": "accès non autorisé"}, 401)
        if u.path == "/api/etat":
            return self._json(etat(self.server.chef, role == "local"))
        if u.path == "/api/dossiers":
            return self._json(dossiers())
        if u.path == "/api/journal":
            return self._json(journal())
        self._json({"erreur": "introuvable"}, 404)

    # ─── actions ───
    def do_POST(self):
        if not self._hote_ok() or self.headers.get("X-WR") != "1":
            return self._json({"erreur": "requête refusée"}, 403)
        try:
            taille = int(self.headers.get("Content-Length") or 0)
            if not 0 <= taille <= 5_000_000:
                return self._json({"erreur": "fichier trop gros"}, 413)
            corps = json.loads(self.rfile.read(taille) or b"{}")
            chemin = urlparse(self.path).path
            if chemin == "/api/appairer":
                return self._appairer(str(corps.get("code", "")))
            role = self._role()
            if not role:
                return self._json({"erreur": "accès non autorisé"}, 401)
            action = ACTIONS.get(chemin)
            if not action:
                return self._json({"erreur": "introuvable"}, 404)
            fonction, ouvert_au_telephone = action
            if role != "local" and not ouvert_au_telephone:
                return self._json({"erreur": "réservé à l'ordinateur"}, 403)
            self._json(fonction(self.server, corps) or {"ok": True})
        except ValueError as e:
            self._json({"erreur": str(e)[:300]}, 400)
        except Exception as e:
            self._json({"erreur": f"{type(e).__name__} : {str(e)[:200]}"}, 500)

    def _appairer(self, code: str):
        r = reglages.lire()
        maintenant = time.time()
        self.server.echecs = [t for t in self.server.echecs if maintenant - t < 600]
        if not r["acces_telephone"] or not r["code_telephone"]:
            return self._json({"erreur": "l'accès depuis le téléphone est désactivé"}, 403)
        if len(self.server.echecs) >= 8:
            return self._json({"erreur": "trop d'essais : réessayez dans 10 minutes"}, 429)
        if not hmac.compare_digest(code.strip().upper().encode(), r["code_telephone"].encode()):
            self.server.echecs.append(maintenant)
            time.sleep(1)
            return self._json({"erreur": "code incorrect"}, 403)
        jeton = secrets.token_urlsafe(24)
        self.server.sessions_distantes.add(jeton)
        self._json({"ok": True}, entetes={"Set-Cookie": self._cookie(jeton)})


# ─── Les actions ─────────────────────────────────────────────────────────────

def _lancer(serveur):
    threading.Thread(target=serveur.chef.passage, kwargs={"force": True}, daemon=True).start()


def a_reglages(serveur, c):
    c = dict(c)
    for interdit in ("mode_reel", "equipe_active", "code_telephone"):
        c.pop(interdit, None)
    if c.get("acces_telephone") and not reglages.lire()["code_telephone"]:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        reglages.ecrire({"code_telephone": "".join(secrets.choice(alphabet) for _ in range(10))})
    lien = c.get("lien_paiement", "")
    if lien and not lien.startswith("https://"):
        raise ValueError("le lien de paiement doit commencer par https://")
    reglages.ecrire(c)
    return {"reglages": reglages.publics()}


def a_mode(serveur, c):
    reel = bool(c.get("reel"))
    if reel:
        if reglages.manques():
            raise ValueError("terminez d'abord les réglages")
        if not c.get("confirmation"):
            raise ValueError("confirmation nécessaire : de vrais messages partiront vers vos prospects")
    reglages.ecrire({"mode_reel": reel})


def a_equipe(serveur, c):
    if c.get("active") and reglages.manques():
        raise ValueError("terminez d'abord les réglages : " + ", ".join(reglages.manques()))
    reglages.ecrire({"equipe_active": bool(c.get("active"))})
    serveur.chef.reveil.set()


def a_passage(serveur, c):
    if reglages.manques():
        raise ValueError("terminez d'abord les réglages")
    if serveur.chef.occupe:
        raise ValueError("un passage est déjà en cours")
    _lancer(serveur)


def a_tester(serveur, c):
    r = reglages.lire()
    return {"messagerie": courrier.tester(), "publication": publication.tester(r)}


def _dossier_a_valider(c):
    d = base.dossier(int(c.get("id", 0)))
    if not d or d["etape"] != "reponse_a_valider":
        raise ValueError("aucune réponse en attente sur ce dossier")
    return d


def a_valider(serveur, c):
    with serveur.chef.verrou:
        d = _dossier_a_valider(c)
        if not d["essai"] and not reglages.lire()["mode_reel"]:
            raise ValueError("l'application est en mode essai : repassez en mode réel pour écrire à ce prospect")
        if not agents.Expedition().envoyer_reponse(d):
            raise ValueError("la réponse n'est pas partie : voyez le journal")


def a_ignorer(serveur, c):
    with serveur.chef.verrou:
        agents.passer(_dossier_a_valider(c), "Prospection", "Prospection", "a_reprendre",
                      "réponse écartée : vous reprenez la main", brouillon=None)


def a_simuler(serveur, c):
    with serveur.chef.verrou:
        agents.simuler_reponse(int(c.get("id", 0)), str(c.get("message", ""))[:2000] or "Bonjour, combien ça coûte ?")


def a_quitter(serveur, c):
    threading.Thread(target=lambda: (time.sleep(0.5), serveur.shutdown()), daemon=True).start()


ACTIONS = {   # chemin : (fonction, autorisée depuis le téléphone)
    "/api/reglages": (a_reglages, False), "/api/mode": (a_mode, False), "/api/tester": (a_tester, False),
    "/api/importer": (lambda s, c: prospects.importer_csv(str(c.get("csv", ""))), False),
    "/api/ajouter": (lambda s, c: {"ajoutes": int(prospects.ajouter({k: c.get(k) for k in (
        "nom", "email", "secteur", "ville", "adresse", "telephone", "website", "description", "source")}, "saisie manuelle"))}, False),
    "/api/chercher": (lambda s, c: prospects.chercher_osm(str(c.get("ville", ""))), False),
    "/api/simuler": (a_simuler, False), "/api/quitter": (a_quitter, False),
    "/api/equipe": (a_equipe, True), "/api/passage": (a_passage, True),
    "/api/valider": (a_valider, True), "/api/ignorer": (a_ignorer, True),
}
