"""Le cabinet : entreprise, devis, factures, paiements et analyse.

Les paiements viennent de la saisie, d'un fichier CSV (n'importe quelle banque ou plateforme), ou d'une lecture seule de Stripe
et PayPal avec des clés saisies par l'utilisateur. Ce module ne déclenche JAMAIS un paiement, un remboursement ou un virement.
Les montants sont gardés en centimes. C'est un outil de suivi, pas un logiciel de comptabilité certifié.
"""
import base64, csv, datetime as dt, hashlib, html as H, io, json, os, re, sys
import requests
from .base import DATA, db, journal, config, maintenant, lire_json
from . import coffre, projets

STATUTS = {"devis": ("brouillon", "envoye", "accepte", "refuse"), "facture": ("brouillon", "envoyee", "payee", "annulee")}
LIBELLES = {"brouillon": "Brouillon", "envoye": "Envoyé", "accepte": "Accepté", "refuse": "Refusé", "envoyee": "Envoyée", "payee": "Payée", "annulee": "Annulée"}
SECRETS = DATA / "connexions.json"      # écrit par le coffre

def base():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS parametres(cle TEXT PRIMARY KEY, valeur TEXT);
    CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, type TEXT, numero TEXT UNIQUE, date TEXT, echeance TEXT, client TEXT,
      lignes TEXT, total INTEGER, statut TEXT, projet INTEGER, avec_entreprise INTEGER DEFAULT 1, notes TEXT, devis TEXT, paye_le TEXT, cree TEXT);
    CREATE TABLE IF NOT EXISTS paiements(id INTEGER PRIMARY KEY, jour TEXT, montant INTEGER, devise TEXT, source TEXT, reference TEXT,
      client TEXT, email TEXT, libelle TEXT, statut TEXT, document INTEGER, cree TEXT, UNIQUE(source, reference));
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

def _parametre(cle, defaut):
    r = _lire("SELECT valeur FROM parametres WHERE cle=?", (cle,))
    return lire_json(r[0]["valeur"], defaut) if r else defaut

def _garder(cle, valeur):
    _ecrire("INSERT OR REPLACE INTO parametres VALUES(?,?)", (cle, json.dumps(valeur, ensure_ascii=False)))

def _texte(v, n=200):
    return str(v or "").strip()[:n]

# ─── Mon entreprise ──────────────────────────────────────────────────────────

def entreprise():
    c = config()
    i = lambda k: c.get("identite", k, fallback="")
    d = dict(nom=i("nom"), marque=i("marque"), adresse=i("adresse"), telephone=i("telephone"), email=i("email"), siret="", tva="",
             paiement="", conditions="", validite=30, echeance=15, par_defaut=True)
    d.update(_parametre("entreprise", {}))
    return d

def enregistrer_entreprise(c):
    d = entreprise()
    for k in d:
        if k in c:
            d[k] = bool(c[k]) if k == "par_defaut" else (max(1, min(365, int(c[k] or 30))) if k in ("validite", "echeance") else _texte(c[k], 600))
    if d["siret"] and not re.fullmatch(r"\d{14}", re.sub(r"\s", "", d["siret"])):
        raise ValueError("le SIRET compte 14 chiffres")
    _garder("entreprise", d)

# ─── Montants, dates ─────────────────────────────────────────────────────────

def centimes(v):
    """« 1 000,50 € », « 1,000.50 », 100 → centimes."""
    if isinstance(v, (int, float)):
        return round(v * 100)
    t = re.sub(r"[^\d,.\-]", "", str(v))
    if not re.search(r"\d", t):
        raise ValueError(f"montant illisible : {v!r}")
    dernier = max(t.rfind(","), t.rfind("."))
    if dernier >= 0 and len(t) - dernier - 1 in (1, 2):                  # le dernier séparateur est décimal
        t = re.sub(r"[,.]", "", t[:dernier]) + "." + t[dernier + 1:]
    else:
        t = re.sub(r"[,.]", "", t)
    return round(float(t) * 100)

