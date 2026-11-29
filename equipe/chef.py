"""Margaux, la cheffe d'équipe : organise les cycles, garde les réglages de chacun et répond à l'utilisateur."""
import json, re, threading, time, traceback
from .base import DATA, db, journal, config, dans_les_horaires, internet_ok, maintenant, lire_json
from . import prospecteur, verificateur, createur, videaste, expediteur, suivi, projets, studio

AGENTS = {
 "atlas": dict(nom="Atlas", role="Super agent", couleur="#f59e0b", visage=2,
     mission="J'exécute les missions : créations du studio, logiciels, projets et tâches confiées à l'équipe.",
     reglages=dict(actif=True)),
 "margaux": dict(nom="Margaux", role="Cheffe d'équipe", couleur="#8b5cf6", visage=2,
     mission="J'organise le travail de l'équipe, je lance les cycles et je fais le point avec toi.",
     reglages=dict(actif=True, cycle_minutes=10)),
 "hugo": dict(nom="Hugo", role="Prospecteur", couleur="#0ea5e9", visage=0,
     mission="Je cherche des entreprises locales qui ont un site à moderniser.",
     reglages=dict(actif=True, metiers="", villes="", max_nouveaux=25)),
 "ines": dict(nom="Inès", role="Vérificatrice", couleur="#ec4899", visage=1,
     mission="Je lis chaque site : e-mail publié par l'entreprise, vrais défauts, métier. J'écarte tout ce qui n'est pas sûr.",
     reglages=dict(actif=True, max_sites=25)),
 "leo": dict(nom="Léo", role="Créateur de maquettes", couleur="#f97316", visage=3,
     mission="Je fabrique la maquette interactive : outil 3 clics, assistant urgence, logo, version mobile.",
     reglages=dict(actif=True, couleur1="", couleur2="", max_par_cycle=6)),
 "nina": dict(nom="Nina", role="Vidéaste", couleur="#22c55e", visage=4,
     mission="Je filme chaque maquette et j'ajoute la voix off française. Je peux aussi préparer un tournage OpenMontage.",
     reglages=dict(actif=True, voix="ff_siwis", vitesse=1.05, moteur="interne", openmontage_dossier="")),
 "paul": dict(nom="Paul", role="Expéditeur", couleur="#eab308", visage=5,
     mission="J'envoie un dossier à la fois, jamais deux fois à la même adresse, dans tes horaires.",
     reglages=dict(actif=True, pause=True)),      # envois suspendus tant qu'on ne les active pas
 "camille": dict(nom="Camille", role="Suivi clients", couleur="#ef4444", visage=6,
     mission="Je lis les réponses, les STOP et les mails non distribués, et je te dis qui relancer.",
     reglages=dict(actif=True, jours_avant_relance=7)),
}
FICHIER = DATA / "agents.json"
VERROU = threading.Lock()

def charger():
    d = lire_json(FICHIER.read_text(encoding="utf-8"), {}) if FICHIER.exists() else {}
    out = {}
    for k, a in AGENTS.items():
        x = json.loads(json.dumps(a)); sauv = d.get(k, {})
        x["nom"] = sauv.get("nom", x["nom"]); x["couleur"] = sauv.get("couleur", x["couleur"])
        x["reglages"].update({c: v for c, v in sauv.get("reglages", {}).items() if c in x["reglages"]})
        out[k] = x
    for k, a in projets.agents_perso().items():
        sauv = d.get(k, {})
        a["nom"] = sauv.get("nom", a["nom"]); a["couleur"] = sauv.get("couleur", a["couleur"]); a["reglages"].update(sauv.get("reglages", {}))
        out[k] = a
    return out

ARRET = DATA / "arret.flag"

def arrete():
    return ARRET.exists()

def arreter(oui):
    if oui:
        ARRET.write_text(maintenant().isoformat(), encoding="utf-8"); journal("margaux", "Tout est arrêté à ta demande.", action="arret")
    elif ARRET.exists():
        ARRET.unlink(); journal("margaux", "L'équipe reprend.", action="arret")

