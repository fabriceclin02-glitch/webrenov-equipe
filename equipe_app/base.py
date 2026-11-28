"""Base SQLite de l'application (dans le dossier de données de l'utilisateur)."""
import contextlib, os, sqlite3
from datetime import datetime

from . import reglages


@contextlib.contextmanager
def connexion():
    c = sqlite3.connect(os.path.join(reglages.dossier_donnees(), "equipe.db"), timeout=30)
    c.row_factory = sqlite3.Row
    try:
        with c:
            yield c
    finally:
        c.close()


def maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def init():
    with connexion() as c:
        c.execute("PRAGMA journal_mode=WAL")
        c.executescript("""
        CREATE TABLE IF NOT EXISTS prospects (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nom TEXT, adresse TEXT, ville TEXT, telephone TEXT, website TEXT,
            email TEXT, secteur TEXT, statut TEXT DEFAULT 'nouveau', description TEXT, source TEXT,
            couleur TEXT DEFAULT '#2563eb', preview_url TEXT, notes TEXT, date_cree TEXT, date_dernier_contact TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS prospects_unique ON prospects (LOWER(nom), LOWER(email));
        CREATE TABLE IF NOT EXISTS conversations (
            id INTEGER PRIMARY KEY AUTOINCREMENT, prospect_id INTEGER, direction TEXT, sujet TEXT, corps TEXT, date TEXT);
        CREATE TABLE IF NOT EXISTS equipe_dossiers (
            id INTEGER PRIMARY KEY AUTOINCREMENT, prospect_id INTEGER, jour TEXT, etape TEXT, agent TEXT,
            brief TEXT, url TEXT, essai INTEGER DEFAULT 0, cree TEXT, maj TEXT,
            relances INTEGER DEFAULT 0, derniere_relance TEXT, brouillon TEXT);
        CREATE TABLE IF NOT EXISTS equipe_journal (
            id INTEGER PRIMARY KEY AUTOINCREMENT, dossier_id INTEGER, de TEXT, vers TEXT, quoi TEXT, quand TEXT);
        CREATE TABLE IF NOT EXISTS messages_traites (message_id TEXT PRIMARY KEY, date TEXT);
        """)


def requete(sql: str, params=()) -> list:
    with connexion() as c:
        return [dict(r) for r in c.execute(sql, params)]


def un(sql: str, params=()):
    r = requete(sql, params)
    return r[0] if r else None


def executer(sql: str, params=()) -> int:
    with connexion() as c:
        return c.execute(sql, params).lastrowid


def prospect(pid: int) -> dict:
    return un("SELECT * FROM prospects WHERE id=?", (pid,))


def dossier(did: int) -> dict:
    return un("SELECT * FROM equipe_dossiers WHERE id=?", (did,))


def set_statut(pid: int, statut: str, **champs):
    champs.update(statut=statut, date_dernier_contact=maintenant())
    executer(f"UPDATE prospects SET {', '.join(k + '=?' for k in champs)} WHERE id=?", (*champs.values(), pid))


def ajouter_message(pid: int, direction: str, sujet: str, corps: str):
    executer("INSERT INTO conversations (prospect_id, direction, sujet, corps, date) VALUES (?,?,?,?,?)",
             (pid, direction, sujet, corps[:2000], maintenant()))


def conversation(pid: int) -> list:
    return requete("SELECT * FROM conversations WHERE prospect_id=? ORDER BY id", (pid,))
