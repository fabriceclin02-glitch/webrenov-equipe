"""Le studio : flyers, cartes de visite, visuels pour les réseaux et petits logiciels de gestion. Tout se fait sans Internet.

Rien n'est inventé : seuls les textes fournis (nom, accroche, téléphone, ville) apparaissent sur les créations.
"""
import html as H, json, os, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from .base import DATA, journal, maintenant, slug

CREATIONS = DATA / "creations"
COULEURS = {"restaurant": ("#7f1d1d", "#f97316"), "achat-vente": ("#064e3b", "#34d399"), "location": ("#1e3a8a", "#38bdf8"),
            "immobilier": ("#312e81", "#a78bfa"), "artisan": ("#1f2937", "#f59e0b")}

def _police(taille, gras=False):
    for nom in (("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if gras else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")):
        for d in (r"C:\Windows\Fonts", "/usr/share/fonts/truetype/dejavu"):
            if os.path.exists(os.path.join(d, nom)):
                return ImageFont.truetype(os.path.join(d, nom), taille)
    return ImageFont.load_default(taille)

def _rgb(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))

def _fond(l, h, c1, c2):
    a, b = _rgb(c1), _rgb(c2)
    petit = Image.new("RGB", (2, 2))
    petit.putdata([(11, 13, 20), a, a, tuple((x + y) // 2 for x, y in zip(a, b))])
    img = petit.resize((l, h), Image.BILINEAR)
    d = ImageDraw.Draw(img)
    r = int(min(l, h) * .42)
    d.ellipse((l - r, -r, l + r, r), outline=b, width=max(4, r // 18))
    return img

def _bloc(d, texte, x, y, largeur, taille, couleur="#ffffff", gras=False, interligne=1.2, maxi=4):
    """Texte à la ligne, réduit jusqu'à tenir dans la place. Renvoie le bas du bloc."""
    while True:
        police, lignes = _police(taille, gras), [""]
        for mot in texte.split():
            essai = (lignes[-1] + " " + mot).strip()
            if d.textlength(essai, font=police) > largeur and lignes[-1]:
                lignes.append(mot)
            else:
                lignes[-1] = essai
        if (len(lignes) <= maxi and all(d.textlength(l, font=police) <= largeur for l in lignes)) or taille <= 14:
            break
        taille = int(taille * .9)
    for l in lignes:
        d.text((x, y), l, font=police, fill=couleur)
        y += int(taille * interligne)
    return y

def _visuel(l, h, infos, c1, c2):
    img = _fond(l, h, c1, c2); d = ImageDraw.Draw(img); u = min(l, h); m = int(u * .08); large = l - 2 * m
    y = int(h * .12)
    if infos["accroche"]:                       # sans accroche, le nom est déjà le grand titre
        y = _bloc(d, infos["nom"].upper(), m, y, large, int(u * .05), c2, True)
    y = _bloc(d, infos["accroche"] or infos["nom"], m, y + m // 2, large, int(u * .12), gras=True, interligne=1.12, maxi=4)
    if infos["texte"]:
        _bloc(d, infos["texte"], m, y + m // 2, large, int(u * .045), "#e5e7eb", maxi=6)
    contact = " · ".join(x for x in (infos["telephone"], infos["ville"]) if x)
    if contact:
        bas = h - m - int(u * .17)
        d.rounded_rectangle((m, bas, l - m, h - m), int(u * .035), fill="#ffffff")
        _bloc(d, contact, m + m // 2, bas + int(u * .05), large - m, int(u * .06), "#111827", True, maxi=1)
    return img

def _infos(nom, accroche="", texte="", telephone="", ville=""):
    nom = (nom or "").strip()[:60]
    if not nom:
        raise ValueError("indiquez le nom de l'entreprise")
    return dict(nom=nom, accroche=(accroche or "").strip()[:90], texte=(texte or "").strip()[:260],
                telephone=(telephone or "").strip()[:30], ville=(ville or "").strip()[:40])

def _enregistrer(nom):
    CREATIONS.mkdir(parents=True, exist_ok=True)
    return CREATIONS / nom

def flyer(infos, type_="artisan"):
    img = _visuel(1748, 2480, infos, *COULEURS.get(type_, COULEURS["artisan"]))      # A5 à 300 points par pouce
    b = f"flyer-{slug(infos['nom'])}"
    img.save(_enregistrer(b + ".png")); img.save(_enregistrer(b + ".pdf"), "PDF", resolution=300)
    return [b + ".png", b + ".pdf"]

def carte(infos, type_="artisan"):
    c1, c2 = COULEURS.get(type_, COULEURS["artisan"])
    img = _fond(1004, 650, c1, c2); d = ImageDraw.Draw(img)                           # 85 × 55 mm
    y = _bloc(d, infos["nom"], 70, 150, 860, 84, gras=True, maxi=2)
    if infos["accroche"]:
        y = _bloc(d, infos["accroche"], 70, y + 10, 860, 38, c2, maxi=2)
    _bloc(d, " · ".join(x for x in (infos["telephone"], infos["ville"]) if x), 70, 520, 860, 44, gras=True, maxi=1)
    b = f"carte-{slug(infos['nom'])}"
    img.save(_enregistrer(b + ".png")); img.save(_enregistrer(b + ".pdf"), "PDF", resolution=300)
    return [b + ".png", b + ".pdf"]

def reseaux(infos, type_="artisan"):
    out = []
    for nom, (l, h) in {"instagram": (1080, 1080), "facebook": (1200, 630), "tiktok-whatsapp": (1080, 1920)}.items():
        f = f"{nom}-{slug(infos['nom'])}.png"
        _visuel(l, h, infos, *COULEURS.get(type_, COULEURS["artisan"])).save(_enregistrer(f)); out.append(f)
    return out

# ─── Les logiciels de gestion : un seul fichier, données gardées sur l'appareil, export tableur ───
def _m(titre, *champs):
    return {"titre": titre, "champs": list(champs)}

LOGICIELS = {
 "achat-vente": ("Achat-vente / dépôt-vente", [_m("Stock", "Référence", "Article", "État", "Prix d'achat", "Prix de vente", "Statut"),
    _m("Rachats", "Date", "Vendeur", "Pièce vérifiée", "Article", "Montant"), _m("Ventes", "Date", "Article", "Client", "Montant", "Paiement"),
    _m("Clients", "Nom", "Téléphone", "E-mail", "Notes")]),
 "location": ("Location", [_m("Parc", "Référence", "Matériel", "Prix par jour", "État"), _m("Réservations", "Début", "Fin", "Client", "Matériel", "Montant", "Statut"),
    _m("Retours", "Date", "Matériel", "État au retour", "Notes"), _m("Cautions", "Client", "Montant", "Reçue le", "Rendue le")]),
 "immobilier": ("Agence immobilière", [_m("Biens", "Référence", "Adresse", "Type", "Surface", "Prix", "Statut"), _m("Mandats", "Numéro", "Propriétaire", "Bien", "Début", "Fin"),
    _m("Acquéreurs", "Nom", "Téléphone", "Budget", "Recherche"), _m("Visites", "Date", "Heure", "Bien", "Acquéreur", "Compte rendu")]),
 "restaurant": ("Restaurant", [_m("Réservations", "Date", "Heure", "Nom", "Couverts", "Téléphone", "Statut"), _m("Menu", "Catégorie", "Plat", "Prix", "Disponible"),
    _m("Clients fidèles", "Nom", "Téléphone", "Visites", "Préférences")]),
 "artisan": ("Devis et factures", [_m("Clients", "Nom", "Téléphone", "Adresse", "E-mail"), _m("Devis", "Numéro", "Date", "Client", "Travaux", "Montant", "Statut"),
    _m("Factures", "Numéro", "Date", "Client", "Montant", "Réglée le"), _m("Rendez-vous", "Date", "Heure", "Client", "Objet")]),
}

GABARIT = """<!doctype html><html lang="fr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>__TITRE__</title><style>
*{box-sizing:border-box}body{margin:0;font:15px/1.5 "Segoe UI",system-ui,sans-serif;background:#f1f2f6;color:#111827;display:flex;min-height:100vh}
nav{width:220px;background:#111827;color:#fff;padding:18px 12px;flex:none}nav b{display:block;font-size:18px}nav small{color:#9ca3af}
nav button{display:block;width:100%;text-align:left;margin-top:6px;border:0;border-radius:8px;padding:10px;background:none;color:#e5e7eb;cursor:pointer;font:inherit}nav button.on{background:__ACCENT__;color:#111827;font-weight:700}
main{flex:1;padding:22px;min-width:0}input{font:inherit;border:1px solid #d1d5db;border-radius:8px;padding:8px;min-width:0}button.a{font:inherit;font-weight:700;border:0;border-radius:8px;padding:9px 14px;background:__ACCENT__;cursor:pointer}
.l{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:12px}.z{overflow-x:auto}table{width:100%;border-collapse:collapse;background:#fff}th,td{padding:9px;border-bottom:1px solid #e5e7eb;text-align:left}td[contenteditable]:focus{outline:2px solid __ACCENT__}
@media(max-width:700px){body{display:block}nav{width:auto}nav button{display:inline-block;width:auto;margin-right:4px}}</style></head><body>
<nav><b></b><small></small><div id="menu"></div></nav><main><h2></h2><div class="l"><input id="q" placeholder="Rechercher…"><button class="a" id="exp">Exporter</button></div><form class="l" id="f"></form><div class="z"><table id="t"></table></div></main>
<script>
const C=__CONFIG__;let n=0;const cle="wr-"+C.cle;let D={};try{D=JSON.parse(localStorage.getItem(cle))||{}}catch(e){}
const $=s=>document.querySelector(s),el=(g,t)=>{const e=document.createElement(g);if(t!==undefined)e.textContent=t;return e};
const garder=()=>{try{localStorage.setItem(cle,JSON.stringify(D))}catch(e){alert("Enregistrement impossible sur cet appareil.")}};
$("nav b").textContent=C.nom;$("nav small").textContent=C.titre+" · données gardées sur cet appareil";
function dessiner(){const m=C.modules[n],L=D[m.titre]=D[m.titre]||[];$("h2").textContent=m.titre;
 $("#menu").replaceChildren(...C.modules.map((x,i)=>{const b=el("button",x.titre);if(i===n)b.className="on";b.onclick=()=>{n=i;$("#f").replaceChildren();dessiner()};return b}));
 if(!$("#f").children.length){m.champs.forEach(c=>{const i=el("input");i.placeholder=c;i.setAttribute("aria-label",c);$("#f").append(i)});const b=el("button","+ Ajouter");b.className="a";$("#f").append(b)}
 const q=$("#q").value.toLowerCase(),tete=el("tr");m.champs.forEach(c=>tete.append(el("th",c)));tete.append(el("th",""));
 const lignes=L.filter(r=>r.join(" ").toLowerCase().includes(q)).map(r=>{const tr=el("tr");r.forEach((v,j)=>{const td=el("td",v);td.contentEditable="true";td.onblur=()=>{r[j]=td.textContent;garder()};tr.append(td)});
  const td=el("td"),x=el("button","Retirer");x.onclick=()=>{if(confirm("Retirer cette ligne ?")){L.splice(L.indexOf(r),1);garder();dessiner()}};td.append(x);tr.append(td);return tr});
 if(!lignes.length){const tr=el("tr"),td=el("td","Aucune donnée.");td.colSpan=m.champs.length+1;tr.append(td);lignes.push(tr)}$("#t").replaceChildren(tete,...lignes)}
$("#f").onsubmit=e=>{e.preventDefault();const v=[...$("#f").querySelectorAll("input")].map(i=>i.value.trim());if(!v.some(Boolean))return;D[C.modules[n].titre].push(v);garder();$("#f").reset();dessiner()};
$("#q").oninput=dessiner;
$("#exp").onclick=()=>{const m=C.modules[n],csv=[m.champs,...D[m.titre]].map(r=>r.map(v=>'"'+String(v).replace(/^[=+\\-@]/,"'$&").replace(/"/g,'""')+'"').join(";")).join("\\r\\n");
 const a=el("a");a.href=URL.createObjectURL(new Blob(["\\ufeff"+csv],{type:"text/csv"}));a.download=m.titre+".csv";a.click()};
dessiner();
</script></body></html>"""

def logiciel(infos, type_="artisan"):
    titre, modules = LOGICIELS.get(type_, LOGICIELS["artisan"])
    config = json.dumps({"nom": infos["nom"], "titre": titre, "modules": modules, "cle": f"{type_}-{slug(infos['nom'])}"},
                        ensure_ascii=False).replace("<", "\\u003c")
    page = GABARIT.replace("__TITRE__", H.escape(f"{infos['nom']} — {titre}")).replace("__ACCENT__", COULEURS.get(type_, COULEURS["artisan"])[1])
    f = f"logiciel-{type_}-{slug(infos['nom'])}.html"
    _enregistrer(f).write_text(page.replace("__CONFIG__", config), encoding="utf-8")
    return [f]

def clip(infos, type_="artisan"):
    """Un clip vertical de 12 secondes : le visuel s'approche lentement. Monté avec FFmpeg, sans Internet."""
    import subprocess, tempfile
    from . import outils
    ff = outils.ffmpeg()
    if not ff:
        raise ValueError("installez FFmpeg dans « Réglages → Boîte à outils » pour que les agents montent des clips")
    CREATIONS.mkdir(parents=True, exist_ok=True)
    nom = f"clip-{slug(infos['nom'])}.mp4"
    with tempfile.TemporaryDirectory() as tmp:
        image = os.path.join(tmp, "v.png")
        _visuel(1080, 1920, infos, *COULEURS.get(type_, COULEURS["artisan"])).save(image)
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", image, "-vf",
                        "scale=1440:2560,zoompan=z='min(1+on*0.0004,1.12)':d=300:x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':s=720x1280:fps=25,format=yuv420p",
                        "-frames:v", "300", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", str(CREATIONS / nom)], check=True, timeout=600)
    return [nom]

GENRES = {"clip": ("nina", "Clip vidéo", clip),
          "flyer": ("leo", "Flyer", flyer), "carte": ("leo", "Carte de visite", carte),
          "reseaux": ("nina", "Visuels réseaux", reseaux), "logiciel": ("atlas", "Logiciel de gestion", logiciel)}

def creer(genre, nom, type_="artisan", agent=None, **textes):
    if genre not in GENRES:
        raise ValueError("création inconnue")
    qui, libelle, fabrique = GENRES[genre]
    fichiers = fabrique(_infos(nom, **textes), type_)
    journal(agent or qui, f"{libelle} prêt pour {nom} ({', '.join(fichiers)}).", action="studio")
    return fichiers

def liste():
    if not CREATIONS.exists():
        return []
    return [{"nom": f.name, "quand": __import__("datetime").datetime.fromtimestamp(f.stat().st_mtime).isoformat(timespec="seconds")}
            for f in sorted(CREATIONS.iterdir(), key=lambda f: -f.stat().st_mtime) if f.is_file()][:200]