def executer_missions(A):
    """Les tâches que le studio sait faire sont exécutées ; les autres restent « à faire » jusqu'à ce qu'on les coche."""
    for m in [x for x in projets.missions() if x["etat"] == "a_faire"][::-1]:
        if arrete() or not A.get(m["agent"], {}).get("reglages", {}).get("actif"):
            continue
        t = projets.plat(m["texte"])
        genre = ("clip" if "clip" in t else "logiciel" if t.startswith("logiciel") else "carte" if "carte de visite" in t else
                 "flyer" if re.search(r"flyer|affiche", t) else "reseaux" if re.search(r"visuel|posts? ", t) else None)
        cible = re.split(r"\s+—\s+|\bpour\s+", m["texte"])[-1].strip(" .")
        if not genre or cible == m["texte"]:
            continue
        type_ = next((p["logiciel"] for p in projets.projets() if p["id"] == m["projet"]), "artisan")
        try:
            fichiers = studio.creer(genre, cible, type_, agent=m["agent"])
            projets.finir_mission(m["id"], "créé : " + ", ".join(fichiers), fichiers[0])
        except Exception as e:
            journal(m["agent"], f"Tâche impossible pour l'instant : {m['texte']} ({e})", action="erreur")

def en_attente(con):
    """Ce que chaque agent a devant lui, d'après l'état réel des dossiers."""
    def noms(etat, phrase):
        return [phrase.format(r["nom"] or r["domaine"]) for r in con.execute("SELECT nom,domaine FROM prospects WHERE etat=? ORDER BY cree_le LIMIT 12", (etat,))]
    out = {"ines": noms("trouve", "vérifier le site de {}"), "leo": noms("verifie", "faire la maquette de {}"),
           "nina": noms("maquette", "tourner la vidéo de {}"), "paul": noms("pret", "envoyer le dossier de {}")}
    out["camille"] = [f"relancer {r['nom']} (sur ton clic)" for r in a_relancer(con)[:12]]
    if out["nina"] and not videaste.outils_prets():
        out["nina"].insert(0, "outils vidéo à installer (voir LISEZMOI) avant de pouvoir filmer")
    return out

def sauver(agents):
    FICHIER.write_text(json.dumps({k: {"nom": a["nom"], "couleur": a["couleur"], "reglages": a["reglages"]} for k, a in agents.items()},
                                  ensure_ascii=False, indent=1), encoding="utf-8")

_envoi = threading.Lock()

def envoyer_si_possible():
    """Paul : un dossier à la fois, au rythme de la formule. Un seul envoi peut être en cours."""
    r = charger()["paul"]["reglages"]
    if arrete() or not r["actif"] or r.get("pause") or not _envoi.acquire(blocking=False):
        return 0
    try:
        return expediteur.tourner(r)
    finally:
        _envoi.release()

RESERVE = 30            # Hugo continue de chercher tant qu'il y a moins de 30 dossiers en cours

def cycle(force=False, lieu=None):
    if arrete():
        return "tout est arrêté"
    if not VERROU.acquire(blocking=False):
        return "un cycle est déjà en cours"
    try:
        A = charger(); R = lambda k: A[k]["reglages"]
        if not R("margaux")["actif"] and not force:
            return "équipe en pause"
        journal("margaux", "Début du cycle." + ("" if internet_ok() else " Pas d'Internet : on prépare ce qui peut l'être hors ligne."), action="cycle")
        con = db()
        if R("atlas")["actif"]:
            executer_missions(A)
        etapes = [("camille", lambda: suivi.tourner(R("camille")) if dans_les_horaires() or force else 0),
                  ("paul", envoyer_si_possible)]
        en_cours = con.execute("SELECT COUNT(*) FROM prospects WHERE etat IN ('trouve','verifie','maquette','pret')").fetchone()[0]
        if lieu or en_cours < RESERVE:
            etapes.append(("hugo", lambda: prospecteur.tourner(R("hugo"), int(R("hugo")["max_nouveaux"]), lieu)))
        etapes += [("ines", lambda: verificateur.tourner(int(R("ines")["max_sites"]))),
                   ("leo", lambda: createur.tourner(R("leo"), int(R("leo")["max_par_cycle"]))),
                   ("nina", lambda: videaste.tourner(R("nina"), 3))]
        for k, f in etapes:
            if arrete() or not R(k)["actif"]:
                continue
            try:
                f()
            except Exception as e:
                journal(k, f"Erreur : {e}", action="erreur")
                (DATA / "erreurs.txt").open("a", encoding="utf-8").write(traceback.format_exc() + "\n")
        journal("margaux", "Fin du cycle.", action="cycle")
        return "cycle terminé"
    finally:
        VERROU.release()