def jour(v):
    t = _texte(v, 40)
    for motif, ordre in ((r"^(\d{4})-(\d{2})-(\d{2})", (1, 2, 3)), (r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})", (3, 2, 1))):
        m = re.match(motif, t)
        if m:
            return dt.date(*(int(m.group(i)) for i in ordre)).isoformat()
    raise ValueError(f"date illisible : {v!r}")

def euros(c, devise="EUR"):
    return f"{c / 100:,.2f}".replace(",", " ").replace(".", ",") + (" €" if devise.upper() == "EUR" else " " + devise.upper())

# ─── Devis et factures ───────────────────────────────────────────────────────

def _client(c):
    c = c or {}
    return {k: _texte(c.get(k)) for k in ("nom", "email", "adresse", "telephone", "siret")}

def _lignes(L):
    out = []
    for l in (L or [])[:40]:
        desc = _texte(l.get("desc"), 400)
        if not desc and not l.get("pu"):
            continue
        qte = float(str(l.get("qte") or 1).replace(",", "."))
        if not 0 <= qte <= 100000:
            raise ValueError("quantité impossible")
        out.append({"desc": desc, "qte": qte, "pu": centimes(l.get("pu") or 0)})
    return out

def total_de(lignes):
    return sum(round(l["qte"] * l["pu"]) for l in lignes)

def numero_suivant(type_, annee=None):
    pre = ("D" if type_ == "devis" else "F") + f"-{annee or maintenant().year}-"
    nums = [int(r["numero"][len(pre):]) for r in _lire("SELECT numero FROM documents WHERE numero LIKE ?", (pre + "%",))]
    return f"{pre}{max(nums, default=0) + 1:03d}"

def creer_document(type_, client, lignes, projet=None, avec_entreprise=None, notes="", devis=""):
    if type_ not in STATUTS:
        raise ValueError("type de document inconnu")
    client, lignes = _client(client), _lignes(lignes)
    if not client["nom"] or not lignes:
        raise ValueError("il faut le nom du client et au moins une ligne")
    e = entreprise()
    aujourd = maintenant().date()
    echeance = aujourd + dt.timedelta(days=e["validite" if type_ == "devis" else "echeance"])
    numero = numero_suivant(type_)
    n = _ecrire("INSERT INTO documents(type,numero,date,echeance,client,lignes,total,statut,projet,avec_entreprise,notes,devis,cree) "
                "VALUES(?,?,?,?,?,?,?,'brouillon',?,?,?,?,?)",
                (type_, numero, aujourd.isoformat(), echeance.isoformat(), json.dumps(client, ensure_ascii=False),
                 json.dumps(lignes, ensure_ascii=False), total_de(lignes), projet or None,
                 int(e["par_defaut"] if avec_entreprise is None else bool(avec_entreprise)), _texte(notes, 800), devis, maintenant().isoformat(timespec="seconds")))
    journal("atlas", f"{'Devis' if type_ == 'devis' else 'Facture'} {numero} créé pour {client['nom']} ({euros(total_de(lignes))}).", action="projet")
    return n

def document(n):
    r = _lire("SELECT * FROM documents WHERE id=?", (n,))
    if not r:
        raise ValueError("document introuvable")
    d = r[0]; d["client"] = lire_json(d["client"], {}); d["lignes"] = lire_json(d["lignes"], [])
    return d

def documents():
    return [dict(d, client=lire_json(d["client"], {}), lignes=lire_json(d["lignes"], []),
                 regle=_lire("SELECT COALESCE(SUM(montant),0) s FROM paiements WHERE document=? AND statut='reussi'", (d["id"],))[0]["s"])
            for d in _lire("SELECT * FROM documents ORDER BY id DESC")]

