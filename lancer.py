"""Le logiciel : démarre l'équipe (elle travaille seule, en tâche de fond) et ouvre sa fenêtre.

  --silencieux        sans ouvrir de fenêtre (démarrage avec l'ordinateur)
  --essai-demarrage   vérifie que le logiciel construit démarre, puis s'arrête (utilisé par la construction)
"""
import json, os, shutil, subprocess, sys, tempfile, threading, time, traceback, urllib.request, webbrowser

PORT = int(os.environ.get("WEBRENOV_PORT", "8766"))
URL = f"http://localhost:{PORT}/"


def deja_lancee():
    try:
        with urllib.request.urlopen(URL + "api/ping", timeout=2) as r:
            return json.load(r).get("application") == "webrenov-equipe-8"
    except Exception:
        return False


def ouvrir_fenetre():
    chemins = [os.path.join(os.environ.get(v, ""), p) for v in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
               for p in (r"Microsoft\Edge\Application\msedge.exe", r"Google\Chrome\Application\chrome.exe")]
    exe = next((c for c in chemins if os.path.isfile(c)), None) if sys.platform == "win32" else \
        next((shutil.which(n) for n in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge") if shutil.which(n)), None)
    if exe:
        subprocess.Popen([exe, f"--app={URL}"])          # une fenêtre sans barre d'adresse, comme un logiciel
    else:
        webbrowser.open(URL)


def essai_demarrage():
    os.environ.update(WEBRENOV_DATA=tempfile.mkdtemp(), WEBRENOV_HORS_LIGNE="1", WEBRENOV_SANS_BOUCLE="1")
    import serveur
    s = serveur.preparer(0)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_port}"
    for page, repere in (("/", "Web R"), ("/gestion", "comptabilit"), ("/reglages", "Gmail"), ("/classique", "Clipia"), ("/api/etat", "atlas")):
        assert repere in urllib.request.urlopen(base + page, timeout=60).read().decode(), page
    from equipe import createur, studio
    assert createur.MOD.is_file() and studio.creer("flyer", "Essai")
    import certifi
    from equipe.base import contexte_ssl
    contexte_ssl()
    assert os.path.isfile(certifi.where())
    s.shutdown()
    return 0


def main():
    if "--essai-demarrage" in sys.argv:
        try:
            return essai_demarrage()
        except BaseException:               # sans console, une erreur non rattrapée ouvrirait une fenêtre bloquante
            with open(os.path.join(tempfile.gettempdir(), "webrenov-essai.log"), "w", encoding="utf-8") as f:
                traceback.print_exc(file=f)
            return 1
    silencieux = "--silencieux" in sys.argv
    if deja_lancee():
        if not silencieux:
            ouvrir_fenetre()
        return 0
    from equipe.base import DATA
    if sys.stdout is None or not sys.stdout.isatty():
        sys.stdout = sys.stderr = open(DATA / "serveur.log", "a", encoding="utf-8", buffering=1)
    import serveur
    s = serveur.preparer(PORT, boucles=True)
    print(f"Web Rénov Équipe : {URL}", flush=True)
    if not silencieux:
        threading.Timer(1.0, ouvrir_fenetre).start()
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
