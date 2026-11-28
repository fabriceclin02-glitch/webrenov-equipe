"""L'équipe : cinq agents qui se passent chaque dossier.

  1. Prospection   choisit les prospects (adresse email publiée seulement) et valide les réponses aux clients.
  2. Création      prépare le brief de la maquette avec les seules informations connues du prospect.
  3. Fabrication   construit la maquette, la met en ligne puis vérifie qu'elle s'ouvre.
  4. Expédition    vérifie tout (maquette en ligne, nom, adresse, doublon, horaire, plafond) et envoie ; relance.
  5. Réception     lit les réponses, les analyse et les renvoie à Création ou à Prospection.

Chaque passage d'un agent à l'autre est écrit dans les tables `equipe_dossiers` et `equipe_journal`.
En mode essai (réglage de départ), TOUS les messages partent vers la boîte de l'utilisateur : aucun prospect n'est contacté.
"""
import html as h
import json, random, re, threading, time, traceback
from datetime import datetime, timedelta

from . import base, courrier, prospects, publication, reglages, textes
from .maquette import page_pour

STATUTS_CONTACTES = ("equipe_envoyé", "equipe_discussion", "vendu", "desinscrit", "adresse_invalide", "sans_relance")
ESSAIS_PAR_JOUR = 2
MAX_SORTANTS = 8          # au-delà, un humain reprend la conversation
ATTENTE_EN_LIGNE = (12, 20)   # essais, secondes entre deux essais
PAUSE_ENVOIS = (40, 90)       # jamais en rafale


def passer(d: dict, de: str, vers: str, etape: str, quoi: str, **champs):
    """Un agent passe le dossier à un autre : l'étape change et la délégation est écrite au journal."""
    quand = base.maintenant()
    sets = "".join(f", {k}=?" for k in champs)
    base.executer(f"UPDATE equipe_dossiers SET etape=?, agent=?, maj=?{sets} WHERE id=?", (etape, vers, quand, *champs.values(), d["id"]))
    base.executer("INSERT INTO equipe_journal (dossier_id, de, vers, quoi, quand) VALUES (?,?,?,?,?)", (d["id"], de, vers, quoi, quand))
    d.update(etape=etape, agent=vers, **champs)
    print(f"  [{de} → {vers}] {quoi}", flush=True)


def creneau_ouvert(r: dict) -> bool:
    return r["heure_debut"] <= datetime.now().hour < r["heure_fin"]


def envois_du_jour() -> int:
    return base.un("SELECT COUNT(*) n FROM conversations WHERE direction='out' AND date>=?", (datetime.now().strftime("%Y-%m-%d"),))["n"]


def deja_contacte(adresse: str, sauf_id: int) -> bool:
    marques = ",".join("?" * len(STATUTS_CONTACTES))
    return bool(base.un(f"SELECT 1 FROM prospects WHERE LOWER(email)=? AND id!=? AND statut IN ({marques}) LIMIT 1",
                        (adresse.lower(), sauf_id, *STATUTS_CONTACTES)))


def alerter(p: dict, motif: str, message: str, url: str):
    """Prévient l'utilisateur, dans sa propre boîte, qu'il doit reprendre la main."""
    corps = (f"<p><strong>{h.escape(p['nom'])}</strong> ({h.escape(p.get('secteur') or '')}, {h.escape(p.get('ville') or '')}) : "
             f"{h.escape(motif)}.</p><p style='font-size:18px'>À appeler : <strong>{h.escape(p.get('telephone') or 'pas de numéro connu')}</strong></p>"
             f"<blockquote>{h.escape(message[:900])}</blockquote><p>Adresse : {h.escape(p.get('email') or '')}<br>Maquette : {h.escape(url or '')}</p>")
    courrier.envoyer(reglages.lire()["mail_adresse"], f"À rappeler — {p['nom']}", corps)