def action_document(n, quoi):
    d = document(n)
    if quoi == "en-facture":
        if d["type"] != "devis":
            raise ValueError("seul un devis devient une facture")
        if _lire("SELECT 1 FROM documents WHERE devis=? AND statut!='annulee'", (d["numero"],)):
            raise ValueError("ce devis a déjà sa facture")
        _ecrire("UPDATE documents SET statut='accepte' WHERE id=?", (n,))
        return creer_document("facture", d["client"], [dict(l, pu=l["pu"] / 100) for l in d["lignes"]], d["projet"], d["avec_entreprise"], d["notes"], d["numero"])
    if quoi == "supprimer":                       # une facture numérotée ne s'efface jamais : on l'annule
        if d["type"] != "devis" or d["statut"] != "brouillon":
            raise ValueError("seul un devis en brouillon peut être supprimé ; une facture s'annule")
        _ecrire("DELETE FROM documents WHERE id=?", (n,)); return n
    if quoi == "entreprise":
        _ecrire("UPDATE documents SET avec_entreprise=? WHERE id=?", (0 if d["avec_entreprise"] else 1, n)); return n
    if quoi not in STATUTS[d["type"]]:
        raise ValueError("statut impossible")
    _ecrire("UPDATE documents SET statut=?, paye_le=? WHERE id=?", (quoi, maintenant().date().isoformat() if quoi == "payee" else None, n))
    return n

def page_document(n):
    """Le document prêt à imprimer ou à enregistrer en PDF (Ctrl + P)."""
    d, e, x = document(n), entreprise(), H.escape
    facture = d["type"] == "facture"
    date_fr = lambda s: "/".join(s.split("-")[::-1]) if s else ""
    moi = ""
    if d["avec_entreprise"]:
        moi = (f"<div><h2>{x(e['marque'] or e['nom'])}</h2><p>{x(e['nom'])}<br>{x(e['adresse'])}<br>{x(e['telephone'])} · {x(e['email'])}"
               + (f"<br>SIRET : {x(e['siret'])}" if e["siret"] else "") + "</p></div>")
    manque = facture and (not d["avec_entreprise"] or not e["siret"])
    c = d["client"]
    lignes = "".join(f"<tr><td>{x(l['desc'])}</td><td class=n>{l['qte']:g}</td><td class=n>{euros(l['pu'])}</td><td class=n>{euros(round(l['qte'] * l['pu']))}</td></tr>" for l in d["lignes"])
    return f"""<!doctype html><html lang="fr"><head><meta charset="utf-8"><title>{x(d['numero'])}</title><style>
body{{font:14px/1.55 Arial,sans-serif;color:#17151f;max-width:760px;margin:0 auto;padding:26px;background:#fff}}h1{{margin:0;font-size:26px}}h2{{margin:0;font-size:20px}}
.t{{display:flex;justify-content:space-between;gap:20px;flex-wrap:wrap}}.c{{margin:22px 0;padding:14px;background:#f4f4f6;border-radius:8px}}table{{width:100%;border-collapse:collapse}}
th,td{{padding:9px;border-bottom:1px solid #e4e4e7;text-align:left}}.n{{text-align:right;white-space:nowrap}}.avis{{border:2px solid #b45309;color:#7c2d12;padding:10px;border-radius:8px}}
@media print{{.noprint{{display:none}}}}</style></head><body>
<p class="noprint">Pour l'enregistrer en PDF : Ctrl + P, puis « Enregistrer au format PDF ».</p>
{'<p class="avis noprint">Cette facture n’a pas toutes les mentions obligatoires (identité et SIRET du vendeur) : ne l’envoie pas en l’état.</p>' if manque else ''}
<div class="t">{moi or '<div></div>'}<div style="text-align:right"><h1>{'FACTURE' if facture else 'DEVIS'}</h1>N° {x(d['numero'])}<br>Date : {date_fr(d['date'])}<br>
{'Échéance' if facture else 'Valable jusqu’au'} : {date_fr(d['echeance'])}{f"<br>Réf. devis : {x(d['devis'])}" if d['devis'] else ''}</div></div>
<div class="c"><b>{'Facturé à' if facture else 'Client'} :</b><br>{'<br>'.join(x(v) for v in (c['nom'], c['adresse'], c['email'], c['telephone'], ('SIRET : ' + c['siret']) if c.get('siret') else '') if v)}</div>
<table><tr><th>Désignation</th><th class=n>Qté</th><th class=n>Prix unitaire</th><th class=n>Total</th></tr>{lignes}<tr><td colspan=3 class=n><b>Total</b></td><td class=n><b>{euros(d['total'])}</b></td></tr></table>
{f"<p>{x(e['tva'])}</p>" if e['tva'] and d['avec_entreprise'] else ''}
{f"<p><b>Facture réglée</b>{' le ' + date_fr(d['paye_le']) if d['paye_le'] else ''}.</p>" if d['statut'] == 'payee' else (f"<p><b>Règlement :</b> {x(e['paiement'])}</p>" if e['paiement'] and d['avec_entreprise'] else '')}
{f"<p>{x(d['notes'])}</p>" if d['notes'] else ''}{f"<p style='font-size:11px;color:#666'>{x(e['conditions'])}</p>" if e['conditions'] and d['avec_entreprise'] else ''}</body></html>"""