def boucle():
    while True:
        A = charger(); m = A["margaux"]["reglages"]
        if m["actif"]:
            try:
                cycle()
            except Exception as e:
                journal("Margaux", f"Erreur de cycle : {e}", action="erreur")
        time.sleep(max(5, int(m.get("cycle_minutes") or 30)) * 60)

def etat_de(k, con):
    q = lambda s, *a: con.execute(s, a).fetchone()[0]
    if k == "hugo":   return f"{q('SELECT COUNT(*) FROM prospects')} sites trouvés au total, {q('SELECT COUNT(*) FROM prospects WHERE etat=?', 'trouve')} en attente de vérification."
    if k == "ines":   return f"{q('SELECT COUNT(*) FROM prospects WHERE etat NOT IN (?,?)', 'trouve', 'rejete')} sites retenus, {q('SELECT COUNT(*) FROM prospects WHERE etat=?', 'rejete')} écartés."
    if k == "leo":    return f"{q('SELECT COUNT(*) FROM prospects WHERE maquette IS NOT NULL')} maquettes faites, {q('SELECT COUNT(*) FROM prospects WHERE etat=?', 'verifie')} à faire."
    if k == "nina":   return f"{q('SELECT COUNT(*) FROM prospects WHERE video IS NOT NULL')} vidéos faites, {q('SELECT COUNT(*) FROM prospects WHERE etat=?', 'maquette')} à tourner."
    if k == "paul":   return f"{q('SELECT COUNT(*) FROM prospects WHERE envoye_le IS NOT NULL')} dossiers envoyés, dont {expediteur.envoyes_aujourdhui(con)} aujourd'hui ; {q('SELECT COUNT(*) FROM prospects WHERE etat=?', 'pret')} prêts à partir."
    if k == "camille":return f"{q('SELECT COUNT(*) FROM reponses')} réponses reçues, {q('SELECT COUNT(*) FROM prospects WHERE stop=1')} STOP, {q('SELECT COUNT(*) FROM prospects WHERE rebond=1')} mails non distribués, {len(a_relancer(con))} personne(s) à relancer."
    if k == "margaux": return f"Internet : {'oui' if internet_ok() else 'non'}. Horaires d'envoi : {'ouverts' if dans_les_horaires() else 'fermés'}."
    ms = [m for m in projets.missions() if m["agent"] == k]
    faites = sum(m["etat"] == "fait" for m in ms)
    if k == "atlas":  return f"{len(studio.liste())} fichier(s) créé(s) au studio, {len(projets.projets())} projet(s). Prêt pour une mission."
    return f"{faites} tâche(s) faite(s), {len(ms) - faites} à faire."

def a_relancer(con):
    j = int(charger()["camille"]["reglages"].get("jours_avant_relance") or 7)
    lim = (maintenant() - __import__("datetime").timedelta(days=j)).isoformat()
    return [dict(r) for r in con.execute("""SELECT url,nom,email,tel,envoye_le FROM prospects WHERE envoye_le IS NOT NULL AND envoye_le<?
            AND reponse=0 AND stop=0 AND rebond=0 AND relance_le IS NULL""", (lim,)).fetchall()]
