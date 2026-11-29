"""Le « bureau » des agents : discussions à plusieurs, routines programmées et demandes d'accord."""
import datetime as dt, json, re, threading, time, traceback
from .base import db, journal, maintenant, lire_json
from . import chef, clipia, expediteur, projets
from . import pilote
from .projets import plat

def base():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS groupes(id INTEGER PRIMARY KEY, nom TEXT, membres TEXT);
    CREATE TABLE IF NOT EXISTS routines(id INTEGER PRIMARY KEY, agent TEXT, ordre TEXT, minutes INTEGER, heure TEXT,
      pause INTEGER DEFAULT 0, dernier TEXT, historique TEXT DEFAULT '[]', cree TEXT);
    CREATE TABLE IF NOT EXISTS accords(id INTEGER PRIMARY KEY, agent TEXT, texte TEXT, action TEXT, cible TEXT,
      etat TEXT DEFAULT 'attente', cree TEXT);
    """)
    return con

def _lire(sql, p=()):
    con = base()
    try:
        return [dict(r) for r in con.execute(sql, p)]
    finally:
        con.close()

def _ecrire(sql, p=()):
    con = base()
    try:
        n = con.execute(sql, p).lastrowid; con.commit(); return n
    finally:
        con.close()

def poster(fil, de, texte):
    _ecrire("INSERT INTO messages(agent,de,texte,quand) VALUES(?,?,?,?)", (fil, de, texte, maintenant().isoformat(timespec="seconds")))

# ─── Routines ────────────────────────────────────────────────────────────────

def lire_routine(texte):
    """(ordre, minutes, heure) si la phrase demande une routine, sinon None."""
    for motif, genre in ((r"(?:tous les jours|chaque jour|chaque matin)(?:\s+(?:à|a)\s+(\d{1,2})\s*(?:h|:)\s*(\d{2})?)?", "jour"),
                         (r"toutes?\s+les\s+(\d+)?\s*(minutes?|min|heures?|h)\b", "intervalle")):
        m = re.search(motif, texte, re.I)
        if not m:
            continue
        ordre = (texte[:m.start()] + " " + texte[m.end():]).strip(" ,:.;")
        if not ordre:
            return None
        if genre == "jour":
            h, mn = int(m.group(1) or 9), int(m.group(2) or 0)
            return (ordre, 0, f"{h:02d}:{mn:02d}") if h < 24 and mn < 60 else None
        n = int(m.group(1) or 1)
        return ordre, max(5, n * (60 if m.group(2).lower().startswith("h") else 1)), ""
    return None

def creer_routine(agent, ordre, minutes=0, heure=""):
    ordre = (ordre or "").strip()[:300]
    if agent not in chef.charger() or not ordre or not (minutes or re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", heure or "")):
        raise ValueError("routine incomplète")
    if len(_lire("SELECT id FROM routines WHERE agent=?", (agent,))) >= 20:
        raise ValueError("20 routines au plus par agent")
    n = _ecrire("INSERT INTO routines(agent,ordre,minutes,heure,dernier,cree) VALUES(?,?,?,?,?,?)",
                (agent, ordre, max(5, int(minutes)) if minutes else 0, heure,
                 # une routine quotidienne dont l'heure est passée commence demain ; un intervalle commence après sa durée
                 maintenant().isoformat(timespec="seconds") if minutes or heure <= maintenant().strftime("%H:%M") else None,
                 maintenant().isoformat(timespec="seconds")))
    journal(agent, f"Routine programmée : {ordre} ({'toutes les %d min' % minutes if minutes else 'chaque jour à ' + heure}).", action="reglage")
    return n

def due(r, quand=None):
    quand = quand or maintenant()
    if r["pause"]:
        return False
    dernier = dt.datetime.fromisoformat(r["dernier"]) if r["dernier"] else None
    if r["minutes"]:
        return not dernier or quand - dernier >= dt.timedelta(minutes=r["minutes"])
    return quand.strftime("%H:%M") >= r["heure"] and (not dernier or dernier.date() < quand.date())

def executer_routine(r):
    agent, ordre = r["agent"], r["ordre"]
    try:
        nom = chef.charger()[agent]["nom"]
        if re.search(r"synchronis.*paiement|paiements?.*synchronis", plat(ordre)):
            from . import compta
            ordre_traite = compta.synchroniser()["bilan"]
        elif pilote.est_un_ordre(ordre):
            ordre_traite = demander_a_atlas(agent, ordre)
        else:
            ordre_traite = None
        rep = ordre_traite or clipia.comprendre(ordre) or clipia.comprendre(f"{ordre} {nom}")
        if not rep:
            projets.creer_mission(agent, ordre); rep = "J'ai ajouté cette tâche à ma liste « À faire »."
        reussi = True
    except Exception as e:
        rep, reussi = f"La routine a échoué : {e}", False
    poster(agent, "agent", f"⏰ Routine « {ordre} » : {rep}")
    histo = (lire_json(r["historique"], []) + [{"quand": maintenant().isoformat(timespec="seconds"), "reussi": reussi}])[-20:]
    _ecrire("UPDATE routines SET dernier=?, historique=? WHERE id=?", (maintenant().isoformat(timespec="seconds"), json.dumps(histo), r["id"]))
    journal(agent, f"Routine exécutée : {ordre}", action="mission" if reussi else "erreur")

_verrou = threading.Lock()

def tourner_routines():
    if chef.arrete():
        return 0
    with _verrou:
        L = [r for r in _lire("SELECT * FROM routines") if due(r) and chef.charger().get(r["agent"], {}).get("reglages", {}).get("actif")]
        for r in L:
            executer_routine(r)
        return len(L)

def boucle_routines():
    while True:
        try:
            tourner_routines()
            chef.envoyer_si_possible()          # Paul a son propre rythme, indépendant des cycles de préparation
        except Exception:
            traceback.print_exc()
        time.sleep(60)

def action_routine(n, quoi):
    r = next((x for x in _lire("SELECT * FROM routines WHERE id=?", (n,))), None)
    if not r:
        raise ValueError("routine introuvable")
    if quoi == "pause":
        _ecrire("UPDATE routines SET pause=? WHERE id=?", (0 if r["pause"] else 1, n))
    elif quoi == "supprimer":
        _ecrire("DELETE FROM routines WHERE id=?", (n,))
    elif quoi == "tester":
        if chef.arrete():
            raise ValueError("tout est arrêté")
        with _verrou:
            executer_routine(r)

# ─── Demandes d'accord : les actions sensibles attendent un clic ─────────────

def demande_sensible(agent, texte):
    t = plat(texte)
    if re.search(r"\b(active|activer|reactive|autorise|reprends?)\b.*\benvois?\b", t):
        return ("Activer les envois ? De vrais mails partiront depuis cette équipe, en plus de ton équipe actuelle.", "activer_envois", "")
    m = re.search(r"^\s*relance[rz]?\s+(.+)$", texte, re.I)
    if m:
        cible = m.group(1).strip(" .!?")
        p = next((x for x in chef.a_relancer(base()) if plat(cible) in plat(x["nom"] or "")), None)
        if p:
            return (f"Envoyer une relance à {p['nom']} ({p['email']}) ? Un message envoyé ne peut pas être repris.", "relancer", p["url"])
    return None

def creer_accord(agent, texte, action, cible):
    return _ecrire("INSERT INTO accords(agent,texte,action,cible,cree) VALUES(?,?,?,?,?)",
                   (agent, texte, action, cible, maintenant().isoformat(timespec="seconds")))

def decider(n, oui):
    a = next((x for x in _lire("SELECT * FROM accords WHERE id=? AND etat='attente'", (n,))), None)
    if not a:
        raise ValueError("cette demande n'est plus en attente")
    _ecrire("UPDATE accords SET etat=? WHERE id=?", ("accepté" if oui else "refusé", n))
    if not oui:
        poster(a["agent"], "agent", "C'est noté, je ne le fais pas.")
        return
    if a["action"] == "pilotage_une_fois":
        if pilote.autorise():
            lancer_pilotage(a["cible"])
        else:
            poster("atlas", "agent", "Je n'ai pas la main : dis-moi d'abord « prends le contrôle ».")
    elif a["action"] == "pilotage":
        pilote.autoriser(True)
        poster(a["agent"], "agent", "C'est fait, j'ai la main. " + pilote.MODE_D_EMPLOI)
        if a["cible"]:
            lancer_pilotage(a["cible"])
    elif a["action"] == "activer_envois":
        A = chef.charger(); A["paul"]["reglages"]["pause"] = False; chef.sauver(A)
        journal("paul", "Envois activés avec ton accord.", action="reglage")
        poster(a["agent"], "agent", "Les envois sont activés, au rythme de votre formule. Dis « mets les envois en pause » pour les arrêter.")
    elif a["action"] == "relancer":
        ok, message = expediteur.relancer(a["cible"])
        poster(a["agent"], "agent", ("C'est fait : " if ok else "Je n'ai pas pu : ") + message + ".")

# ─── Atlas aux commandes du PC ──────────────────────────────────────────────

def nom_de(fil):
    if fil == "clipia":
        return "Clipia"
    return chef.charger().get(fil, {}).get("nom", "un agent")

def lancer_pilotage(texte, demandeur="atlas"):
    """Atlas exécute, puis rend compte à lui-même et à celui qui a demandé."""
    def travail():
        bilan = pilote.executer(texte)
        poster("atlas", "agent", bilan)
        if demandeur != "atlas":
            poster(demandeur, "agent", "Atlas a répondu : " + bilan)
    threading.Thread(target=travail, daemon=True).start()

def message_au_pilote(texte, demandeur="atlas"):
    """Appelé UNIQUEMENT par le serveur, pour un message que le propriétaire écrit ou dit lui-même à un agent.
    Seul Atlas touche au PC : les autres lui transmettent. Renvoie True s'il s'agissait du PC."""
    texte = (texte or "").strip()[:2000]
    quoi = pilote.demande_de_controle(texte)
    if quoi != "retirer" and quoi != "donner" and not pilote.est_un_ordre(texte):
        return False
    if demandeur != "atlas":
        poster(demandeur, "moi", texte)
        poster(demandeur, "agent", "Je n'ai pas accès au PC : seul Atlas l'a. Je lui transmets ta demande.")
        poster("atlas", "agent", f"{nom_de(demandeur)} me demande : « {texte} »")
    else:
        poster("atlas", "moi", texte)
    def repondre(m):
        poster("atlas", "agent", m)
        if demandeur != "atlas":
            poster(demandeur, "agent", "Atlas a répondu : " + m)
    if quoi == "retirer":
        pilote.autoriser(False); repondre("C'est fait : je n'ai plus la main sur ta souris ni sur ton clavier.")
    elif not pilote.DISPONIBLE:
        repondre("Le pilotage de la souris et du clavier n'existe que sous Windows pour l'instant.")
    elif not pilote.autorise():
        creer_accord("atlas", pilote.QUESTION, "pilotage", "" if quoi == "donner" else texte)
        repondre("J'ai besoin de ton accord : ouvre ma conversation et réponds avec la carte.")
    elif quoi == "donner":
        repondre("J'ai déjà la main. " + pilote.MODE_D_EMPLOI)
    else:
        lancer_pilotage(texte, demandeur)
    return True

def demander_a_atlas(agent, ordre):
    """Une demande qu'un agent fait de lui-même (routine programmée) : Atlas attend le clic du propriétaire."""
    qui = nom_de(agent)
    if not any(x["cible"] == ordre for x in _lire("SELECT cible FROM accords WHERE etat='attente' AND action='pilotage_une_fois'")):
        creer_accord("atlas", f"{qui} demande à Atlas d'exécuter sur ton PC : « {ordre} ». Le faire maintenant ?", "pilotage_une_fois", ordre)
        poster("atlas", "agent", f"{qui} me demande : « {ordre} ». J'attends ton accord sur la carte.")
    return "J'ai demandé à Atlas ; il attend ton accord dans sa conversation."