class Prospection:
    nom = "Prospection"

    @staticmethod
    def note(p: dict) -> int:
        """Priorité d'après ce qu'on sait vraiment de lui."""
        mobile = re.sub(r"\D", "", p.get("telephone") or "")[:2] in ("06", "07")
        return ((3 if (p.get("secteur") or "") in prospects.HEBERGEMENTS else 0) + (1 if len(p.get("description") or "") >= 200 else 0)
                + (2 if mobile else 0) + (2 if not (p.get("website") or "").strip() else 0))

    def choisir(self, combien: int, essai: bool) -> list:
        deja = "SELECT prospect_id FROM equipe_dossiers" + ("" if essai else " WHERE essai=0")
        lignes = base.requete(f"SELECT * FROM prospects WHERE statut='nouveau' AND id NOT IN ({deja}) ORDER BY id DESC LIMIT 3000")
        lignes.sort(key=lambda p: -self.note(p))
        dossiers, vus = [], set()
        for p in lignes:
            if len(dossiers) >= combien:
                break
            adresse = p["email"].strip().lower()
            if adresse in vus or not prospects.adresse_ok(p) or deja_contacte(adresse, p["id"]):
                continue
            vus.add(adresse)
            quand = base.maintenant()
            did = base.executer("INSERT INTO equipe_dossiers (prospect_id, jour, etape, agent, essai, cree, maj) VALUES (?,?,?,?,?,?,?)",
                                (p["id"], quand[:10], "choisi", self.nom, int(essai), quand, quand))
            if not essai:
                base.set_statut(p["id"], "equipe")
            d = base.dossier(did)
            passer(d, self.nom, Creation.nom, "brief", f"{p['nom']} ({p.get('secteur')}, {p.get('ville') or 'ville inconnue'}) — note {self.note(p)}")
            dossiers.append(d)
        return dossiers

    def valider_reponse(self, d: dict, message: str, intentions: list):
        """Prépare la réponse. Elle part seule si l'utilisateur l'a permis, sinon elle attend sa validation au tableau de bord."""
        r = reglages.lire()
        p = base.prospect(d["prospect_id"])
        corps, statut, alerte = textes.reponse(p, r, intentions, d.get("url") or "")
        brouillon = json.dumps({"html": corps, "statut": statut, "alerte": alerte, "message": message[:900],
                                "intentions": intentions}, ensure_ascii=False)
        if r["reponses_auto"]:
            passer(d, self.nom, Expedition.nom, "reponse_a_envoyer", f"réponse validée ({', '.join(intentions)})", brouillon=brouillon)
            Expedition().envoyer_reponse(d)
        else:
            passer(d, self.nom, self.nom, "reponse_a_valider", f"réponse préparée ({', '.join(intentions)}) : elle attend votre accord",
                   brouillon=brouillon)
        if alerte:
            alerter(p, "vient de répondre (" + ", ".join(intentions) + ")", message, d.get("url"))


class Creation:
    nom = "Création"

    def brief(self, d: dict) -> dict:
        """Ce que la maquette dira de lui, et d'où vient chaque information : rien d'inventé."""
        p = base.prospect(d["prospect_id"])
        b = {k: p.get(k) or "" for k in ("nom", "secteur", "ville", "adresse", "telephone", "website", "description", "couleur", "source")}
        b["demandes_client"] = json.loads(d.get("brief") or "{}").get("demandes_client", [])
        connus = [libelle for k, libelle in (("description", "description"), ("adresse", "adresse"), ("telephone", "téléphone")) if b[k]]
        passer(d, self.nom, Fabrication.nom, "fabrication",
               f"brief prêt : {b['secteur']}, {b['ville'] or 'ville inconnue'} — informations : {', '.join(connus) or 'nom seulement'}",
               brief=json.dumps(b, ensure_ascii=False))
        return b

    def demandes(self, d: dict, message: str):
        b = json.loads(d.get("brief") or "{}")
        b.setdefault("demandes_client", []).append({"quand": base.maintenant(), "texte": message[:600]})
        passer(d, Reception.nom, self.nom, "demandes_notees", "demandes de changement du client ajoutées au brief",
               brief=json.dumps(b, ensure_ascii=False))
        passer(d, self.nom, Prospection.nom, "a_valider", "brief mis à jour : la réponse peut être préparée")