# ─── Paiements ───────────────────────────────────────────────────────────────

def enregistrer_paiement(jour_, montant, source, reference="", client="", email="", libelle="", devise="EUR", statut="reussi"):
    """Ajoute ou met à jour. La paire (source, référence) évite les doublons d'une synchronisation à l'autre."""
    reference = _texte(reference, 120) or hashlib.sha1(f"{jour_}|{montant}|{client}|{email}|{libelle}".encode()).hexdigest()[:20]
    nouveau = not _lire("SELECT 1 FROM paiements WHERE source=? AND reference=?", (source, reference))
    _ecrire("INSERT INTO paiements(jour,montant,devise,source,reference,client,email,libelle,statut,cree) VALUES(?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(source,reference) DO UPDATE SET jour=excluded.jour, montant=excluded.montant, statut=excluded.statut, libelle=excluded.libelle",
            (jour_, int(montant), _texte(devise, 3).upper() or "EUR", _texte(source, 40), reference, _texte(client), _texte(email).lower(),
             _texte(libelle, 300), statut, maintenant().isoformat(timespec="seconds")))
    return nouveau

def paiement_manuel(c):
    m = centimes(c.get("montant"))
    if m <= 0:
        raise ValueError("le montant doit être positif")
    enregistrer_paiement(jour(c.get("jour") or maintenant().date().isoformat()), m, _texte(c.get("source"), 40) or "saisie",
                         f"manuel-{maintenant().timestamp():.6f}", c.get("client"), c.get("email"), c.get("libelle"))
    rapprocher()

COLONNES = {"jour": ("date", "date de l'operation", "date operation", "created", "created (utc)", "created date (utc)", "date completed", "completed date"),
            "montant": ("montant", "amount", "net", "credit", "montant ttc", "total", "brut", "gross"),
            "client": ("client", "nom", "name", "customer name", "payer", "donneur d'ordre"),
            "email": ("email", "e-mail", "customer email", "from email address", "mail"),
            "reference": ("reference", "id", "transaction id", "numero de transaction", "id de transaction"),
            "libelle": ("libelle", "description", "objet", "label", "memo", "motif"),
            "devise": ("devise", "currency"), "statut": ("statut", "status", "state", "etat")}

