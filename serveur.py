"""Web Rénov Équipe : tableau de bord local (http://localhost:8766) + travail automatique de l'équipe."""
import json, mimetypes, os, sys, threading, webbrowser, urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from equipe.base import DATA, DOSSIERS, RACINE, db, lire_json, internet_ok, dans_les_horaires, config, journal, reprendre_deja_contactes
from equipe import bureau, chef, clipia, compta, expediteur, ia, messagerie, aws, postes, outils, pilote, projets, reglages, studio, prospection, pont

PORT = int(os.environ.get("WEBRENOV_PORT", "8766"))
try:     # la version du code chargée en mémoire : le lanceur la compare avec celle du disque
    CODE = int(max(f.stat().st_mtime for d in (Path(__file__).resolve().parent, Path(__file__).resolve().parent / "equipe") for f in d.glob("*.py") if f.name != "lanceur.py"))
except (OSError, ValueError):
    CODE = 0
_veille = {}

def en_cache(cle, secondes, fonction):
    """Internet et IA locale ne sont testés que de temps en temps : l'écran se rafraîchit toutes les cinq secondes."""
    import time
    t, v = _veille.get(cle, (0, None))
    if time.time() - t > secondes:
        v = fonction(); _veille[cle] = (time.time(), v)
    return v

