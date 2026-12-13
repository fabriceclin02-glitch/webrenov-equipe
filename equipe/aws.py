"""Les agents Clipia installés sur un serveur AWS (guide « Faire tourner Clipia sur AWS » du dépôt clipia).

WebRénov Équipe leur confie des missions : ils travaillent seuls sur leur machine (navigateur sans écran, fichiers, outils)
et rendent compte. L'adresse https://….sslip.io et le code d'accès sont saisis par le propriétaire ; le code est gardé
au coffre et n'est jamais réaffiché. Une mission ne part QUE d'un message ou d'un clic du propriétaire."""
import datetime as dt, json, re, threading
import requests
from . import coffre
from .base import DATA, journal

_verrou = threading.Lock()
MAX_MISSIONS = 20


def _fichier():
    return DATA / "aws_missions.json"


def _missions():
    try:
        return json.loads(_fichier().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _sauver(m):
    _fichier().write_text(json.dumps(m[:MAX_MISSIONS], ensure_ascii=False, indent=1), encoding="utf-8")


def _connexion():
    c = coffre.lire().get("aws") or {}
    if not c.get("adresse") or not c.get("code"):
        raise ValueError("reliez d'abord vos agents AWS dans « Réglages → Agents sur AWS »")
    return c["adresse"], {"Authorization": "Bearer " + c["code"]}


def vue():
    c = coffre.lire().get("aws") or {}
    return {"relie": bool(c.get("code")), "adresse": c.get("adresse", ""), "missions": _missions()}


def enregistrer(d):
    adresse = str(d.get("adresse") or "").strip().rstrip("/")[:300]
    adresse = re.sub(r"/(agents)?$", "", adresse)
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(:\d+)?", adresse):
        raise ValueError("adresse attendue : https://….sslip.io (celle du journal système AWS)")
    code = re.sub(r"\s", "", str(d.get("code") or ""))
    ancien = coffre.lire().get("aws") or {}
    if not code and ancien.get("adresse") != adresse:
        raise ValueError("collez le code d'accès affiché dans le journal système AWS")
    if code and not re.fullmatch(r"\d{6,32}", code):
        raise ValueError("le code d'accès ne contient que des chiffres (16 en général)")
    coffre.garder("aws", {"adresse": adresse, "code": code or ancien.get("code", "")})


def oublier():
    coffre.oublier("aws")


def activite(http=requests):
    adresse, h = _connexion()
    r = http.get(adresse + "/api/agents/activite", headers=h, timeout=20)
    if r.status_code == 401:
        raise ValueError("le serveur AWS refuse le code d'accès")
    r.raise_for_status()
    return r.json()


def tester(http=requests):
    try:
        a = activite(http)
    except ValueError as e:
        return {"ok": False, "message": str(e)}
    except requests.RequestException as e:
        return {"ok": False, "message": f"le serveur AWS ne répond pas ({type(e).__name__}) : l'instance est-elle démarrée ? L'adresse change à chaque redémarrage."}
    n = len(a.get("agents") or []) if isinstance(a, dict) else 0
    return {"ok": True, "message": f"Agents AWS reliés : {n} agent(s) visibles sur le serveur. Aucune mission n'a été lancée."}


def confier(objectif, http=requests, attendre=False):
    """Envoie une mission aux agents AWS (mode autonome de Clipia) et suit son déroulement en arrière-plan."""
    objectif = str(objectif or "").strip()[:2000]
    if len(objectif) < 4:
        raise ValueError("décrivez la mission en une phrase")
    adresse, h = _connexion()
    m = {"id": dt.datetime.now().strftime("%Y%m%d%H%M%S%f"), "objectif": objectif, "etat": "en cours",
         "debut": dt.datetime.now().isoformat(timespec="seconds"), "etapes": [], "resultat": ""}
    with _verrou:
        _sauver([m] + _missions())
    journal("atlas", f"Mission confiée aux agents AWS : {objectif[:160]}", action="aws")

    def maj(**k):
        with _verrou:
            L = _missions()
            for x in L:
                if x["id"] == m["id"]:
                    x.update({a: b for a, b in k.items() if a != "etape"})
                    if k.get("etape"):
                        x["etapes"] = (x["etapes"] + [k["etape"][:300]])[-60:]
            _sauver(L)

    def suivre():
        try:
            with http.post(adresse + "/api/autonome", headers=h | {"Content-Type": "application/json"},
                           data=json.dumps({"objectif": objectif, "projet": "webrenov"}), stream=True, timeout=(20, 3600)) as r:
                if r.status_code == 401:
                    raise ValueError("le serveur AWS refuse le code d'accès")
                r.raise_for_status()
                for ligne in r.iter_lines(decode_unicode=True):
                    if not ligne or not ligne.startswith("data:"):
                        continue
                    try:
                        e = json.loads(ligne[5:].strip())
                    except ValueError:
                        continue
                    if e.get("type") == "termine":
                        res = str(e.get("synthese") or e.get("conclusion") or e.get("resume") or "Terminé.")
                        maj(etat="terminé", resultat=res[:4000], fin=dt.datetime.now().isoformat(timespec="seconds"))
                        journal("atlas", f"Les agents AWS ont terminé : {res[:200]}", action="aws"); return
                    if e.get("type") == "erreur":
                        raise RuntimeError(str(e.get("message") or "erreur"))
                    texte = e.get("texte") or e.get("message") or e.get("titre") or e.get("nom") or e.get("type")
                    if texte:
                        maj(etape=str(texte))
            maj(etat="interrompu", fin=dt.datetime.now().isoformat(timespec="seconds"))
        except Exception as e:  # le serveur distant peut tomber : on le dit, sans planter l'équipe
            maj(etat="échec", resultat=str(e)[:500], fin=dt.datetime.now().isoformat(timespec="seconds"))
            journal("atlas", f"Mission AWS en échec : {e}", action="erreur")

    if attendre:
        suivre()
    else:
        threading.Thread(target=suivre, daemon=True).start()
    return {"id": m["id"], "message": "Mission confiée aux agents AWS. Suivez-la dans « Réglages → Agents sur AWS »."}


def ordre(texte):
    """« AWS : … » écrit par le propriétaire → l'objectif, sinon None."""
    m = re.match(r"\s*(?:@?aws|agents?\s+aws)\s*[:,]\s*(.+)$", texte or "", re.I | re.S)
    return m.group(1).strip() if m else None
