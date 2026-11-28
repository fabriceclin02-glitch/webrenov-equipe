"""Clipia, l'intelligence qui dirige l'équipe : comprend les ordres courants sans aucune IA ; si une IA locale tourne, elle discute en plus."""
import json, re, threading
from .base import db, journal, maintenant
from . import chef, expediteur, ia, projets, studio
from .projets import plat

AIDE = ("Je comprends par exemple : « fais le bilan », « qui faut-il relancer ? », « qu'est-ce qu'il reste à faire ? », « que fait Léo ? », "
        "« mets Hugo en pause », « reprends Hugo », « renomme Paul en Victor », « donne à Inès la tâche : vérifier les sites de Sedan », "
        "« crée un projet pour la pizzeria Da Marco », « crée un flyer pour Boulangerie Martin », « crée un logiciel de location pour Alpha Loc », "
        "« lance un cycle », « tout arrêter », « reprends tout ».")

def trouver_agent(texte, A):
    t = " " + re.sub(r"[^a-z0-9]+", " ", plat(texte)) + " "
    for k, a in A.items():
        if f" {plat(a['nom'])} " in t:
            return k
    return None

def bilan():
    con = db(); q = lambda s: con.execute(s).fetchone()[0]
    envoyes, reponses = q("SELECT COUNT(*) FROM prospects WHERE envoye_le IS NOT NULL"), q("SELECT COUNT(*) FROM prospects WHERE reponse=1")
    interesses = q("SELECT COUNT(DISTINCT url) FROM reponses WHERE type='interesse'")
    prets, trouves = q("SELECT COUNT(*) FROM prospects WHERE etat='pret'"), q("SELECT COUNT(*) FROM prospects")
    maquettes = q("SELECT COUNT(*) FROM prospects WHERE maquette IS NOT NULL"); con.close()
    a_faire = sum(1 for m in projets.missions() if m["etat"] == "a_faire")
    conseils = []
    if interesses:
        conseils.append(f"appelle en premier les {interesses} personne(s) intéressée(s)")
    if chef.charger()["paul"]["reglages"].get("pause"):
        conseils.append("les envois sont suspendus : réactive-les chez Paul seulement quand tu veux que cette équipe écrive")
    if a_faire:
        conseils.append(f"{a_faire} tâche(s) attendent dans « Toutes les tâches »")
    if not trouves:
        conseils.append("lance un cycle pour que Hugo cherche des sites")
    return (f"Bilan : {trouves} site(s) trouvé(s), {maquettes} maquette(s), {prets} dossier(s) prêt(s), {envoyes} envoyé(s), "
            f"{reponses} réponse(s) dont {interesses} intéressée(s)." + (" Conseil : " + " ; ".join(conseils) + "." if conseils else ""))

def relances():
    con = db()
    chauds = [dict(r) for r in con.execute("SELECT DISTINCT p.nom,p.tel,p.email FROM reponses r JOIN prospects p ON p.url=r.url WHERE r.type='interesse' AND p.stop=0")]
    L = chef.a_relancer(con); con.close()
    if not chauds and not L:
        return "Personne à relancer pour l'instant."
    lignes = [f"{p['nom']} : à appeler ({p['tel']})" if p["tel"] else f"{p['nom']} : réponds par mail à {p['email']}" for p in chauds]
    lignes += [f"{p['nom']} : sans réponse, " + (f"un appel ({p['tel']}) vaut mieux qu'un mail" if p["tel"] else "une seule relance par mail") for p in L]
    return " · ".join(lignes[:12])

def reste_a_faire(A, k=None):
    L = [m for m in projets.missions() if m["etat"] == "a_faire" and (not k or m["agent"] == k)]
    con = db(); attente = chef.en_attente(con); con.close()
    lignes = [f"{A.get(m['agent'], {}).get('nom', m['agent'])} : {m['texte']}" for m in L]
    lignes += [f"{A[i]['nom']} : {t}" for i, liste in attente.items() if (not k or i == k) for t in liste]
    return ("À faire : " + " · ".join(lignes[:14]) + (f" … et {len(lignes) - 14} autre(s)." if len(lignes) > 14 else "")) if lignes else "Rien en attente."

def _nom_apres_pour(texte):
    m = re.search(r"\bpour\s+(?:la |le |les |l'|l’|un |une )?(.+)$", texte, re.I)
    return m.group(1).strip(" .!?«»\"") if m else ""