def importer(texte, source="import"):
    texte = texte.lstrip("﻿")
    premiere = texte.split("\n", 1)[0]
    lecteur = csv.DictReader(io.StringIO(texte), delimiter=max(";,\t", key=premiere.count))
    noms = {projets.plat(n).strip(): n for n in (lecteur.fieldnames or []) if n}
    carte = {k: next((noms[s] for s in syn if s in noms), None) for k, syn in COLONNES.items()}
    if not carte["jour"] or not carte["montant"]:
        raise ValueError("le fichier doit avoir au moins une colonne « date » et une colonne « montant »")
    ajoutes = ignores = 0
    for ligne in lecteur:
        v = {k: (ligne.get(c) or "").strip() if c else "" for k, c in carte.items()}
        etat = projets.plat(v["statut"])
        try:
            j, m = jour(v["jour"]), centimes(v["montant"])
        except ValueError:
            ignores += 1; continue
        if m <= 0 or re.search(r"fail|echec|refus|cancel|annul|pending|attente|declin", etat):      # sorties et paiements non aboutis
            ignores += 1; continue
        ajoutes += enregistrer_paiement(j, m, source, v["reference"], v["client"], v["email"], v["libelle"], v["devise"] or "EUR",
                                        "rembourse" if re.search(r"refund|rembours", etat) else "reussi")
    rapprocher()
    return {"ajoutes": ajoutes, "ignores": ignores}

def _solde(n):
    """Passe la facture à « payée » quand les paiements rattachés couvrent son total, et l'inverse sinon."""
    d = document(n)
    if d["type"] != "facture" or d["statut"] == "annulee":
        return
    r = _lire("SELECT COALESCE(SUM(montant),0) s, MAX(jour) j FROM paiements WHERE document=? AND statut='reussi' AND devise='EUR'", (n,))[0]
    if d["total"] > 0 and r["s"] >= d["total"] and d["statut"] != "payee":
        _ecrire("UPDATE documents SET statut='payee', paye_le=? WHERE id=?", (r["j"], n))
        journal("camille", f"Facture {d['numero']} réglée ({euros(d['total'])}).", action="reponse")
    elif r["s"] < d["total"] and d["statut"] == "payee" and _lire("SELECT 1 FROM paiements WHERE document=?", (n,)):
        _ecrire("UPDATE documents SET statut='envoyee', paye_le=NULL WHERE id=?", (n,))

def lier(paiement, doc):
    anciens = _lire("SELECT document FROM paiements WHERE id=?", (paiement,))
    if not anciens:
        raise ValueError("paiement introuvable")
    if doc and document(doc)["type"] != "facture":
        raise ValueError("un paiement se rattache à une facture")
    # 0 = détaché à la main : le rapprochement automatique ne le rattachera plus
    _ecrire("UPDATE paiements SET document=? WHERE id=?", (doc or 0, paiement))
    ancien = anciens[0]["document"]
    if ancien and ancien != doc:
        _solde(ancien)
        d = document(ancien)
        regle = _lire("SELECT COALESCE(SUM(montant),0) s FROM paiements WHERE document=? AND statut='reussi' AND devise='EUR'", (ancien,))[0]["s"]
        if d["statut"] == "payee" and regle < d["total"]:
            _ecrire("UPDATE documents SET statut='envoyee', paye_le=NULL WHERE id=?", (ancien,))
    if doc:
        _solde(doc)

def rapprocher():
    """Rattache seul quand c'est certain : numéro de facture cité, ou même montant ET même adresse email. Jamais sur le montant seul."""
    n = 0
    factures = [d for d in documents() if d["type"] == "facture" and d["statut"] != "annulee"]
    for p in _lire("SELECT * FROM paiements WHERE document IS NULL AND statut='reussi'"):
        texte = f"{p['libelle']} {p['reference']}".upper()
        trouves = [d for d in factures if d["numero"] in texte]
        if not trouves and p["email"]:
            trouves = [d for d in factures if d["statut"] != "payee" and d["total"] == p["montant"] and d["client"].get("email", "").lower() == p["email"]]
        if len(trouves) == 1:
            lier(p["id"], trouves[0]["id"]); n += 1
    for r in _lire("SELECT DISTINCT document FROM paiements WHERE document>0"):
        _solde(r["document"])
    return n