def etat():
    A = chef.charger(); con = db(); missions = projets.missions(); attente = chef.en_attente(con)
    for k, a in A.items():
        a["etat"] = chef.etat_de(k, con)
        a["taches"] = [dict(r) for r in con.execute("SELECT id,quand,action,detail,url FROM taches WHERE agent=? ORDER BY id DESC LIMIT 60", (k,))]
        a["a_faire"] = [m for m in missions if m["agent"] == k and m["etat"] == "a_faire"]
        a["dossiers_en_attente"] = attente.get(k, [])
        a["nb_faites"] = con.execute("SELECT COUNT(*) FROM taches WHERE agent=? AND action NOT IN ('attente','erreur','mission_recue','cycle','arret','reglage','')", (k,)).fetchone()[0]
        a["messages"] = [dict(r) for r in con.execute("SELECT de,texte,quand FROM messages WHERE agent=? ORDER BY id DESC LIMIT 30", (k,))][::-1]
    pros = []
    for r in con.execute("SELECT * FROM prospects ORDER BY COALESCE(envoye_le, cree_le) DESC LIMIT 500").fetchall():
        p = dict(r); p["defauts"] = lire_json(p["defauts"], []); p["infos"] = lire_json(p["infos"], {})
        p["reponses"] = [dict(x) for x in con.execute("SELECT * FROM reponses WHERE url=? ORDER BY id", (p["url"],))]
        p["historique"] = [dict(x) for x in con.execute("SELECT agent,quand,detail FROM taches WHERE url=? ORDER BY id", (p["url"],))]
        pros.append(p)
    q = lambda s, *a: con.execute(s, a).fetchone()[0]
    resultat = {"agents": A, "prospects": pros, "relances": chef.a_relancer(con), "missions": missions,
            "projets": projets.projets(), "secteurs": projets.catalogue(), "creations": studio.liste(),
            "logiciels": {k: v[0] for k, v in studio.LOGICIELS.items()},
            "clipia": [dict(r) for r in con.execute("SELECT de,texte,quand FROM messages WHERE agent='clipia' ORDER BY id DESC LIMIT 20")][::-1],
            "arrete": chef.arrete(), "occupe": chef.VERROU.locked(),
            "taches": [dict(r) for r in con.execute("SELECT id,agent,quand,action,detail,url FROM taches ORDER BY id DESC LIMIT 300")],
            "compteurs": {"envoyes": q("SELECT COUNT(*) FROM prospects WHERE envoye_le IS NOT NULL"),
                          "aujourdhui": expediteur.envoyes_aujourdhui(con),
                          "reponses": q("SELECT COUNT(*) FROM prospects WHERE reponse=1"),
                          "interesses": q("SELECT COUNT(DISTINCT url) FROM reponses WHERE type='interesse'"),
                          "stop": q("SELECT COUNT(*) FROM prospects WHERE stop=1"),
                          "rebonds": q("SELECT COUNT(*) FROM prospects WHERE rebond=1"),
                          "prets": q("SELECT COUNT(*) FROM prospects WHERE etat='pret'"),
                          "ecartes": q("SELECT COUNT(*) FROM prospects WHERE etat='rejete'")},
            "systeme": {"internet": en_cache("net", 30, internet_ok), "horaires": dans_les_horaires(),
                        "ia": en_cache("ia", 60, lambda: bool(ia.disponible())),
                        "gmail": bool(config().get("gmail", "mot_de_passe_application", fallback="").strip())}}
    con.close()
    resultat.update(bureau.etat())
    resultat["manques"] = reglages.manques()
    return resultat

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def envoyer(self, code, corps, typ="application/json; charset=utf-8", entetes=()):
        b = corps if isinstance(corps, bytes) else json.dumps(corps, ensure_ascii=False, default=str).encode()
        self.send_response(code); self.send_header("Content-Type", typ); self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store"); self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in entetes:
            self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def hote_ok(self):
        """Seul ce PC, sous son propre nom : un site web ne peut pas se faire passer pour le tableau de bord."""
        return self.headers.get("Host", "") in (f"localhost:{self.server.server_port}", f"127.0.0.1:{self.server.server_port}")

    def do_GET(self):
        if not self.hote_ok():
            return self.envoyer(403, {"erreur": "refusé"})
        u = urllib.parse.urlparse(self.path); arg = urllib.parse.parse_qs(u.query).get("p", [""])[0]
        if u.path.startswith("/pont/"):
            return self.pont("GET", u.path[6:], {})
        if u.path in ("/", "/classique", "/gestion", "/reglages", "/prospection"):
            page = {"/": "bureau.html", "/classique": "tableau.html", "/gestion": "gestion.html", "/reglages": "reglages.html",
                    "/prospection": "prospection.html"}[u.path]
            return self.envoyer(200, (RACINE / page).read_bytes(), "text/html; charset=utf-8", [("X-Frame-Options", "DENY")])
        if u.path == "/api/ping":
            return self.envoyer(200, {"application": "webrenov-equipe-8", "code": CODE})
        if u.path == "/api/etat":
            return self.envoyer(200, etat())
        if u.path == "/api/reglages":
            return self.envoyer(200, reglages.vue())
        if u.path == "/api/outils":
            return self.envoyer(200, outils.vue())
        if u.path == "/api/prospection":
            return self.envoyer(200, {"maquettes": prospection.liste(), "resume": prospection.resume()})
        if u.path == "/prospection/mail":
            slug = urllib.parse.parse_qs(u.query).get("slug", [""])[0]
            try:
                sujet, html, _ = prospection.composer(slug)
            except ValueError:
                return self.envoyer(404, {"erreur": "maquette introuvable"})
            return self.envoyer(200, html.encode(), "text/html; charset=utf-8",
                                [("Content-Security-Policy", "sandbox allow-popups allow-popups-to-escape-sandbox; default-src 'none'; img-src https: data:; style-src 'unsafe-inline'")])
        if u.path == "/api/pont":
            return self.envoyer(200, pont.vue())
        if u.path == "/api/postes":
            return self.envoyer(200, postes.vue())
        if u.path == "/logo-dashboard.png":
            return self.envoyer(200, (RACINE / "logo-dashboard.png").read_bytes(), "image/png")
        if u.path == "/api/aws":
            return self.envoyer(200, aws.vue())
        if u.path == "/api/aws/activite":
            try:
                return self.envoyer(200, aws.activite())
            except Exception as e:
                return self.envoyer(502, {"erreur": str(e)[:200]})
        if u.path == "/api/messagerie":
            return self.envoyer(200, messagerie.vue())
        if u.path in ("/logo.png", "/favicon.ico"):
            f = RACINE / ("logo.png" if u.path == "/logo.png" else "icone.ico")
            return self.envoyer(200, f.read_bytes(), "image/png" if u.path == "/logo.png" else "image/x-icon")
        if u.path == "/api/ia":
            return self.envoyer(200, ia.vue())
        if u.path == "/api/gestion":
            return self.envoyer(200, compta.tout())
        if u.path == "/document":
            numero = urllib.parse.parse_qs(u.query).get("id", [""])[0]
            try:
                return self.envoyer(200, compta.page_document(int(numero)).encode(), "text/html; charset=utf-8",
                                    [("Content-Security-Policy", "sandbox allow-modals; default-src 'none'; style-src 'unsafe-inline'")])
            except ValueError:
                return self.envoyer(404, {"erreur": "document introuvable"})
        if u.path == "/export":
            quoi = urllib.parse.parse_qs(u.query).get("quoi", [""])[0]
            try:
                if quoi == "projets":
                    corps, nom, typ = json.dumps({"projets": projets.projets(), "missions": projets.missions(), "documents": compta.documents()},
                                                 ensure_ascii=False, indent=1).encode(), "projets.json", "application/json"
                else:
                    corps, nom, typ = compta.export_csv(quoi).encode(), quoi + ".csv", "text/csv; charset=utf-8"
            except ValueError as e:
                return self.envoyer(404, {"erreur": str(e)})
            return self.envoyer(200, corps, typ, [("Content-Disposition", f'attachment; filename="{nom}"')])
        if u.path in ("/fichier", "/creation"):
            if u.path == "/creation":
                f, racine = (studio.CREATIONS / Path(arg).name).resolve(), studio.CREATIONS.resolve()
            else:
                f, racine = (DOSSIERS / Path(arg).parent.name / Path(arg).name).resolve(), DOSSIERS.resolve()
            if racine in f.parents and f.is_file():
                typ = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
                # les pages créées à partir du contenu d'autres sites sont isolées du tableau de bord ;
                # les logiciels du studio (écrits par nous) gardent leur enregistrement local
                isole = typ == "text/html" and not (u.path == "/creation" and f.name.startswith("logiciel-"))
                # les logiciels du studio gardent leur enregistrement local mais ne peuvent ni appeler le tableau de bord ni ouvrir de fenêtre
                regle = ("sandbox allow-scripts allow-popups" if isole else
                         "sandbox allow-scripts allow-same-origin allow-modals allow-downloads allow-forms; connect-src 'none'; frame-src 'none'; form-action 'none'")
                return self.envoyer(200, f.read_bytes(), typ, [("Content-Security-Policy", regle)] if typ == "text/html" else [])
            return self.envoyer(404, {"erreur": "fichier introuvable"})
        self.envoyer(404, {"erreur": "inconnu"})

    def cors(self):
        o = self.headers.get("Origin", "")
        return [("Access-Control-Allow-Origin", o), ("Vary", "Origin")] if pont.origine_ok(o) else []

    def do_OPTIONS(self):
        """Pré-vérification du navigateur pour le pont : seules les origines connues reçoivent l'autorisation."""
        o = self.headers.get("Origin", "")
        if not self.hote_ok() or not self.path.startswith("/pont/") or not pont.origine_ok(o):
            return self.envoyer(403, {"erreur": "refusé"})
        self.envoyer(204, b"", "text/plain", self.cors() + [("Access-Control-Allow-Methods", "GET, POST"),
                     ("Access-Control-Allow-Headers", "Authorization, Content-Type"), ("Access-Control-Allow-Private-Network", "true"),
                     ("Access-Control-Max-Age", "600")])

    def pont(self, methode, quoi, d):
        """Le pont : jeton obligatoire. Lecture de l'état, message à un agent, nouveau projet, nouvel agent."""
        c = self.cors()
        if self.headers.get("Origin") and not c:
            return self.envoyer(403, {"erreur": "origine refusée"})
        if not pont.jeton_ok(self.headers.get("Authorization", "")):
            return self.envoyer(401, {"erreur": "jeton de liaison absent ou faux (WebRénov Équipe → Réglages → Relier les applications)"}, entetes=c)
        try:
            A = chef.charger()
            if methode == "GET" and quoi == "etat":
                return self.envoyer(200, {"application": "webrenov-equipe", "version": (RACINE / "VERSION").read_text().strip() if (RACINE / "VERSION").exists() else "",
                    "arrete": chef.arrete(),
                    "agents": [{"id": k, "nom": a["nom"], "role": a["role"], "couleur": a.get("couleur", "")} for k, a in A.items()],
                    "projets": [{"id": p["id"], "nom": p["nom"], "secteur": p["secteur"], "etat": p["etat"]} for p in projets.projets()][:300],
                    "prospection": prospection.resume()}, entetes=c)
            if methode == "GET" and quoi == "prospection":
                return self.envoyer(200, [{k: m[k] for k in ("slug", "nom", "groupe", "etat", "note", "maquette", "image", "site")} for m in prospection.liste()], entetes=c)
            if methode == "GET" and quoi.startswith("messages/"):
                k = quoi.split("/", 1)[1]
                if k != "clipia" and k not in A:
                    raise ValueError("agent inconnu")
                return self.envoyer(200, bureau._lire("SELECT de,texte,quand FROM messages WHERE agent=? ORDER BY id DESC LIMIT 30", (k,))[::-1], entetes=c)
            if methode == "POST" and quoi == "ordre":
                texte, k = str(d.get("texte", "")).strip()[:2000], str(d.get("agent") or "margaux")
                if not texte:
                    raise ValueError("message vide")
                if pilote.est_un_ordre(texte) or pilote.demande_de_controle(texte):
                    raise ValueError("les ordres qui touchent au PC se donnent dans le tableau de bord, pas par le pont")
                bureau.dire(k, texte)
                journal("margaux", f"Message reçu par le pont pour {A.get(k, {}).get('nom', k)} : {texte[:80]}", action="pont")
                return self.envoyer(200, {"ok": True, "agent": k}, entetes=c)
            if methode == "POST" and quoi == "projet":
                n = projets.creer_projet(d["nom"], d.get("secteur"), tuple(chef.AGENTS), d.get("client"), d.get("notes", ""),
                                         d.get("budget", ""), d.get("avec_agents") is True)
                return self.envoyer(200, {"id": n}, entetes=c)
            if methode == "POST" and quoi == "agent":
                return self.envoyer(200, {"id": projets.creer_agent(d["nom"], d["role"], d.get("mission", ""), d.get("couleur", ""),
                                          d.get("visage", 0), reserves=tuple(chef.AGENTS))}, entetes=c)
            if methode == "POST" and quoi == "prospection/importer":
                return self.envoyer(200, prospection.importer(str(d.get("campagne") or "flize")), entetes=c)
            return self.envoyer(404, {"erreur": "inconnu"}, entetes=c)
        except (ValueError, KeyError, TypeError) as e:
            return self.envoyer(400, {"erreur": str(e)[:300]}, entetes=c)

    def do_POST(self):
        if self.hote_ok() and self.path.startswith("/pont/"):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 <= n <= 100_000:
                    return self.envoyer(413, {"erreur": "demande trop grosse"}, entetes=self.cors())
                d = json.loads(self.rfile.read(n) or b"{}")
                if not isinstance(d, dict):
                    raise ValueError
            except ValueError:
                return self.envoyer(400, {"erreur": "JSON attendu"}, entetes=self.cors())
            return self.pont("POST", self.path[6:], d)
        if not self.hote_ok() or self.headers.get("X-WR") != "1":
            return self.envoyer(403, {"erreur": "refusé"})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if not 0 <= n <= (4_000_000 if self.path == "/api/compta/importer" else 100_000):
                return self.envoyer(413, {"erreur": "demande trop grosse"})
            d = json.loads(self.rfile.read(n) or b"{}")
            self.envoyer(200, self.action(self.path.strip("/").split("/")[1:], d))
        except (ValueError, KeyError, TypeError) as e:
            self.envoyer(400, {"erreur": str(e)[:300]})
        except Exception as e:
            journal("margaux", f"Erreur du tableau de bord : {type(e).__name__} {e}", action="erreur")
            self.envoyer(500, {"erreur": f"{type(e).__name__} : {str(e)[:200]}"})

    def compta(self, quoi, d):
        if quoi == "entreprise":
            compta.enregistrer_entreprise(d)
        elif quoi == "projet":
            return {"id": projets.creer_projet(d["nom"], d.get("secteur"), tuple(chef.AGENTS), d.get("client"), d.get("notes", ""),
                                               d.get("budget", ""), d.get("avec_agents") is True)}
        elif quoi == "projet-modifier":
            projets.modifier_projet(int(d["id"]), d)
        elif quoi == "document":
            return {"id": compta.creer_document(d["type"], d.get("client"), d.get("lignes"), int(d.get("projet") or 0), d.get("avec_entreprise"), d.get("notes", ""))}
        elif quoi == "document-action":
            return {"id": compta.action_document(int(d["id"]), d["action"])}
        elif quoi == "paiement":
            compta.paiement_manuel(d)
        elif quoi == "lier":
            compta.lier(int(d["paiement"]), int(d.get("document") or 0))
        elif quoi == "importer":
            return compta.importer(str(d.get("csv", "")), str(d.get("source") or "import")[:40])
        elif quoi == "connecter":
            compta.connecter(d["plateforme"], d)
        elif quoi == "deconnecter":
            compta.deconnecter(d["plateforme"])
        elif quoi == "synchroniser":
            return compta.synchroniser()
        else:
            raise ValueError("action inconnue")
        return {"ok": True}

    def action(self, parts, d):
        nom = parts[0] if parts else ""
        objectif_aws = aws.ordre(str(d.get("texte", ""))) if isinstance(d, dict) else None
        if objectif_aws and (nom == "clipia" or (nom == "agent" and len(parts) == 3 and parts[2] == "message") or (nom == "groupe" and len(parts) == 3)):
            # message écrit par le propriétaire : seule source possible d'une mission AWS
            try:
                rep = aws.confier(objectif_aws)["message"]
            except ValueError as e:
                rep = str(e)
            if nom == "clipia":
                return {"reponse": rep}
            fil = parts[1] if nom == "agent" else f"groupe:{int(parts[1])}"
            bureau.poster(fil, "moi", d["texte"]); bureau.poster(fil, "atlas" if nom == "groupe" else "agent", rep)
            return {"ok": True}
        if nom == "clipia":
            if bureau.message_au_pilote(d["texte"], "clipia"):
                return {"reponse": "Je transmets à Atlas, le seul qui touche au PC."}
            return {"reponse": clipia.repondre("clipia", d["texte"])}
        if nom == "agent" and len(parts) == 3:
            k = parts[1]; A = chef.charger()
            if k == "clipia" and parts[2] == "message":
                if not bureau.message_au_pilote(d["texte"], "clipia"):
                    bureau.dire(k, d["texte"])
                return {"ok": True}
            if k not in A:
                raise ValueError("agent inconnu")
            if parts[2] == "config":
                A[k]["nom"] = (d.get("nom") or A[k]["nom"])[:30]; A[k]["couleur"] = d.get("couleur") or A[k]["couleur"]
                for cle, v in (d.get("reglages") or {}).items():
                    if cle in A[k]["reglages"]:
                        A[k]["reglages"][cle] = bool(v) if isinstance(A[k]["reglages"][cle], bool) else type(A[k]["reglages"][cle])(v)
                chef.sauver(A); return {"ok": True}
            if parts[2] == "message":
                # seul chemin direct vers le PC : ce que le propriétaire écrit ou dit ; seul Atlas exécute
                if not bureau.message_au_pilote(d["texte"], k):
                    bureau.dire(k, d["texte"])
                return {"ok": True}
        if nom == "reglages" and len(parts) == 2:
            if parts[1] == "enregistrer":
                reglages.enregistrer(d); _veille.clear(); return {"ok": True}
            if parts[1] == "tester":
                return reglages.tester()
            if parts[1] == "oublier":
                reglages.oublier_gmail(); return {"ok": True}
            raise ValueError("action inconnue")
        if nom == "prospection" and len(parts) == 2:
            q = parts[1]
            if q == "importer":
                return prospection.importer(str(d.get("campagne") or "flize"))
            if q == "auditer":
                return prospection.auditer(str(d["slug"]))
            if q == "auditer-tout":
                return prospection.auditer_tout(d.get("campagne"))
            if q == "modifier":
                return prospection.modifier(str(d["slug"]), d)
            if q == "preparer":
                return prospection.preparer(str(d["slug"]))
            if q == "envoyer":                     # clic du propriétaire + confirmation dans la page
                return prospection.envoyer(str(d["slug"]), d.get("confirme") is True)
            raise ValueError("action inconnue")
        if nom == "pont" and len(parts) == 2:
            if parts[1] == "creer":
                return {"jeton": pont.creer_jeton()}
            if parts[1] == "couper":
                pont.couper(); return {"ok": True}
            raise ValueError("action inconnue")
        if nom == "poste":
            postes.definir(d.get("agent"), d.get("adresse")); return {"ok": True}
        if nom == "aws" and len(parts) == 2:
            if parts[1] == "enregistrer":
                aws.enregistrer(d); return {"ok": True}
            if parts[1] == "tester":
                return aws.tester()
            if parts[1] == "oublier":
                aws.oublier(); return {"ok": True}
            if parts[1] == "confier":           # clic du propriétaire
                return aws.confier(d.get("objectif"))
            raise ValueError("action inconnue")
        if nom == "messagerie" and len(parts) == 2:
            if parts[1] == "enregistrer":
                messagerie.enregistrer(d); return {"ok": True}
            if parts[1] == "tester":
                return messagerie.tester()
            if parts[1] == "oublier":
                messagerie.oublier(); return {"ok": True}
            raise ValueError("action inconnue")
        if nom == "ia" and len(parts) == 2:
            if parts[1] == "choisir":
                reglages.choisir_modele(d); _veille.clear(); return {"ok": True}
            if parts[1] == "telecharger":
                ia.telecharger(str(d.get("modele", ""))); return {"ok": True}
            if parts[1] == "tester":
                return ia.tester()
            raise ValueError("action inconnue")
        if nom == "outils" and len(parts) == 2 and parts[1] == "installer":
            return outils.installer(str(d.get("id", "")))
        if nom == "quitter":
            threading.Thread(target=lambda: (__import__("time").sleep(0.4), self.server.shutdown()), daemon=True).start(); return {"ok": True}
        if nom == "compta" and len(parts) == 2:
            return self.compta(parts[1], d)
        if nom == "groupe":
            if len(parts) == 3:
                texte = str(d["texte"]).replace("@tous", "").strip()
                if pilote.est_un_ordre(texte):
                    bureau.poster(f"groupe:{int(parts[1])}", "moi", d["texte"])
                    bureau.poster(f"groupe:{int(parts[1])}", "atlas", "C'est pour moi : je suis le seul à toucher au PC. Je réponds dans ma conversation.")
                    bureau.message_au_pilote(texte)
                else:
                    bureau.dire_au_groupe(int(parts[1]), d["texte"])
                return {"ok": True}
            return {"id": bureau.creer_groupe(d.get("nom", ""), d["membres"])}
        if nom == "routine":
            if len(parts) == 3:
                bureau.action_routine(int(parts[1]), parts[2]); return {"ok": True}
            return {"id": bureau.creer_routine(d["agent"], d["ordre"], int(d.get("minutes") or 0), d.get("heure", ""))}
        if nom == "accord":
            bureau.decider(int(d["id"]), d.get("oui") is True); return {"ok": True}
        if nom == "cycle":
            if chef.arrete():
                raise ValueError("tout est arrêté : cliquez d'abord sur « Reprendre »")
            threading.Thread(target=chef.cycle, kwargs={"force": True}, daemon=True).start(); return {"ok": True}
        if nom in ("arreter", "reprendre"):
            chef.arreter(nom == "arreter"); return {"ok": True}
        if nom == "relancer":
            ok, msg = expediteur.relancer(d.get("url", "")); return {"ok": ok, "message": msg}
        if nom == "ajouter":
            u = d.get("url", "").strip()
            if not u.startswith(("http://", "https://")) or any(c.isspace() for c in u):
                raise ValueError("adresse complète attendue (https://…)")
            with open(DATA / "a_traiter.txt", "a", encoding="utf-8") as f:
                f.write(u + "\n")
            return {"ok": True}
        if nom == "projet":
            return {"id": projets.creer_projet(d["nom"], d.get("secteur"), tuple(chef.AGENTS))}
        if nom == "projet-agent":
            if d["agent"] not in chef.charger():
                raise ValueError("agent inconnu")
            projets.ajouter_au_projet(int(d["projet"]), d["agent"]); return {"ok": True}
        if nom == "nouvel-agent":
            return {"id": projets.creer_agent(d["nom"], d["role"], d.get("mission", ""), d.get("couleur", ""), d.get("visage", 0),
                                              reserves=tuple(chef.AGENTS))}
        if nom == "mission":
            if d["agent"] not in chef.charger():
                raise ValueError("agent inconnu")
            return {"id": projets.creer_mission(d["agent"], d["texte"])}
        if nom == "mission-faite":
            projets.finir_mission(int(d["id"]), "coché par toi"); return {"ok": True}
        if nom == "mission-retirer":
            projets.supprimer_mission(int(d["id"])); return {"ok": True}
        if nom == "executer":
            chef.executer_missions(chef.charger()); return {"ok": True}
        if nom == "studio":
            return {"fichiers": studio.creer(d["genre"], d["nom"], d.get("type", "artisan"),
                    **{k: d.get(k, "") for k in ("accroche", "texte", "telephone", "ville")})}
        raise ValueError("action inconnue")

def preparer(port=PORT, boucles=False):
    """Crée les tables, reprend les adresses à ne pas recontacter, lance le travail de fond et renvoie le serveur."""
    projets.base_projets().close(); bureau.base().close(); compta.base().close(); prospection.base().close()
    print(f"Adresses déjà contactées reprises : {reprendre_deja_contactes()}")
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    if boucles and os.environ.get("WEBRENOV_SANS_BOUCLE") != "1":
        threading.Thread(target=chef.boucle, daemon=True).start()
        threading.Thread(target=bureau.boucle_routines, daemon=True).start()
    return srv

def main():
    srv = preparer(PORT, boucles=True)
    print(f"Web Rénov Équipe : http://localhost:{PORT}")
    if os.environ.get("WEBRENOV_SANS_NAVIGATEUR") != "1":
        threading.Timer(1.2, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    srv.serve_forever()

if __name__ == "__main__":
    if sys.stdout is None:                       # lancé sans console : les messages vont dans un fichier
        sys.stdout = sys.stderr = open(DATA / "serveur.log", "a", encoding="utf-8", buffering=1)
    main()