class Fabrication:
    nom = "Fabrication"

    def construire(self, lot: list) -> list:
        r = reglages.lire()
        agence = {"nom": r["nom_agence"], "signature": r["signature"], "telephone": r["telephone"], "prix_creation": r["prix_creation"],
                  "prix_mensuel": r["prix_mensuel"], "lien_paiement": r["lien_paiement"]}
        faits = []
        for d in lot:
            try:
                b = json.loads(d["brief"])
                fiche = {"desc": b.get("description", "")}
                page = page_pour(dict(b, fiche=fiche), agence)
                faits.append((d, publication.publier(b, page, r)))
            except Exception as e:
                passer(d, self.nom, self.nom, "fabrication", f"mise en ligne impossible ({type(e).__name__} {str(e)[:120]}) : nouvel essai au prochain passage")
        prets = []
        essais, attente = ATTENTE_EN_LIGNE
        for d, url in faits:
            etat = "?"
            for i in range(essais):                     # un hébergeur met une à trois minutes à servir une nouvelle page
                etat = publication.lire_page(url)[0]
                if etat == "ok":
                    break
                if i < essais - 1:
                    time.sleep(attente)
            if etat != "ok":
                passer(d, self.nom, self.nom, "fabrication", f"maquette envoyée mais pas encore en ligne ({etat}) : vérifiée au prochain passage", url=url)
                continue
            if not d["essai"]:
                base.set_statut(d["prospect_id"], "equipe", preview_url=url)
            passer(d, self.nom, Expedition.nom, "a_expedier", f"maquette en ligne : {url}", url=url)
            prets.append(d)
        return prets


class Expedition:
    nom = "Expédition"

    def verifier(self, d: dict, p: dict, r: dict) -> str:
        """'' si tout est bon, sinon la raison du refus. Les raisons passagères commencent par « attendre »."""
        etat, page = publication.lire_page(d.get("url") or "")
        if etat != "ok":
            return "la maquette ne s'ouvre pas"
        plat = lambda t: re.sub(r"[^a-z0-9]", "", prospects.plat(t))
        if plat(p["nom"])[:14] not in plat(h.unescape(page)):
            return "le nom de l'entreprise n'apparaît pas sur la maquette"
        if not prospects.adresse_ok(p):
            return "adresse email douteuse"
        if deja_contacte(p["email"], p["id"]):
            return "adresse déjà contactée par une autre fiche"
        if envois_du_jour() >= r["plafond_messages"]:
            return "attendre : plafond de messages du jour atteint"
        if not d["essai"] and not creneau_ouvert(r):
            return "attendre : hors des heures d'envoi"
        return ""

    def envoyer(self, d: dict) -> bool:
        r = reglages.lire()
        essai = bool(d["essai"])
        if not essai and not r["mode_reel"]:
            return False                      # retour en mode essai : plus rien ne part vers un prospect
        p = base.prospect(d["prospect_id"])
        if not essai and p["statut"] != "equipe":
            return False
        refus = self.verifier(d, p, r)
        if refus:
            if refus.startswith("attendre"):
                return False
            retour = Creation.nom if "maquette" in refus else Prospection.nom
            passer(d, self.nom, retour, "refuse_expedition", f"envoi refusé : {refus}")
            if "déjà contactée" in refus and not essai:
                base.set_statut(p["id"], "doublon")
            return False
        objet, texte, corps = textes.proposition(dict(p, preview_url=d["url"]), r)
        vers = r["mail_adresse"] if essai else p["email"]
        if essai:
            objet = f"[ESSAI → {p['email']}] {objet}"
        if not courrier.envoyer(vers, objet, corps, texte=texte, prospect_id=p["id"]):
            passer(d, self.nom, self.nom, "a_expedier", "envoi échoué : nouvel essai au prochain passage")
            return False
        if not essai:
            base.set_statut(p["id"], "equipe_envoyé")
        passer(d, self.nom, Reception.nom, "envoye", f"proposition envoyée à {vers}")
        return True

    def relancer(self, maximum: int = 3) -> int:
        """Prospects qui n'ont pas répondu : un nombre limité de relances, espacées."""
        r = reglages.lire()
        if not r["mode_reel"] or not creneau_ouvert(r) or r["relances_max"] < 1:
            return 0
        limite = (datetime.now() - timedelta(days=r["relances_ecart_jours"])).isoformat(timespec="seconds")
        dossiers = base.requete(
            "SELECT d.* FROM equipe_dossiers d JOIN prospects p ON p.id=d.prospect_id WHERE d.essai=0 AND p.statut='equipe_envoyé' "
            "AND d.etape='envoye' AND d.relances < ? AND COALESCE(d.derniere_relance, d.maj) <= ? ORDER BY d.relances, d.id",
            (r["relances_max"], limite))
        faites = 0
        for d in dossiers:
            if faites >= maximum or envois_du_jour() >= r["plafond_messages"]:
                break
            p = base.prospect(d["prospect_id"])
            if publication.lire_page(d.get("url") or "")[0] != "ok":
                passer(d, self.nom, Fabrication.nom, d["etape"], "relance retenue : la maquette ne s'ouvre plus", derniere_relance=base.maintenant())
                continue
            n = d["relances"] + 1
            objet, texte, corps = textes.relance(p, r, n, r["relances_max"], d["url"])
            if faites:
                time.sleep(random.randint(*PAUSE_ENVOIS))
            if courrier.envoyer(p["email"], objet, corps, texte=texte, prospect_id=p["id"]):
                passer(d, self.nom, Reception.nom, d["etape"], f"relance {n}/{r['relances_max']} envoyée", relances=n,
                       derniere_relance=base.maintenant())
                faites += 1
        return faites

    def envoyer_reponse(self, d: dict) -> bool:
        r = reglages.lire()
        p = base.prospect(d["prospect_id"])
        b = json.loads(d.get("brouillon") or "{}")
        if not b or (not d["essai"] and not r["mode_reel"]):
            return False
        corps = b["html"]
        if len(re.sub(r"<[^>]+>", "", corps).strip()) < 40:
            passer(d, self.nom, Prospection.nom, "a_reprendre", "réponse refusée : trop courte")
            return False
        dernier = next((m for m in reversed(base.conversation(p["id"])) if m["sujet"]), {})
        sujet = re.sub(r"^(\[ESSAI[^\]]*\]\s*|re\s*:\s*)+", "", dernier.get("sujet") or f"Une maquette de site internet pour {p['nom']}", flags=re.I)
        objet, vers = "Re: " + sujet, p["email"]
        if d["essai"]:
            objet, vers = f"[ESSAI → {p['email']}] {objet}", r["mail_adresse"]
        if not courrier.envoyer(vers, objet, corps, prospect_id=p["id"]):
            passer(d, self.nom, Prospection.nom, "reponse_a_valider", "envoi de la réponse échoué : à renvoyer depuis le tableau de bord")
            return False
        if not d["essai"]:
            base.set_statut(p["id"], b["statut"])
        passer(d, self.nom, Reception.nom, "reponse_envoyee", f"réponse envoyée à {vers}", brouillon=None)
        return True