# ─── Connexions aux plateformes (lecture seule) ──────────────────────────────

def _cles():
    return {k: v for k, v in coffre.lire().items() if k in ("stripe", "paypal")}

def connecter(plateforme, champs):
    if plateforme == "stripe":
        cle = _texte(champs.get("cle"), 300)
        if cle.startswith("sk_live_"):
            raise ValueError("c'est ta clé secrète complète, qui permet de déplacer de l'argent : je ne l'accepte pas. Crée dans Stripe une « clé restreinte » (rk_…) en lecture seule sur les paiements.")
        if not re.fullmatch(r"(rk_live_|rk_test_|sk_test_)[A-Za-z0-9]{10,}", cle):
            raise ValueError("clé attendue : une clé restreinte Stripe (rk_live_… ou rk_test_…)")
        coffre.garder("stripe", {"cle": cle})
    elif plateforme == "paypal":
        ident, secret = _texte(champs.get("identifiant"), 200), _texte(champs.get("secret"), 200)
        if len(ident) < 20 or len(secret) < 20:
            raise ValueError("saisis l'identifiant (Client ID) et le secret de ton application PayPal")
        coffre.garder("paypal", {"identifiant": ident, "secret": secret, "essai": bool(champs.get("essai"))})
    else:
        raise ValueError("pour cette plateforme, importe son fichier CSV")

def deconnecter(plateforme):
    if plateforme in ("stripe", "paypal"):
        coffre.oublier(plateforme)

def connexions():
    """Ce qui est connecté. Les clés ne sont jamais renvoyées à l'écran."""
    d = _cles()
    return {p: {"connecte": p in d, "derniere": _parametre("sync_" + p, "")} for p in ("stripe", "paypal")}

SANS_DECIMALES = {"jpy", "krw", "xof", "xaf", "clp", "vnd"}

def sync_stripe(cle, http=requests):
    nouveaux, apres = 0, None
    for _ in range(20):                                   # 2 000 paiements au plus par synchronisation
        r = http.get("https://api.stripe.com/v1/charges", params=dict(limit=100, **({"starting_after": apres} if apres else {})),
                     headers={"Authorization": "Bearer " + cle}, timeout=45)
        if r.status_code in (401, 403):
            raise ValueError("Stripe refuse la clé : vérifie qu'elle a le droit de lire les paiements (Charges : lecture)")
        r.raise_for_status()
        page = r.json()
        for c in page.get("data", []):
            if c.get("status") != "succeeded":
                continue
            net = c["amount"] - c.get("amount_refunded", 0)
            devise = c.get("currency", "eur")
            facteur = 100 if devise in SANS_DECIMALES else 1
            b = c.get("billing_details") or {}
            nouveaux += enregistrer_paiement(dt.date.fromtimestamp(c["created"]).isoformat(), (net or c["amount"]) * facteur, "stripe", c["id"], b.get("name"),
                                             b.get("email") or c.get("receipt_email"), c.get("description"), devise, "reussi" if net > 0 else "rembourse")
        if not page.get("has_more") or not page.get("data"):
            break
        apres = page["data"][-1]["id"]
    return nouveaux