# ─── Les conversations ───────────────────────────────────────────────────────

def dire(agent, texte):
    """Un message à un agent."""
    texte = (texte or "").strip()[:2000]
    if not texte:
        raise ValueError("message vide")
    if agent != "clipia" and agent not in chef.charger():
        raise ValueError("agent inconnu")
    if re.search(r"(pause|suspends?|coupe|arrete).*envois?|envois?.*(pause|suspend)", plat(texte)):
        A = chef.charger(); A["paul"]["reglages"]["pause"] = True; chef.sauver(A)
        poster(agent, "moi", texte); poster(agent, "agent", "Les envois sont suspendus.")
        return
    if re.search(r"synchronis.*paiement|paiements?.*synchronis", plat(texte)):
        poster(agent, "moi", texte)
        try:
            from . import compta
            poster(agent, "agent", compta.synchroniser()["bilan"])
        except ValueError as e:
            poster(agent, "agent", str(e))
        return
    routine = lire_routine(texte) if agent != "clipia" else None
    if routine:
        creer_routine(agent, *routine)
        poster(agent, "moi", texte)
        poster(agent, "agent", f"Routine programmée : « {routine[0]} » "
               + (f"toutes les {routine[1]} minutes." if routine[1] else f"chaque jour à {routine[2]}.") + " Elle tourne tant que l'équipe est ouverte.")
        return
    sensible = demande_sensible(agent, texte)
    if sensible:
        poster(agent, "moi", texte); creer_accord(agent, *sensible)
        poster(agent, "agent", "J'ai besoin de ton accord : réponds avec la carte ci-dessous.")
        return
    clipia.repondre(agent, texte)