class Reception:
    nom = "Réception"

    def lire(self) -> int:
        suivis = {x["email"].strip().lower(): x for x in base.requete(
            "SELECT p.email, p.id, d.id AS dossier_id FROM prospects p JOIN equipe_dossiers d ON d.prospect_id=p.id "
            "WHERE d.essai=0 AND p.statut IN ('equipe_envoyé','equipe_discussion','vendu')")}
        if not suivis:
            return 0
        n = 0
        for em in courrier.lire_nouveaux(list(suivis)):
            if em["retour_erreur"]:
                for adresse, x in suivis.items():
                    if adresse in em["corps"].lower():
                        base.set_statut(x["id"], "adresse_invalide")
                        passer(base.dossier(x["dossier_id"]), self.nom, Prospection.nom, "adresse_invalide", "retour d'erreur : l'adresse n'existe pas")
            elif em["expediteur"] in suivis:
                self.traiter(base.dossier(suivis[em["expediteur"]]["dossier_id"]), em)
                n += 1
            courrier.marquer_traite(em["ident"])
        return n

    def traiter(self, d: dict, em: dict):
        essai = bool(d["essai"])
        p = base.prospect(d["prospect_id"])
        message = courrier.texte_nouveau(em["corps"]) or em["corps"]
        base.ajouter_message(p["id"], "in", em["sujet"], message)
        if em.get("automatique"):
            passer(d, self.nom, self.nom, d["etape"], "réponse automatique (absence) : ignorée")
        elif courrier.demande_arret(em["corps"]) or (em.get("sujet") or "").strip().lower() in ("stop", "unsubscribe"):
            if not essai:
                base.set_statut(p["id"], "desinscrit")
            passer(d, self.nom, Prospection.nom, "desinscrit", "le client demande à ne plus être contacté : plus aucun message", brouillon=None)
        elif p["statut"] == "vendu" or courrier.annonce_paiement(em["corps"]):
            if not essai:
                base.set_statut(p["id"], "vendu")
            passer(d, self.nom, Prospection.nom, "paiement_annonce", "le client parle de paiement : vérifiez-le et reprenez la main")
            alerter(p, "dit avoir payé ou commandé (à vérifier vous-même)", message, d.get("url"))
        elif not essai and courrier.utilisateur_a_repondu(em["expediteur"], em.get("date")):
            passer(d, self.nom, Prospection.nom, "vous_avez_repondu", "vous avez déjà répondu vous-même : pas de réponse préparée")
        elif sum(m["direction"] == "out" for m in base.conversation(p["id"])) >= MAX_SORTANTS:
            passer(d, self.nom, Prospection.nom, "a_reprendre", "conversation longue : à reprendre au téléphone")
            alerter(p, "conversation longue, à reprendre au téléphone", message, d.get("url"))
        else:
            intentions = textes.reconnaitre(message)
            vers = Creation.nom if "modifs" in intentions else Prospection.nom
            passer(d, self.nom, vers, "analyse", f"réponse reçue et analysée : {', '.join(intentions)}")
            if "modifs" in intentions:
                Creation().demandes(d, message)
            Prospection().valider_reponse(d, message, intentions)