def sync_paypal(identifiant, secret, essai=False, http=requests, mois=3):
    racine = "https://api-m.sandbox.paypal.com" if essai else "https://api-m.paypal.com"
    r = http.post(racine + "/v1/oauth2/token", data={"grant_type": "client_credentials"}, auth=(identifiant, secret), timeout=45)
    if r.status_code in (401, 403):
        raise ValueError("PayPal refuse l'identifiant ou le secret")
    r.raise_for_status()
    jeton = r.json()["access_token"]
    fin, nouveaux = dt.datetime.now(dt.timezone.utc), 0
    for _ in range(mois):                                  # PayPal limite chaque demande à 31 jours
        debut = fin - dt.timedelta(days=30)
        page = 1
        while page <= 10:
            r = http.get(racine + "/v1/reporting/transactions", timeout=60, headers={"Authorization": "Bearer " + jeton},
                         params={"start_date": debut.strftime("%Y-%m-%dT%H:%M:%SZ"), "end_date": fin.strftime("%Y-%m-%dT%H:%M:%SZ"),
                                 "fields": "transaction_info,payer_info", "page_size": 500, "page": page})
            if r.status_code == 403:
                raise ValueError("active l'option « Transaction Search » dans ton application PayPal, puis réessaie quelques heures plus tard")
            r.raise_for_status()
            j = r.json()
            for t in j.get("transaction_details", []):
                i, payeur = t.get("transaction_info", {}), t.get("payer_info", {})
                code, montant = i.get("transaction_event_code", ""), i.get("transaction_amount", {})
                if i.get("transaction_status") != "S" or not code.startswith("T00"):     # paiements reçus aboutis seulement
                    continue
                m = centimes(montant.get("value", "0"))
                if m > 0:
                    nom = (payeur.get("payer_name") or {}).get("alternate_full_name", "")
                    nouveaux += enregistrer_paiement(i["transaction_initiation_date"][:10], m, "paypal", i["transaction_id"], nom,
                                                     payeur.get("email_address"), i.get("transaction_subject") or i.get("invoice_id"), montant.get("currency_code", "EUR"))
            if page >= j.get("total_pages", 1):
                break
            page += 1
        fin = debut
    return nouveaux

def synchroniser():
    d, bilan = _cles(), []
    if not d:
        raise ValueError("aucune plateforme connectée : saisis tes clés dans « Connexions », ou importe un fichier CSV")
    for p, c in d.items():
        try:
            n = sync_stripe(c["cle"]) if p == "stripe" else sync_paypal(c["identifiant"], c["secret"], c.get("essai"))
            _garder("sync_" + p, maintenant().isoformat(timespec="seconds"))
            bilan.append(f"{p} : {n} nouveau(x) paiement(s)")
        except ValueError as e:
            bilan.append(f"{p} : {e}")
        except requests.RequestException as e:
            bilan.append(f"{p} : connexion impossible ({type(e).__name__})")
    lies = rapprocher()
    journal("camille", "Paiements synchronisés. " + " ; ".join(bilan), action="mission")
    return {"bilan": " ; ".join(bilan) + f" ; {lies} rattaché(s) à une facture"}

# ─── Analyse ─────────────────────────────────────────────────────────────────

