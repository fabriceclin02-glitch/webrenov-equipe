"""Lancement de l'application : base, équipe en tâche de fond, tableau de bord dans le navigateur.

Options : --sans-navigateur   ne pas ouvrir le navigateur
          --port N            port du tableau de bord (8765 par défaut)
          --essai-demarrage   vérifie que l'application empaquetée démarre, puis s'arrête (utilisé par la construction)
"""
import argparse, json, os, sys, threading, urllib.request, webbrowser

from . import __version__, agents, base, reglages
from .serveur import Application


class _Journal:
    """Sans console (exécutable Windows ou macOS), les messages vont dans un fichier du dossier de données."""

    def __init__(self, chemin):
        if os.path.exists(chemin) and os.path.getsize(chemin) > 2_000_000:
            os.replace(chemin, chemin + ".ancien")
        self.f = open(chemin, "a", encoding="utf-8", buffering=1)

    def write(self, t):
        self.f.write(t)

    def flush(self):
        self.f.flush()


def _deja_lancee(instance: str) -> str:
    """L'adresse du tableau de bord si l'application tourne déjà."""
    try:
        with open(instance, encoding="utf-8") as f:
            i = json.load(f)
        with urllib.request.urlopen(f"http://127.0.0.1:{i['port']}/api/ping", timeout=3) as r:
            if json.load(r).get("application") == "webrenov-equipe":
                return f"http://127.0.0.1:{i['port']}/?k={i['cle']}"
    except Exception:
        pass
    return ""


def essai_demarrage() -> int:
    """Vérifie que les fichiers embarqués sont là et que le tableau de bord répond."""
    import tempfile
    os.environ["WEBRENOV_DONNEES"] = tempfile.mkdtemp()
    from .maquette import page_pour
    base.init()
    page = page_pour({"nom": "Boulangerie Exemple", "secteur": "boulangerie", "ville": "Lyon"}, {"nom": "Agence"})
    assert "Boulangerie Exemple" in page and "{{" not in page.split("<script")[0]
    s = Application(("127.0.0.1", 0), agents.Chef())
    threading.Thread(target=s.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{s.server_address[1]}"
    assert b"WebR" in urllib.request.urlopen(url + "/", timeout=10).read()
    req = urllib.request.Request(url + "/api/etat", headers={"Cookie": "wr_session=" + s.cle_locale})
    assert json.load(urllib.request.urlopen(req, timeout=10))["version"] == __version__
    import ssl, certifi
    ssl.create_default_context(cafile=certifi.where())
    s.shutdown()
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="webrenov-equipe")
    ap.add_argument("--sans-navigateur", action="store_true")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--essai-demarrage", action="store_true")
    a, _ = ap.parse_known_args(argv)
    if a.essai_demarrage:
        try:
            return essai_demarrage()
        except BaseException:                     # sans console, une erreur non rattrapée ouvrirait une fenêtre bloquante
            import tempfile, traceback
            with open(os.path.join(tempfile.gettempdir(), "webrenov-essai.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
            return 1
    donnees = reglages.dossier_donnees()
    if sys.stdout is None or not sys.stdout.isatty():
        sys.stdout = sys.stderr = _Journal(os.path.join(donnees, "application.log"))
    else:
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass
    instance = os.path.join(donnees, "instance.json")
    deja = _deja_lancee(instance)
    if deja:
        if not a.sans_navigateur:
            webbrowser.open(deja)
        return 0
    base.init()
    chef = agents.Chef()
    hote = "0.0.0.0" if reglages.lire()["acces_telephone"] else "127.0.0.1"
    try:
        serveur = Application((hote, a.port), chef)
    except OSError:
        serveur = Application((hote, 0), chef)
    port = serveur.server_address[1]
    with open(os.open(instance, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
        json.dump({"port": port, "cle": serveur.cle_locale}, f)
    adresse = f"http://127.0.0.1:{port}/?k={serveur.cle_locale}"
    threading.Thread(target=chef.boucle, daemon=True).start()
    print(f"WebRénov Équipe {__version__} — tableau de bord sur le port {port}", flush=True)
    if sys.__stdout__ is not None and sys.__stdout__.isatty():
        sys.__stdout__.write(f"Ouvrez : {adresse}\n")
    if not a.sans_navigateur:
        webbrowser.open(adresse)
    try:
        serveur.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        try:
            os.remove(instance)
        except OSError:
            pass
    return 0
