"""Socle commun de l'équipe : configuration, base de données, journal, horaires, Internet."""
import configparser, datetime as dt, json, os, socket, sqlite3, ssl, sys, unicodedata, re
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent

def dossier_donnees():
    """À côté des sources ; dans le dossier de l'utilisateur pour le logiciel installé."""
    if os.environ.get("WEBRENOV_DATA"):
        return Path(os.environ["WEBRENOV_DATA"])
    if not getattr(sys, "frozen", False):
        return RACINE / "data"
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or Path.home()) / "WebRenovEquipe8"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "WebRenovEquipe8"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "webrenov-equipe-8"

DATA = dossier_donnees()
DATA.mkdir(parents=True, exist_ok=True)
DOSSIERS = DATA / "dossiers"; DOSSIERS.mkdir(exist_ok=True)

def adresses_a_ne_jamais_contacter():
    """Liste privée de l'utilisateur : data/ne_jamais.txt, une adresse par ligne (« adresse;raison »)."""
    f = DATA / "ne_jamais.txt"
    if not f.exists():
        return []
    return [(l.split(";")[0].strip().lower(), (l.split(";") + ["ne jamais contacter"])[1].strip())
            for l in f.read_text(encoding="utf-8").splitlines() if "@" in l]

def contexte_ssl():
    c = ssl.create_default_context()
    try:                                   # le logiciel construit ne trouve pas toujours les certificats du système (macOS)
        import certifi
        c.load_verify_locations(certifi.where())
    except ImportError:
        pass
    return c

def config():
    """Réglages de départ, puis config.ini s'il existe, puis ce qui est saisi dans le logiciel, puis le coffre."""
    c = configparser.ConfigParser(interpolation=None)
    c.read(RACINE / "config.exemple.ini", encoding="utf-8")
    if os.environ.get("WEBRENOV_CONFIG"):
        c.read(os.environ["WEBRENOV_CONFIG"], encoding="utf-8")
    else:
        c.read([RACINE / "config.ini", DATA / "config.ini"], encoding="utf-8")
    saisi = lire_json((DATA / "reglages.json").read_text(encoding="utf-8"), {}) if (DATA / "reglages.json").exists() else {}
    for section, valeurs in saisi.items():
        if not c.has_section(section):
            c.add_section(section)
        for k, v in valeurs.items():
            c.set(section, k, str(v))
    from . import coffre
    mdp = (coffre.lire().get("gmail") or {}).get("mot_de_passe")
    if mdp:
        c.set("gmail", "mot_de_passe_application", mdp)
    return c

def maintenant():
    return dt.datetime.now()

AGENT_ID = {"Atlas": "atlas", "Margaux": "margaux", "Hugo": "hugo", "Inès": "ines", "Léo": "leo", "Nina": "nina", "Paul": "paul", "Camille": "camille"}

def journal(agent, texte, url=None, action=None):
    agent = AGENT_ID.get(agent, agent)
    ligne = f"{maintenant():%d/%m %H:%M} [{agent}] {texte}"
    print(ligne, flush=True)
    with open(DATA / "journal.txt", "a", encoding="utf-8") as f:
        f.write(ligne + "\n")
    try:
        con = db()
        if action == "attente":                  # une même attente répétée à chaque cycle n'est notée qu'une fois
            d = con.execute("SELECT detail FROM taches WHERE agent=? ORDER BY id DESC LIMIT 1", (agent,)).fetchone()
            if d and d["detail"] == texte:
                con.close(); return
        con.execute("INSERT INTO taches(agent,quand,action,detail,url) VALUES(?,?,?,?,?)",
                    (agent, maintenant().isoformat(timespec="seconds"), action or "", texte, url))
        con.commit(); con.close()
    except Exception:
        pass