def analyse():
    P, D = _lire("SELECT * FROM paiements"), documents()
    bons = [p for p in P if p["statut"] == "reussi" and p["devise"] == "EUR"]
    aujourd = maintenant().date().isoformat()
    factures = [d for d in D if d["type"] == "facture" and d["statut"] not in ("annulee", "brouillon")]
    reste = lambda d: 0 if d["statut"] == "payee" else max(0, d["total"] - d["regle"])
    devis = [d for d in D if d["type"] == "devis" and d["statut"] != "brouillon"]
    mois, sources = {}, {}
    for p in bons:
        mois[p["jour"][:7]] = mois.get(p["jour"][:7], 0) + p["montant"]
        sources[p["source"]] = sources.get(p["source"], 0) + p["montant"]
    con = db()
    prospects = [dict(r) for r in con.execute("SELECT * FROM prospects WHERE envoye_le IS NOT NULL")]
    interesses = {r[0] for r in con.execute("SELECT url FROM reponses WHERE type='interesse'")}
    con.close()
    payes = {}
    for p in bons:
        if p["email"]:
            payes[p["email"]] = payes.get(p["email"], 0) + p["montant"]
    clients = {}
    def fiche(email, nom):
        cle = (email or nom or "?").lower()
        return clients.setdefault(cle, {"nom": nom or email, "email": email, "envoye": "", "reponse": False, "devise": 0, "facture": 0, "paye": 0, "reste": 0})
    for p in prospects:
        f = fiche(p["email"], p["nom"]); f["envoye"] = p["envoye_le"][:10]; f["reponse"] = bool(p["reponse"])
    for d in D:
        if d["statut"] in ("annulee", "refuse"):
            continue
        f = fiche(d["client"].get("email"), d["client"].get("nom"))
        f["devise" if d["type"] == "devis" else "facture"] += d["total"]
        if d["type"] == "facture" and d["statut"] != "brouillon":
            f["reste"] += reste(d)
    for p in bons:
        fiche(p["email"], p["client"])["paye"] += p["montant"]
    return {"encaisse": sum(p["montant"] for p in bons), "encaisse_mois": mois.get(aujourd[:7], 0),
            "facture": sum(d["total"] for d in factures), "reste": sum(reste(d) for d in factures),
            "retard": [{"numero": d["numero"], "client": d["client"].get("nom"), "reste": reste(d), "echeance": d["echeance"]} for d in factures if reste(d) and d["echeance"] < aujourd],
            "non_rattaches": sum(1 for p in bons if not p["document"]), "autres_devises": sum(1 for p in P if p["devise"] != "EUR"),
            "devis": {"envoyes": len(devis), "acceptes": sum(d["statut"] == "accepte" for d in devis), "montant": sum(d["total"] for d in devis)},
            "mois": sorted(mois.items())[-12:], "sources": sorted(sources.items(), key=lambda x: -x[1]),
            "mails": {"envoyes": len(prospects), "reponses": sum(bool(p["reponse"]) for p in prospects), "interesses": sum(p["url"] in interesses for p in prospects),
                      "stop": sum(bool(p["stop"]) for p in prospects), "rebonds": sum(bool(p["rebond"]) for p in prospects),
                      "payeurs": sum(1 for p in prospects if (p["email"] or "").lower() in payes)},
            "clients": sorted(clients.values(), key=lambda f: (-f["reste"], -f["paye"], f["nom"] or ""))[:300]}

def export_csv(quoi):
    sur = lambda v: ("'" + v) if isinstance(v, str) and v[:1] in "=+-@" else v          # pas de formule exécutée par le tableur
    sortie = io.StringIO(); w = csv.writer(sortie, delimiter=";")
    if quoi == "paiements":
        w.writerow(["Date", "Montant", "Devise", "Source", "Référence", "Client", "Email", "Libellé", "Statut", "Facture"])
        numeros = {d["id"]: d["numero"] for d in documents()}
        for p in _lire("SELECT * FROM paiements ORDER BY jour"):
            w.writerow([sur(x) for x in (p["jour"], f"{p['montant'] / 100:.2f}".replace(".", ","), p["devise"], p["source"], p["reference"], p["client"], p["email"], p["libelle"], p["statut"], numeros.get(p["document"], ""))])
    elif quoi == "factures":
        w.writerow(["Numéro", "Date", "Échéance", "Client", "Email", "Total", "Réglé", "Statut", "Réglée le"])
        for d in documents()[::-1]:
            if d["type"] == "facture":
                w.writerow([sur(x) for x in (d["numero"], d["date"], d["echeance"], d["client"].get("nom", ""), d["client"].get("email", ""), f"{d['total'] / 100:.2f}".replace(".", ","),
                                             f"{d['regle'] / 100:.2f}".replace(".", ","), LIBELLES[d["statut"]], d["paye_le"] or "")])
    else:
        raise ValueError("export inconnu")
    return "﻿" + sortie.getvalue()

def tout():
    return {"entreprise": entreprise(), "projets": projets.projets(), "secteurs": [s["nom"] for s in projets.catalogue()], "documents": documents(),
            "paiements": _lire("SELECT * FROM paiements ORDER BY jour DESC, id DESC LIMIT 1000"), "analyse": analyse(), "connexions": connexions()}