# ─── Le chef d'équipe ─────────────────────────────────────────────────────────

class Chef:
    """Fait tourner les passages en tâche de fond, tant que l'application est ouverte."""

    def __init__(self):
        self.verrou = threading.Lock()
        self.reveil = threading.Event()
        self.dernier = ""
        self.erreur = ""
        self.occupe = False

    def passage(self, force: bool = False):
        r = reglages.lire()
        if not (r["equipe_active"] or force) or reglages.manques(r):
            return
        with self.verrou:
            self.occupe, self.erreur = True, ""
            try:
                for nom, etape in (("Réception", lambda: Reception().lire()), ("Prospection", self.nouveaux),
                                   ("Dossiers en attente", self.en_attente), ("Relances", lambda: Expedition().relancer())):
                    try:
                        etape()
                    except Exception as e:
                        self.erreur = f"{nom} : {type(e).__name__} {str(e)[:200]}"
                        traceback.print_exc()
            finally:
                self.occupe, self.dernier = False, base.maintenant()

    def nouveaux(self):
        r = reglages.lire()
        essai = not r["mode_reel"]
        if not essai and not creneau_ouvert(r):
            return
        faits = base.un("SELECT COUNT(*) n FROM equipe_dossiers WHERE jour=? AND essai=?", (base.maintenant()[:10], int(essai)))["n"]
        reste = (min(r["par_jour"], ESSAIS_PAR_JOUR) if essai else r["par_jour"]) - faits
        if reste <= 0:
            return
        lot = Prospection().choisir(reste, essai)
        for d in lot:
            Creation().brief(d)
        for i, d in enumerate(Fabrication().construire(lot)):
            if i:
                time.sleep(random.randint(*PAUSE_ENVOIS))
            Expedition().envoyer(d)

    def en_attente(self):
        """Dossiers restés en route : maquette pas encore en ligne, envoi reporté."""
        reel = reglages.lire()["mode_reel"]
        filtre = "" if reel else " AND essai=1"
        prets = base.requete("SELECT * FROM equipe_dossiers WHERE etape='a_expedier'" + filtre)
        bloques = base.requete("SELECT * FROM equipe_dossiers WHERE etape='fabrication' AND brief IS NOT NULL" + filtre)
        if bloques:
            prets += Fabrication().construire(bloques)
        for i, d in enumerate(prets):
            if i:
                time.sleep(random.randint(*PAUSE_ENVOIS))
            Expedition().envoyer(d)

    def boucle(self):
        while True:
            try:
                self.passage()
            except Exception:
                traceback.print_exc()
            self.reveil.wait(reglages.lire()["pause_minutes"] * 60)
            self.reveil.clear()


def simuler_reponse(did: int, message: str):
    """Mode essai : joue la réponse d'un client pour voir toute la chaîne, sans écrire à personne d'autre que vous."""
    d = base.dossier(did)
    if not d or not d["essai"]:
        raise ValueError("la simulation n'est possible que sur un dossier d'essai")
    p = base.prospect(d["prospect_id"])
    Reception().traiter(d, {"expediteur": p["email"], "sujet": f"Re: Une maquette de site internet pour {p['nom']}",
                            "corps": message, "date": None, "automatique": False})