METIERS = {"leo": r"maquette|flyer|affiche|carte de visite", "nina": r"video|visuel|instagram|tiktok|facebook", "hugo": r"prospect|cherche|trouve",
           "ines": r"verifi|constat|defaut", "paul": r"envoi|envoie|mail", "camille": r"reponse|relance|client", "atlas": r"logiciel|projet|mission",
           "margaux": r"bilan|cycle|equipe|point"}

def qui_repond(texte, membres, A):
    t = plat(texte)
    if "@tous" in t or "@everyone" in t:
        return list(membres)
    cites = [k for k in membres if re.search(rf"@?\b{re.escape(plat(A[k]['nom']))}\b", t)]
    if cites:
        return cites
    return [next((k for k in membres if k in METIERS and re.search(METIERS[k], t)), membres[0])]

def creer_groupe(nom, membres):
    A = chef.charger(); membres = [m for m in dict.fromkeys(membres) if m in A]
    if not 2 <= len(membres) <= 6:
        raise ValueError("un groupe compte de 2 à 6 agents")
    return _ecrire("INSERT INTO groupes(nom,membres) VALUES(?,?)",
                   ((nom or "").strip()[:40] or ", ".join(A[m]["nom"] for m in membres), json.dumps(membres)))

def dire_au_groupe(n, texte):
    g = next((x for x in _lire("SELECT * FROM groupes WHERE id=?", (n,))), None)
    texte = (texte or "").strip()[:2000]
    if not g or not texte:
        raise ValueError("groupe introuvable ou message vide")
    A = chef.charger(); fil = f"groupe:{n}"; membres = [m for m in lire_json(g["membres"], []) if m in A]
    poster(fil, "moi", texte)
    propre = re.sub(r"@(tous|everyone)\b", " ", texte, flags=re.I).replace("@", "").strip()
    for k in qui_repond(texte, membres, A):
        nom = A[k]["nom"]
        ordre = propre if re.search(rf"\b{re.escape(plat(nom))}\b", plat(propre)) else f"{propre} {nom}"
        rep = clipia.comprendre(propre) if re.search(r"\b(cree|creer|prepare|genere|bilan|donne)\b", plat(propre)) else clipia.comprendre(ordre)
        if not rep:
            con = base(); rep = chef.etat_de(k, con); con.close()
        poster(fil, k, rep)

def etat():
    groupes = _lire("SELECT * FROM groupes ORDER BY id")
    for g in groupes:
        g["membres"] = lire_json(g["membres"], [])
        g["messages"] = _lire("SELECT de,texte,quand FROM messages WHERE agent=? ORDER BY id DESC LIMIT 60", (f"groupe:{g['id']}",))[::-1]
    routines = _lire("SELECT * FROM routines ORDER BY id")
    for r in routines:
        r["historique"] = lire_json(r["historique"], [])
    return {"groupes": groupes, "routines": routines, "accords": _lire("SELECT * FROM accords WHERE etat='attente' ORDER BY id")}