def comprendre(texte, agent_par_defaut="atlas"):
    """La réponse à un ordre connu, sinon None."""
    A = chef.charger(); brut = texte.strip(); t = plat(brut).replace("’", "'")
    k = trouver_agent(brut, A)
    if re.search(r"tout arreter|arrete tout|stop general|tout stopper", t):
        chef.arreter(True); return "Tout est arrêté : plus aucun cycle ni envoi tant que tu ne dis pas « reprends tout »."
    if re.search(r"reprends? tout|tout reprendre", t):
        chef.arreter(False); return "L'équipe reprend. Les envois restent suspendus s'ils l'étaient chez Paul."
    m = re.search(r"renomme\s+\S+.*?\ben\s+(.+)$", brut, re.I)
    if m and k:
        ancien, nouveau = A[k]["nom"], m.group(1).strip(" .!«»\"")[:30]
        A[k]["nom"] = nouveau; chef.sauver(A); journal(k, f"{ancien} s'appelle maintenant {nouveau}.", action="reglage")
        return f"C'est fait : {ancien} s'appelle maintenant {nouveau}."
    m = re.search(r"(?:t[aâ]che|mission)\s*(?::|de|d'|pour)?\s+(.+)$", brut, re.I)
    if k and m and re.search(r"donne|ajoute|nouvelle|confie", t):
        projets.creer_mission(k, m.group(1).strip(" .«»\"")); return f"Tâche notée pour {A[k]['nom']} : elle est dans « À faire »."
    if re.search(r"\b(cree|creer|prepare|fais|genere)\b", t):
        genre = ("clip" if re.search(r"\bclip\b", t) else "projet" if "projet" in t else "logiciel" if "logiciel" in t else "carte" if "carte de visite" in t else
                 "flyer" if re.search(r"flyer|affiche|prospectus", t) else
                 "reseaux" if re.search(r"visuel|instagram|facebook|tiktok|whatsapp|post", t) else None)
        if genre:
            nom = _nom_apres_pour(brut) or (re.sub(r"(?i)^.*?projet\s+", "", brut).strip(" .") if genre == "projet" else "")
            if not nom:
                return "Pour qui ? Dis par exemple « crée un flyer pour Boulangerie Martin »."
            if genre == "projet":
                n = projets.creer_projet(nom, reserves=tuple(chef.AGENTS))
                p = next(x for x in projets.projets() if x["id"] == n)
                noms = [chef.charger()[i]["nom"] for i in p["agents"]]
                return f"Projet « {nom} » créé, secteur {p['secteur']}, avec {', '.join(noms)}. {p['a_faire']} tâches sont à faire."
            type_ = ("location" if "location" in t else "immobilier" if "immobili" in t else "restaurant" if "restaur" in t else
                     "achat-vente" if re.search(r"achat|vente|stock", t) else projets.SECTEURS[projets.secteur_de(brut)][3])
            fichiers = studio.creer(genre, nom, type_)
            return f"C'est prêt pour {nom} : {', '.join(fichiers)}. Tu les trouves dans l'onglet Studio."
    if re.search(r"bilan|resultat|analyse|ou en est[- ]on|point sur", t) and not k:
        return bilan()
    if re.search(r"relanc", t) and re.search(r"qui|faut|liste", t):
        return relances()
    if re.search(r"reste a faire|a faire|en attente", t):
        return reste_a_faire(A, k)
    if re.search(r"lance.*cycle|cycle maintenant", t):
        if chef.arrete():
            return "Tout est arrêté : dis d'abord « reprends tout »."
        threading.Thread(target=chef.cycle, kwargs={"force": True}, daemon=True).start()
        return "Je lance un cycle : regarde « Toutes les tâches »."
    if k and re.search(r"\bpause\b|arrete", t):
        A[k]["reglages"]["actif"] = False; chef.sauver(A); return f"{A[k]['nom']} est en pause."
    if k and re.search(r"reprend|redemarre|au travail", t):
        A[k]["reglages"]["actif"] = True; chef.sauver(A); return f"{A[k]['nom']} reprend le travail."
    if k and re.search(r"que fait|ou en est|fait quoi|taches", t):
        con = db(); etat = chef.etat_de(k, con)
        d = con.execute("SELECT detail FROM taches WHERE agent=? ORDER BY id DESC LIMIT 1", (k,)).fetchone(); con.close()
        return f"{A[k]['nom']} : {etat} Dernière action : {d['detail'].rstrip('.') if d else 'aucune pour le moment'}. {reste_a_faire(A, k)}"
    return None

def repondre(k, texte):
    """Conversation avec Clipia (k = « clipia ») ou avec un agent."""
    texte = texte.strip()[:2000]
    A = chef.charger()
    if k != "clipia" and k not in A:
        raise ValueError("agent inconnu")
    con = db()
    historique = [{"role": "user" if r["de"] == "moi" else "assistant", "content": r["texte"]}
                  for r in con.execute("SELECT de,texte FROM messages WHERE agent=? ORDER BY id DESC LIMIT 6", (k,)).fetchall()][::-1]
    con.execute("INSERT INTO messages(agent,de,texte,quand) VALUES(?,?,?,?)", (k, "moi", texte, maintenant().isoformat(timespec="seconds")))
    con.commit(); con.close()
    t = plat(texte)
    if k in ("clipia", "atlas", "margaux"):
        rep = comprendre(texte)
    else:                       # un agent : les ordres courts s'adressent à lui
        nom = A[k]["nom"]
        if re.match(r"(fais|ajoute|prepare|tache\s*:)", t):
            projets.creer_mission(k, re.sub(r"(?i)^t[aâ]che\s*:\s*", "", texte)); rep = "C'est noté dans ma liste « À faire »."
        elif re.search(r"\b(cree|creer|genere|donne|bilan|renomme|lance)\b|relanc|a faire|tout arreter|reprends? tout", t):
            rep = comprendre(texte)                   # le prénom ne doit pas se coller au nom d'une entreprise
        else:
            rep = comprendre(f"que fait {nom}" if re.search(r"ou en es|tu fais quoi|que fais", t) else f"{texte} {nom}")
    if rep is None:
        con = db(); etat = chef.etat_de(k, con) if k in A else bilan(); con.close()
        qui = "Clipia, l'intelligence qui dirige l'équipe" if k == "clipia" else f"{A[k]['nom']}, {A[k]['role']}"
        rep = ia.demander(f"Tu es {qui} dans Web Rénov Équipe. Réponds en français en 2 à 4 phrases, uniquement avec des faits. "
                          f"État : {etat} Tu n'inventes aucun chiffre ni aucun envoi, et tu ne prétends pas avoir fait une action.",
                          historique + [{"role": "user", "content": texte}])
        if not rep:
            rep = AIDE if k == "clipia" else f"{etat} (IA locale non lancée : je comprends les ordres courants.) " + AIDE
    con = db()
    con.execute("INSERT INTO messages(agent,de,texte,quand) VALUES(?,?,?,?)", (k, "agent", rep, maintenant().isoformat(timespec="seconds")))
    con.commit(); con.close()
    return rep