def db():
    con = sqlite3.connect(DATA / "webrenov.db")
    con.row_factory = sqlite3.Row
    con.executescript("""
    CREATE TABLE IF NOT EXISTS prospects(
      url TEXT PRIMARY KEY, domaine TEXT, nom TEXT, email TEXT, tel TEXT, ville TEXT,
      famille TEXT, infos TEXT, defauts TEXT,
      etat TEXT DEFAULT 'trouve',      -- trouve, verifie, rejete, maquette, video, pret, envoye, erreur
      raison TEXT, maquette TEXT, video TEXT, video_hd TEXT, vignette TEXT,
      envoye_le TEXT, sujet TEXT, corps TEXT, relance_le TEXT, reponse INTEGER DEFAULT 0, stop INTEGER DEFAULT 0, rebond INTEGER DEFAULT 0,
      cree_le TEXT DEFAULT CURRENT_TIMESTAMP);
    CREATE TABLE IF NOT EXISTS taches(id INTEGER PRIMARY KEY, agent TEXT, quand TEXT, action TEXT, detail TEXT, url TEXT);
    CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, agent TEXT, de TEXT, texte TEXT, quand TEXT);
    CREATE TABLE IF NOT EXISTS reponses(id INTEGER PRIMARY KEY, url TEXT, email TEXT, quand TEXT, sujet TEXT, extrait TEXT, type TEXT);
    CREATE TABLE IF NOT EXISTS bloques(email TEXT PRIMARY KEY, raison TEXT, le TEXT DEFAULT CURRENT_TIMESTAMP);
    """)
    for adresse, raison in adresses_a_ne_jamais_contacter():
        con.execute("INSERT OR IGNORE INTO bloques(email,raison) VALUES(?,?)", (adresse, raison))
    con.commit()
    return con

def reprendre_deja_contactes():
    """Bloque les adresses déjà contactées par l'équipe en service (lecture seule de sa base) : jamais de doublon."""
    chemin = os.environ.get("WEBRENOV_BASE_EXISTANTE") or config().get("reprise", "base", fallback="").strip()
    f = Path(chemin) if chemin else None
    if not f or not f.is_file():
        return 0
    try:
        ancienne = sqlite3.connect(f"file:{f.as_posix()}?mode=ro", uri=True, timeout=10)
        adresses = {r[0].strip().lower() for r in ancienne.execute(
            "SELECT email FROM prospects WHERE TRIM(COALESCE(email,''))!='' AND statut IN "
            "('equipe','equipe_envoyé','equipe_discussion','email_envoyé','relance_1','relance_2','en_discussion','vendu',"
            "'desinscrit','adresse_invalide','sans_relance','site_v1','doublon')")}
        adresses |= {r[0].strip().lower() for r in ancienne.execute(
            "SELECT p.email FROM prospects p JOIN conversations c ON c.prospect_id=p.id WHERE TRIM(COALESCE(p.email,''))!=''")}
        ancienne.close()
    except sqlite3.Error as e:
        print(f"Reprise des adresses déjà contactées impossible : {e}")
        return 0
    con = db()
    for a in adresses:
        con.execute("INSERT OR IGNORE INTO bloques(email,raison) VALUES(?,?)", (a, "déjà contacté par l'équipe en service"))
    con.commit(); con.close()
    return len(adresses)

def bloquer(con, email, raison):
    con.execute("INSERT OR REPLACE INTO bloques(email,raison) VALUES(?,?)", (email.lower(), raison))
    con.commit()

def est_bloque(con, email):
    return con.execute("SELECT 1 FROM bloques WHERE email=?", (email.lower(),)).fetchone() is not None

def internet_ok(hote="smtp.gmail.com", port=465, delai=4):
    if os.environ.get("WEBRENOV_HORS_LIGNE") == "1":
        return False
    if os.environ.get("WEBRENOV_INTERNET") == "1":
        return True
    try:
        socket.create_connection((hote, port), timeout=delai).close()
        return True
    except OSError:
        return False

JOURS = ["lun", "mar", "mer", "jeu", "ven", "sam", "dim"]
def dans_les_horaires(c=None, quand=None):
    c = c or config(); quand = quand or maintenant()
    jours = [j.strip() for j in c.get("regles", "jours").split(",")]
    if JOURS[quand.weekday()] not in jours:
        return False
    h1 = dt.time.fromisoformat(c.get("regles", "heure_debut"))
    h2 = dt.time.fromisoformat(c.get("regles", "heure_fin"))
    return h1 <= quand.time() <= h2

def slug(t):
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:50] or "prospect"

def lire_json(s, defaut):
    try:
        return json.loads(s) if s else defaut
    except Exception:
        return defaut
